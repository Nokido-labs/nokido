# -*- coding: utf-8 -*-
"""NR — banc de pertinence de la soif : observation seule, UNKNOWN jamais sain.

Ce que ces tests prouvent, sans reseau et sans base :
- le classement suit le verdict de l'instrument EXISTANT (gap False/True/None) ;
- une mesure indisponible (ok False, exception, gap None) est une ABSTENTION, jamais un sain ;
- une PCA en cache absente rend TOUTES les questions UNKNOWN sans appeler l'instrument
  (donc sans recalculer la PCA ni lire la base) ;
- le cache PCA injecte est bien celui que lit `_load_or_compute_pca`, sans lecture de base ;
- la matrice de confusion compte faux positifs, faux negatifs et abstentions ;
- le jeu versionne tient le contrat (>= 40 questions, labels valides, familles couvertes).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_soif_pertinence as B  # noqa: E402


def _q(i, label, famille="noyau"):
    return {"id": "q_%s" % i, "texte": "question %s" % i, "label": label, "famille": famille}


def _m(gap, off=None, ok=True, err=None):
    return {
        "ok": ok,
        "gap": gap,
        "off_manifold": off,
        "manifold_err": (0.9 if off else 0.1) if off is not None else None,
        "score": 2.0 if gap is False else (-9.0 if gap is True else None),
        "verdict": "couvert" if gap is False else ("gap_certain" if gap is True else "abstention"),
        "error": err,
    }


# --------------------------------------------------------------- classement

def test_classement_suit_le_verdict_de_l_instrument():
    assert B.classer(_m(False)) == "RELEVANT"
    assert B.classer(_m(True)) == "OUT_OF_DOMAIN"
    assert B.classer(_m(None)) == "UNKNOWN"
    assert B.classer({"ok": False, "gap": None}) == "UNKNOWN"
    assert B.classer(None) == "UNKNOWN"


def test_off_manifold_seul_ne_rend_pas_un_sain_quand_absent():
    assert B.predire_off_manifold(_m(True, off=True)) == "OUT_OF_DOMAIN"
    assert B.predire_off_manifold(_m(False, off=False)) == "RELEVANT"
    assert B.predire_off_manifold(_m(None, off=None)) == "UNKNOWN"
    assert B.predire_off_manifold({"ok": False, "off_manifold": None}) == "UNKNOWN"


# --------------------------------------------------------------- PCA / base

def test_pca_absente_rend_tout_unknown_sans_appeler_l_instrument(monkeypatch):
    monkeypatch.setattr(B, "charger_pca_cache", lambda chemin=None: None)
    appels = []
    r = B.evaluer(
        [_q("a", "RELEVANT"), _q("b", "OUT_OF_DOMAIN", "hors_domaine")],
        mesurer=lambda texte: appels.append(texte) or _m(False),
    )
    assert appels == [], "une PCA absente ne doit pas lancer de mesure (donc pas de base)"
    assert [q["verdict"] for q in r["questions"]] == ["UNKNOWN", "UNKNOWN"]
    assert r["pca"]["present"] is False and r["mesure_appelee"] is False
    assert "pca_cache_absent" in (r["questions"][0]["erreur"] or "")


def test_pca_absente_par_defaut_n_appelle_pas_coverage_dense(monkeypatch):
    from nokido_agent.app import forge_epistemic_veille as V

    monkeypatch.setattr(B, "charger_pca_cache", lambda chemin=None: None)

    def interdit(query):
        raise AssertionError("coverage_dense appele alors que la PCA est absente")

    monkeypatch.setattr(V, "coverage_dense", interdit)
    r = B.evaluer([_q("a", "RELEVANT")])
    assert r["questions"][0]["verdict"] == "UNKNOWN"


def test_le_cache_injecte_evite_toute_lecture_de_base(monkeypatch):
    from nokido_agent.app import forge_db_path as fdb
    from nokido_agent.app import forge_epistemic_veille as V

    fake = {"components": "C", "mean": "M", "date": "2026-12-02", "sample_size": 7}
    monkeypatch.setattr(V, "_PCA_DATA", fake)

    def interdit(*a, **k):
        raise AssertionError("la base a ete lue pour la PCA")

    monkeypatch.setattr(fdb, "db_path", interdit)
    assert V._load_or_compute_pca() is fake


def test_evaluer_par_defaut_injecte_la_pca_avant_de_mesurer(monkeypatch):
    from nokido_agent.app import forge_epistemic_veille as V

    fake = {"components": "C", "mean": "M", "date": "", "sample_size": 0}
    monkeypatch.setattr(V, "_PCA_DATA", None)
    vus = []

    def faux_coverage(query):
        vus.append((query, V._PCA_DATA))
        return _m(False, off=False)

    monkeypatch.setattr(V, "coverage_dense", faux_coverage)
    r = B.evaluer([_q("a", "RELEVANT")], pca=fake)
    assert vus and vus[0][1] is fake
    assert r["questions"][0]["verdict"] == "RELEVANT"


# --------------------------------------------------------------- UNKNOWN != sain

def test_mesure_indisponible_est_une_abstention_jamais_un_sain():
    r = B.evaluer(
        [_q("r", "RELEVANT")],
        mesurer=lambda texte: _m(None, off=None, ok=False, err="dense KO"),
        pca={"components": "C"},
    )
    ligne = r["questions"][0]
    assert ligne["verdict"] == "UNKNOWN" and ligne["verdict_off_manifold"] == "UNKNOWN"
    assert [a["id"] for a in r["abstentions"]] == ["q_r"]
    assert r["matrice_confusion"]["RELEVANT"]["UNKNOWN"] == 1
    assert r["faux_positifs"] == [] and r["faux_negatifs"] == []


def test_une_exception_de_mesure_devient_unknown_et_ne_propage_pas():
    def boom(texte):
        raise ConnectionError("embedder :8099 muet")

    r = B.evaluer([_q("x", "RELEVANT")], mesurer=boom, pca={"components": "C"})
    assert r["questions"][0]["verdict"] == "UNKNOWN"
    assert "ConnectionError" in (r["questions"][0]["erreur"] or "")


def test_manifold_independant_mesure_l_axe_pca_sans_changer_le_verdict():
    # La base est muette (sqlite KO) : le verdict reste UNKNOWN, mais l'axe PCA est
    # mesure a part par l'embedder, pour que l'hypothese « loin du corpus = hors domaine »
    # reste evaluable sans jamais ranger la question cote sain.
    r = B.evaluer(
        [_q("r", "RELEVANT"), _q("o", "OUT_OF_DOMAIN", "hors_domaine")],
        mesurer=lambda texte: _m(None, off=None, ok=False, err="sqlite KO"),
        mesurer_manifold=lambda texte: 0.9,
        pca={"components": "C"},
    )
    assert [q["verdict"] for q in r["questions"]] == ["UNKNOWN", "UNKNOWN"]
    assert [q["off_manifold"] for q in r["questions"]] == [True, True]
    assert [q["manifold_source"] for q in r["questions"]] == ["independant_8099", "independant_8099"]
    assert r["n_manifold_independant"] == 2
    assert r["matrice_off_manifold_seul"]["RELEVANT"]["OUT_OF_DOMAIN"] == 1
    assert r["matrice_off_manifold_seul"]["OUT_OF_DOMAIN"]["OUT_OF_DOMAIN"] == 1


def test_manifold_independant_ne_remplace_pas_une_mesure_existante():
    r = B.evaluer(
        [_q("r", "RELEVANT")],
        mesurer=lambda texte: _m(False, off=False),
        mesurer_manifold=lambda texte: 0.99,
        pca={"components": "C"},
    )
    ligne = r["questions"][0]
    assert ligne["off_manifold"] is False and ligne["manifold_source"] == "coverage_dense"
    assert r["n_manifold_independant"] == 0


# --------------------------------------------------------------- matrice

def test_matrice_compte_faux_positifs_faux_negatifs_et_abstentions():
    questions = [
        _q("r1", "RELEVANT"),
        _q("r2", "RELEVANT"),
        _q("r3", "RELEVANT"),
        _q("o1", "OUT_OF_DOMAIN", "hors_domaine"),
        _q("o2", "OUT_OF_DOMAIN", "hors_domaine"),
    ]
    mesures = {
        "question r1": _m(False, off=False),   # correct
        "question r2": _m(True, off=True),     # faux negatif
        "question r3": _m(True, off=False),    # faux negatif ; la PCA seule le garde
        "question o1": _m(True, off=True),     # correct
        "question o2": _m(False, off=False),   # faux positif
    }
    r = B.evaluer(questions, mesurer=lambda texte: mesures[texte], pca={"components": "C"})

    assert r["matrice_confusion"]["RELEVANT"] == {"RELEVANT": 1, "OUT_OF_DOMAIN": 2, "UNKNOWN": 0}
    assert r["matrice_confusion"]["OUT_OF_DOMAIN"] == {"RELEVANT": 1, "OUT_OF_DOMAIN": 1, "UNKNOWN": 0}
    assert [l["id"] for l in r["faux_negatifs"]] == ["q_r2", "q_r3"]
    assert [l["id"] for l in r["faux_positifs"]] == ["q_o2"]
    assert r["abstentions"] == []
    assert r["exactitude"] == round(2 / 5, 4)
    # Hypothese « loin du corpus = hors domaine » : la PCA seule NE rejette PAS r3.
    assert r["matrice_off_manifold_seul"]["RELEVANT"]["RELEVANT"] == 2
    assert r["matrice_off_manifold_seul"]["RELEVANT"]["OUT_OF_DOMAIN"] == 1
    assert [l["id"] for l in r["faux_negatifs_off_manifold"]] == ["q_r2"]
    assert [l["id"] for l in r["faux_positifs_off_manifold"]] == ["q_o2"]
    assert r["exactitude_off_manifold"] == round(3 / 5, 4)


def test_le_rapport_compte_par_famille():
    r = B.evaluer(
        [_q("a", "RELEVANT", "noyau"), _q("b", "OUT_OF_DOMAIN", "hors_domaine")],
        mesurer=lambda texte: _m(False, off=False),
        pca={"components": "C"},
    )
    assert r["par_famille"]["noyau"]["n"] == 1
    assert r["par_famille"]["hors_domaine"]["verdicts"]["RELEVANT"] == 1


# --------------------------------------------------------------- jeu versionne

def test_le_jeu_versionne_tient_le_contrat():
    jeu = B.charger_jeu()
    resume = B.valider_jeu(jeu)
    assert resume["n"] >= 40
    familles = resume["familles"]
    assert familles.get("hors_domaine", 0) >= 10
    assert familles.get("noyau", 0) >= 8
    assert familles.get("lacune_nokido", 0) >= 5
    assert familles.get("nouveau_pertinent", 0) >= 5
    assert {q["label"] for q in jeu} == {"RELEVANT", "OUT_OF_DOMAIN"}


def test_valider_jeu_refuse_les_jeux_invalides():
    with pytest.raises(ValueError):
        B.valider_jeu([{"id": "a", "texte": "t", "label": "RELEVANT"}] * 40)  # ids dupliques
    with pytest.raises(ValueError):
        B.valider_jeu([{"id": str(i), "texte": "t", "label": "PEUT_ETRE"} for i in range(40)])
    with pytest.raises(ValueError):
        B.valider_jeu([{"id": str(i), "texte": "t", "label": "RELEVANT"} for i in range(39)])

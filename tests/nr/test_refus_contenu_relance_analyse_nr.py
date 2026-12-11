# -*- coding: utf-8 -*-
"""NR 06/12 ~00 h 30 (canari : 0 fiche ; NixOS __organe refuse (5)/(6), epave fiche_2026-12-02_github_merge_queue_ci
refusee (1)(2)(4) a chaque lot) : un candidat d'analyse refuse pour son CONTENU restait « analyse faite » -- jamais
reanalyse, et il consommait une place de promotion a chaque lot. Refus de contenu = marque ; la promotion le saute
(ANALYSE_A_REFAIRE) ; _etat_analyse le rend ANALYSE_ATTENDUE ; une nouvelle analyse (candidat plus recent) le libere.
Un refus de JURY (JURY_INCOMPLET : juge indisponible) n'est pas un refus de contenu : retente tel quel."""
import importlib.util
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402

_spec = importlib.util.spec_from_file_location("fvr_refus", ROOT / "tools" / "forge_veille_redigerer.py")
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)


def _arbre(tmp_path):
    br_dir = tmp_path / "docs" / "veilles" / "brouillons"
    ca = tmp_path / "docs" / "veilles" / "candidats"
    br_dir.mkdir(parents=True)
    ca.mkdir(parents=True)
    br = br_dir / "brouillon_wj_ab12_t_2026-12-04.md"
    br.write_text("chunks_lus=3\n", encoding="utf-8")
    t = time.time() - 100
    os.utime(br, (t, t))
    org = ca / f"{br.stem}__organe.md"
    org.write_text("x", encoding="utf-8")
    os.utime(org, (t + 10, t + 10))
    return br, ca, org


def test_refus_de_contenu_rend_l_analyse_attendue(tmp_path):
    br, ca, org = _arbre(tmp_path)
    assert W._etat_analyse(ca, br) == "ANALYSE_FAITE"
    W.marquer_refus_contenu(ca, org, "(5) aucune affirmation d'EVIDENCE tiree de la veille")
    assert W._etat_analyse(ca, br) == "ANALYSE_ATTENDUE"
    os.utime(org, None)  # nouvelle analyse : candidat plus recent que la marque
    time.sleep(0.01)
    org.write_text("y", encoding="utf-8")
    assert W._etat_analyse(ca, br) == "ANALYSE_FAITE"


def test_refus_repete_borne_les_reanalyses(tmp_path):
    br, ca, org = _arbre(tmp_path)
    for i in range(W.REFUS_CONTENU_MAX):
        org.write_text("v%d" % i, encoding="utf-8")
        time.sleep(0.01)
        W.marquer_refus_contenu(ca, org, "(1) x")
    assert W._etat_analyse(ca, br) == "REFUS_REPETE"
    import sqlite3
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT, n_ingested INT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_ab12', 't', 'ingere_non_digere', '2026-12-04', 3)")
    r = W.vague_candidats(c, racine=tmp_path, candidat_fn=lambda *a, **k: 1 / 0, escalade_fn=lambda *a, **k: 1 / 0)
    assert [e["motif"] for e in r["ecartes"]] == ["REFUS_REPETE"], r


def test_promotion_marque_le_refus_de_contenu_et_le_saute_ensuite(tmp_path, monkeypatch):
    br, ca, org = _arbre(tmp_path)
    epave = ca / "fiche_2026-12-02_github_merge_queue_ci.md"
    epave.write_text("z", encoding="utf-8")
    appels = []

    def faux(c, *, surface, **k):
        appels.append(Path(c).name)
        return {"statut": "INCOMPLET", "raison": "(1) aucune confrontation au vivant"}
    monkeypatch.setattr(W, "promouvoir_candidat", faux)
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(L, "_veilles_a_digerer", lambda *a: None)
    L.promouvoir_derniers(imprimer=lambda *a, **k: None)
    assert sorted(appels) == sorted([org.name, epave.name])
    appels.clear()
    compte = L.promouvoir_derniers(imprimer=lambda *a, **k: None)
    assert appels == [] and compte.get("ANALYSE_A_REFAIRE") == 2, compte


def test_refus_de_jury_n_est_pas_marque(tmp_path, monkeypatch):
    br, ca, org = _arbre(tmp_path)
    monkeypatch.setattr(W, "promouvoir_candidat",
                        lambda c, *, surface, **k: {"statut": "INCOMPLET", "raison": "JURY_INCOMPLET : 8 affirmation(s)"})
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(L, "_veilles_a_digerer", lambda *a: None)
    L.promouvoir_derniers(imprimer=lambda *a, **k: None)
    assert W._etat_analyse(ca, br) == "ANALYSE_FAITE"


# 07/12 (rattrapage, job_56c90e63aad1) : « jury du code : aucune affirmation ... soutenue » est un VERDICT de jures
# (NOT_SUPPORTED), pas une panne ; non prefixe « ( », il n'etait pas marque et agentevolver etait rejuge a chaque lot
# (22:00, 22:14, 00:59...), jury claude_cli + gemini_cli paye a chaque fois. Liste BLANCHE des verdicts de contenu.
import pytest  # noqa: E402


@pytest.mark.parametrize("raison", [
    "jury du code : aucune affirmation de NOKIDO_EXISTING soutenue par son extrait (3 jugees)",
    "AUCUNE_PREUVE_DE_CODE : 2 citation(s) non resolue(s) : C1 app/x.py:9 ABSENT (fichier absent)",
    "SANS_MATIERE : brouillon sans preuves numerotees E<n>, aucune affirmation de veille jugeable ; brouillon a regenerer",
])
def test_verdict_de_contenu_du_jury_est_marque(tmp_path, monkeypatch, raison):
    br, ca, org = _arbre(tmp_path)
    appels = []

    def faux(c, *, surface, **k):
        appels.append(Path(c).name)
        return {"statut": "INCOMPLET", "raison": raison}
    monkeypatch.setattr(W, "promouvoir_candidat", faux)
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(L, "_veilles_a_digerer", lambda *a: None)
    L.promouvoir_derniers(imprimer=lambda *a, **k: None)
    assert appels == [org.name]
    appels.clear()
    compte = L.promouvoir_derniers(imprimer=lambda *a, **k: None)
    assert appels == [] and compte.get("ANALYSE_A_REFAIRE") == 1, compte


@pytest.mark.parametrize("raison", [
    "JUGE_INDISPONIBLE : jury du code au seul secours lexical (4 affirmation(s)), qui ne certifie jamais",
    "jury du code indisponible (TimeoutError: delai)",
    "verification des lacunes indisponible (OSError: x)",
    "brouillon illisible, jury impossible (OSError)",
])
def test_panne_du_jury_reste_retentee(tmp_path, monkeypatch, raison):
    br, ca, org = _arbre(tmp_path)
    monkeypatch.setattr(W, "promouvoir_candidat",
                        lambda c, *, surface, **k: {"statut": "INCOMPLET", "raison": raison})
    monkeypatch.setattr(W, "_racine_depot", lambda: tmp_path)
    monkeypatch.setattr(L, "_veilles_a_digerer", lambda *a: None)
    L.promouvoir_derniers(imprimer=lambda *a, **k: None)
    assert W._etat_analyse(ca, br) == "ANALYSE_FAITE"

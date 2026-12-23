# -*- coding: utf-8 -*-
"""Non-regression -- la reprise d'une preuve compare le CONTEXTE d'environnement, hors compte.

SPEC_CI_ACCELEREE_2026-12-12.md l.104 : « avant d'activer tout magasin de verdicts, la comparaison d'empreinte
d'environnement incomplete de reprenable() doit etre remplacee [...] Toute absence d'un fait requis produit
NON_MESURE / UNKNOWN et interdit la reprise. »

Avant ce correctif, `reprenable()` ignorait `environment_fingerprint` (il porte le compte, different par
construction entre le runner et l'owner) : interpreteur, env et fichiers residents du profil pouvaient differer
sans que la reprise le voie -> faux vert repris. Le correctif projette le contexte HORS compte et l'exige des deux
cotes (liste blanche : absent = refus).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_ci_proof as P  # noqa: E402

SHA = "a" * 40
SUBSTRAT = {"arch": "AMD64", "processeur": "x", "modele_cpu": "Ryzen", "cpu_count": 16, "os": "Windows 11",
            "modules": {}}


def _ctx(compte="user", interpreteur="3.14.0", poste="e1"):
    return {"postes": {"CLAUDE.md": {"empreinte": poste, "etat": "PRESENT", "motif": "resident du profil"}},
            "compte": compte, "interpreteur": interpreteur, "env": "laforge_py314", "env_empreinte": "p" * 16,
            "NON_COUVERT": ["texte libre"]}


def _preuve(ctx_hash):
    return P.manifeste(target_sha=SHA[:9], process_state="CAPTURED", certification_state="SUITE_COMPLETE",
                       test_plan_hash="p", ci_contract_hash="c", environment_fingerprint="env", observed_head=SHA,
                       dependency_lock_hash="L", dependency_match="CONFORME", substrat=dict(SUBSTRAT),
                       contexte_reprise_hash=ctx_hash, execution_id="ci-reference-ctx")  # requis schema 3


def _attendu(ctx_hash):
    return {"plan": "p", "contrat": "c", "lock": "L", "match": "CONFORME", "substrat": dict(SUBSTRAT),
            "tree": None, "contexte": ctx_hash}


def test_le_compte_ne_change_pas_l_empreinte_de_reprise():
    assert P.contexte_reprise(_ctx(compte="user")) == P.contexte_reprise(_ctx(compte="LaForgeSbxExec"))


def test_interpreteur_ou_poste_du_profil_change_l_empreinte():
    base = P.contexte_reprise(_ctx())
    assert P.contexte_reprise(_ctx(interpreteur="3.12.9")) != base
    assert P.contexte_reprise(_ctx(poste="e2")) != base


def test_contexte_illisible_rend_none():
    assert P.contexte_reprise(None) is None
    assert P.contexte_reprise("hash-seul") is None


def test_meme_contexte_est_repris():
    h = P.contexte_reprise(_ctx())
    assert P.reprenable(_preuve(h), SHA, _attendu(h)) == (True, "")


def test_contexte_different_refuse():
    ok, motif = P.reprenable(_preuve(P.contexte_reprise(_ctx())), SHA,
                             _attendu(P.contexte_reprise(_ctx(interpreteur="3.12.9"))))
    assert not ok and "contexte" in motif


def test_preuve_sans_contexte_refuse_non_mesure():
    # Les preuves anterieures au correctif ne portent pas le champ : elles ne sont plus reprenables.
    ok, motif = P.reprenable(_preuve(None), SHA, _attendu(P.contexte_reprise(_ctx())))
    assert not ok and "NON_MESURE" in motif


def test_repreneur_sans_contexte_refuse_non_mesure():
    ok, motif = P.reprenable(_preuve(P.contexte_reprise(_ctx())), SHA, _attendu(None))
    assert not ok and "NON_MESURE" in motif


def test_champ_absent_est_declare_non_couvert():
    assert "contexte_reprise_hash" in _preuve(None)["non_couvert"]


# --- 22/12 : la reprise compare le FAIT JUGE d'un poste du profil, pas ses octets ------------------------------------
# Mesure (job_a859a4c6e561) : CI de reference verte sur 0f4e023db, puis une note ajoutee a MEMORY.md, et le runner a
# refuse la preuve : push rouge sans aucun test en echec. Le seul juge de ce fichier compare sa TAILLE a un plafond.

def _index(monkeypatch, chemin):
    import forge_context_budget as B
    monkeypatch.setattr(B, "RESIDENT_PROFIL", [("MEMORY.md", chemin)])
    return B


def test_une_note_ajoutee_sous_le_plafond_n_invalide_pas_la_preuve(monkeypatch, tmp_path):
    import ci_local
    f = tmp_path / "MEMORY.md"
    _index(monkeypatch, f)
    f.write_bytes(b"a" * 100)
    avant = ci_local.empreinte_contexte()
    f.write_bytes(b"b" * 200)
    apres = ci_local.empreinte_contexte()
    assert P.contexte_reprise(avant) == P.contexte_reprise(apres) is not None
    # La difference reste NOMMEE dans le diagnostic : on cesse de refuser, pas de montrer.
    assert "MEMORY.md" in ci_local.comparer_contexte(avant, apres)["divergences"]


def test_franchir_le_plafond_invalide_la_preuve(monkeypatch, tmp_path):
    import ci_local
    f = tmp_path / "MEMORY.md"
    plafond = _index(monkeypatch, f).BUDGETS["memoire"]
    f.write_bytes(b"a" * plafond)
    tenu = P.contexte_reprise(ci_local.empreinte_contexte())
    f.write_bytes(b"a" * (plafond + 1))
    depasse = P.contexte_reprise(ci_local.empreinte_contexte())
    assert tenu and depasse and tenu != depasse


def test_poste_du_profil_non_mesure_interdit_la_reprise(monkeypatch, tmp_path):
    import ci_local
    _index(monkeypatch, tmp_path / "absent.md")
    assert P.contexte_reprise(ci_local.empreinte_contexte()) is None


def test_deux_postes_illisibles_ne_sont_pas_identiques():
    assert P.contexte_reprise(_ctx(poste="ILLISIBLE:PermissionError")) is None


def test_tout_poste_du_profil_declare_son_fait_juge():
    # Un poste ajoute demain sans juge connu doit refuser (None), jamais passer en silence.
    import forge_context_budget as B
    assert {nom for nom, _ in B.RESIDENT_PROFIL} <= set(B.faits_juges_profil())

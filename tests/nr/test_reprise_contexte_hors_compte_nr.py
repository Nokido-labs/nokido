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

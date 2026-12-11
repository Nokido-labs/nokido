# -*- coding: utf-8 -*-
"""NR 06/12 (decision owner, choix multiple « Inscrire SOIF_EPISTEMIQUE ») : le portail de digestion bloquant (owner
25/11) refusait toute veille signee SOIF_EPISTEMIQUE -- surface absente de SURFACES_VALIDES. Mesure job_bb8587aaf8cc :
derniere veille de la soif le 21/11 (37 avant, 4 tous les 2-3 jours), ZERO depuis ; canari torpeur job_6361a9e9a3bb
refuse au meme endroit (« surface non repertoriee »). Les NR soif remplacaient create_job : aucun ne passait le gate.
Les autres regles du portail restent intactes."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_watch_agent as W  # noqa: E402


def test_la_soif_est_une_surface_repertoriee():
    ok, motif = W.verifier_gate_digestion("create_job", {"theme": "torpeur", "idea_id": "soif_pistes"},
                                          agent="SOIF_EPISTEMIQUE")
    assert ok, motif


def test_une_surface_inconnue_reste_refusee():
    ok, motif = W.verifier_gate_digestion("create_job", {"theme": "torpeur"}, agent="ORGANE_FANTOME")
    assert not ok and "surface non repertoriee" in motif


def test_la_soif_ne_passe_pas_la_regle_t10():
    ok, _ = W.verifier_gate_digestion("create_job", {"theme": "CI/CD pipeline best practices", "idea_id": "x"},
                                      agent="SOIF_EPISTEMIQUE")
    # meme refus que pour toute autre surface si le theme tombe sous T10 ; sinon admis -- jamais une exemption
    ok_ref, _ = W.verifier_gate_digestion("create_job", {"theme": "CI/CD pipeline best practices", "idea_id": "x"},
                                          agent="SYSTEM")
    assert ok == ok_ref

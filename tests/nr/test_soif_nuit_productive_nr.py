"""NR « nuit productive » (decision owner 2026-12-03).

Mesure qui l'impose (job_2be58ee02d75) : la nuit, personne ne pose de question, donc
besoin < SEUIL_EXAMEN ; l'echeance etait de 24 h -> examen EN_ATTENTE a chaque cycle.
Et quand l'examen tournait, le gap d'INTENTION de rang 1 etait INTERNE (enquete de code,
souvent en doublon) : 0 veille, alors que d'autres rangs pouvaient demander du savoir
externe.

Deux voies, un NR chacune :
1. fenetre NUIT (phases circadiennes NREM1/NREM3/REM) : echeance courte ;
   phase ILLISIBLE -> pas de fenetre nuit (une mesure manquee ne reveille pas 4,6 Go).
2. repli sur le premier rang EXTERNE quand le rang 1 ne part pas en veille, par le
   chemin reel `run_once`.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
import types
from datetime import datetime

from nokido_agent.tools import forge_epistemic_daemon as dm


def _sans_demande(monkeypatch, tmp_path, age_marque_s):
    marque = tmp_path / "soif_dernier_examen"
    marque.write_text("x", encoding="utf-8")
    t = time.time() - age_marque_s
    os.utime(marque, (t, t))
    monkeypatch.setattr(dm, "_marque_dernier_examen", lambda: marque)
    monkeypatch.setattr(dm, "_demande_manuelle", lambda: tmp_path / "absente.wanted")
    monkeypatch.setattr(dm, "_journal", lambda *a, **k: None)


def test_la_nuit_l_echeance_est_courte(monkeypatch, tmp_path):
    _sans_demande(monkeypatch, tmp_path, 5 * 3600)
    monkeypatch.setattr(dm, "_phase_nuit", lambda *a, **k: True)
    motif = dm._decision_examen(0)
    assert motif and "nuit" in motif


def test_le_jour_l_echeance_reste_longue(monkeypatch, tmp_path):
    _sans_demande(monkeypatch, tmp_path, 5 * 3600)
    monkeypatch.setattr(dm, "_phase_nuit", lambda *a, **k: False)
    assert dm._decision_examen(0) is None


def test_phase_illisible_ne_declenche_pas(monkeypatch, tmp_path):
    _sans_demande(monkeypatch, tmp_path, 5 * 3600)
    monkeypatch.setattr(dm, "_phase_nuit", lambda *a, **k: None)
    assert dm._decision_examen(0) is None


def test_phase_nuit_lit_le_circadien():
    assert dm._phase_nuit(datetime(2026, 12, 3, 3, 0)) is True
    assert dm._phase_nuit(datetime(2026, 12, 3, 23, 30)) is True
    assert dm._phase_nuit(datetime(2026, 12, 3, 12, 0)) is False


def test_rang_externe_suivant_saute_interne_et_refractaire():
    notes = [(-2.0, "a interne", {}), (-1.8, "b deja vu", {}), (-1.5, "c externe", {}), (-1.0, "d", {})]
    choix = dm._rang_externe_suivant(notes, deja_vu=lambda q: q.startswith("b"),
                                     interne=lambda q: ["preuve"] if q.startswith("a") else [])
    assert choix[1] == "c externe"
    assert dm._rang_externe_suivant(notes, deja_vu=lambda q: False, interne=lambda q: ["p"]) is None


def test_run_once_part_en_veille_sur_le_rang_externe(monkeypatch, tmp_path):
    """Chemin REEL : rang 1 INTERNE -> enquete de code ; la veille part sur le rang externe."""
    q_int, q_ext = "item roadmap interne P0", "veille externe sur le savoir X"
    lances = []
    monkeypatch.setattr(dm, "AUTO_VEILLE", True)
    monkeypatch.setattr(dm, "_interoceptive_split", lambda *a, **k: {"soif": [], "soin": []})
    monkeypatch.setattr(dm, "_intentional_split", lambda *a, **k: [q_int, q_ext])
    monkeypatch.setattr(dm, "effecteur_enquete", lambda *a, **k: {"evenements": []})
    monkeypatch.setattr(dm, "_decision_examen", lambda besoin: "test")
    monkeypatch.setattr(dm, "_reveiller_piliers_sous_veto", lambda motif: (True, "test"))
    monkeypatch.setattr(dm, "_battre_progres", lambda: None)
    monkeypatch.setattr(dm, "_journal", lambda *a, **k: None)
    monkeypatch.setattr(dm, "_marque_dernier_examen", lambda: tmp_path / "marque")
    monkeypatch.setattr(dm, "_demande_manuelle", lambda: tmp_path / "demande.wanted")
    monkeypatch.setattr(dm, "_remesurer_lacunes", lambda *a, **k: {})
    monkeypatch.setattr(dm, "_mesurer_homologues", lambda *a, **k: {})
    monkeypatch.setattr(dm, "_manque_interne", lambda q: ["roadmap"] if q == q_int else [])
    monkeypatch.setattr(dm, "_enquete_code_interne", lambda *a, **k: {"statut": "REFUSEE", "motif": "doublon"})
    monkeypatch.setattr(dm, "_propose_gap", lambda *a, **k: {"cle": "k_test"})
    scores = {q_int: -2.0, q_ext: -1.5}
    monkeypatch.setattr(dm.ev, "coverage_dense", lambda q: {"ok": True, "score": scores[q], "verdict": "x"})
    monkeypatch.setattr(dm, "_creer_veille_soif", lambda q, urls=None, **kw: lances.append(q) or "wj_nr")  # besoin_ref
    monkeypatch.setattr(dm.ev, "debuter_enquete", lambda *a, **k: None)
    monkeypatch.setattr(dm, "_issue_veille", lambda spec: "test")
    faux = types.ModuleType("nokido_agent.app.forge_active_inference")
    faux.observe_signal = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_active_inference", faux)
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE query_log (query_text TEXT, timestamp REAL)")
    res = dm.run_once(conn)
    assert lances == [q_ext]
    assert res["veilles"] == 1
    assert (res["intention_gap"] or {}).get("repli_externe", {}).get("query") == q_ext


def test_run_once_rang_1_externe_pas_de_double_veille(monkeypatch, tmp_path):
    """Rang 1 deja externe et lance : le repli ne relance rien (cap 1/cycle)."""
    lances = []
    q1, q2 = "externe un", "externe deux"
    for nom, val in {
        "AUTO_VEILLE": True, "_battre_progres": lambda: None, "_journal": lambda *a, **k: None,
        "_interoceptive_split": lambda *a, **k: {"soif": [], "soin": []},
        "_intentional_split": lambda *a, **k: [q1, q2],
        "effecteur_enquete": lambda *a, **k: {"evenements": []},
        "_decision_examen": lambda besoin: "test",
        "_reveiller_piliers_sous_veto": lambda motif: (True, "test"),
        "_marque_dernier_examen": lambda: tmp_path / "marque",
        "_demande_manuelle": lambda: tmp_path / "demande.wanted",
        "_remesurer_lacunes": lambda *a, **k: {}, "_mesurer_homologues": lambda *a, **k: {},
        "_manque_interne": lambda q: [], "_propose_gap": lambda *a, **k: {"cle": "k"},
        "_issue_veille": lambda spec: "test",
    }.items():
        monkeypatch.setattr(dm, nom, val)
    monkeypatch.setattr(dm.ev, "coverage_dense", lambda q: {"ok": True, "score": -1.0, "verdict": "x"})
    monkeypatch.setattr(dm, "_creer_veille_soif", lambda q, urls=None, **kw: lances.append(q) or "wj_nr")  # besoin_ref
    monkeypatch.setattr(dm.ev, "debuter_enquete", lambda *a, **k: None)
    faux = types.ModuleType("nokido_agent.app.forge_active_inference")
    faux.observe_signal = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_active_inference", faux)
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE query_log (query_text TEXT, timestamp REAL)")
    res = dm.run_once(conn)
    assert len(lances) == 1 and res["veilles"] == 1

# -*- coding: utf-8 -*-
"""NR -- le demon epistemique bat sur le COEUR (forge_heartbeat.Cadence), pas sur son cycle de travail.

Owner 18/11 : « dans un corps un battement de coeur n'est jamais aussi lent ». Inventaire (job_12f604429482) : coeur a
33,7 s, mais NokidoEpistemicSoif ne battait qu'en dormant (tranches de 60 s) et JAMAIS pendant un cycle -- pouls a
536 s apres un redemarrage, « lent » et « mort » indiscernables. Patron : Cadence (owner 03/09, hebbian_linker) --
tick = POULS cale sur le coeur, travail du tous les cycle_s, PROGRESSION et TRAVAIL EN COURS publies a part.
Exigences : la boucle passe par Cadence(nom du pouls, cycle_s=interval) ; un cycle reussi -> cycle_termine(ok=True) ;
un cycle en echec -> cycle_termine(ok=False), jamais un silence.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def demon(monkeypatch, tmp_path):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location("forge_epistemic_daemon_nr_coeur", ROOT / "tools" / "forge_epistemic_daemon.py")
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    monkeypatch.setattr(d, "db_path", lambda: str(tmp_path / "rag.db"))
    monkeypatch.setattr(d, "_journal", lambda m: None)
    monkeypatch.setattr(d, "_lever_veto_examen", lambda: None)
    monkeypatch.setattr(d, "_transition_blocage", lambda e, r: (None, None))
    appels = []

    class FausseCadence:
        def __init__(self, nom, cycle_s, **k):
            appels.append(("cadence", nom, cycle_s))

        def tour(self):
            appels.append("tour")
            return True

        def cycle_termine(self, ok=True, **extra):
            appels.append(("fin", ok))

        def dormir(self, stop=None):
            appels.append("dormir")

    from nokido_agent.app import forge_heartbeat as HB
    monkeypatch.setattr(HB, "Cadence", FausseCadence)
    return d, appels


def test_un_cycle_reussi_passe_par_la_cadence_du_coeur(demon, monkeypatch):
    d, appels = demon
    monkeypatch.setattr(d, "run_once", lambda conn: {"examinees": 0, "gaps": 0, "veilles": 0})
    assert d.run(900, True) == 0
    assert ("cadence", "epistemic_daemon", 900) in appels and "tour" in appels and ("fin", True) in appels


def test_un_cycle_en_echec_le_dit(demon, monkeypatch):
    d, appels = demon

    def panne(conn):
        raise RuntimeError("dependance endormie")
    monkeypatch.setattr(d, "run_once", panne)
    assert d.run(900, True) == 4
    assert ("fin", False) in appels

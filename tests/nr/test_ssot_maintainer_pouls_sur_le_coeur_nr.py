# -*- coding: utf-8 -*-
"""NR -- le mainteneur SSoT (mode --daemon) bat sur le COEUR (forge_heartbeat.Cadence), pas sur son cycle de 300 s.

Exigences : la boucle passe par Cadence("ssot_maintainer", cycle_s=interval_s) ;
un cycle reussi -> cycle_termine(ok=True, ...) ;
un cycle en echec -> cycle_termine(ok=False, ...), jamais un silence.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def mainteneur(monkeypatch):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "app"))
    spec = importlib.util.spec_from_file_location(
        "forge_ssot_maintainer_nr_coeur",
        ROOT / "app" / "forge_ssot_maintainer.py",
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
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
    return m, appels


def test_un_cycle_reussi_passe_par_la_cadence_du_coeur(mainteneur, monkeypatch):
    m, appels = mainteneur
    monkeypatch.setattr(m, "refresh_all", lambda: {"ok": True})
    assert m.run_daemon(300, once=True) == 0
    assert ("cadence", "ssot_maintainer", 300) in appels
    assert "tour" in appels
    assert ("fin", True) in appels


def test_un_cycle_en_echec_le_dit(mainteneur, monkeypatch):
    m, appels = mainteneur

    def panne():
        raise RuntimeError("docs verrouilles")

    monkeypatch.setattr(m, "refresh_all", panne)
    assert m.run_daemon(300, once=True) == 4
    assert ("fin", False) in appels

# -*- coding: utf-8 -*-
"""NR -- health_diagnostic bat sur le COEUR (forge_heartbeat.Cadence), pas sur time.sleep."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def diagnostic(monkeypatch):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "app"))
    spec = importlib.util.spec_from_file_location(
        "forge_health_diagnostic_nr_coeur",
        ROOT / "app" / "forge_health_diagnostic.py",
    )
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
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
    monkeypatch.setattr(sys, "argv", ["forge_health_diagnostic.py", "--once", "--interval", "1800"])
    return d, appels


def test_un_cycle_reussi_passe_par_la_cadence_du_coeur(diagnostic, monkeypatch):
    d, appels = diagnostic
    monkeypatch.setattr(
        d,
        "run_cycle",
        lambda: {"score": 95, "gaps_count": 1, "json": "a.json", "report": "a.md"},
    )
    assert d.main() == 0
    assert ("cadence", "health_diagnostic", 1800) in appels
    assert "tour" in appels
    assert ("fin", True) in appels


def test_un_cycle_en_echec_le_dit(diagnostic, monkeypatch):
    d, appels = diagnostic

    def panne():
        raise RuntimeError("dependance endormie")

    monkeypatch.setattr(d, "run_cycle", panne)
    assert d.main() == 4
    assert ("fin", False) in appels

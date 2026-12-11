# -*- coding: utf-8 -*-
"""NR -- log_retention bat sur le COEUR (forge_heartbeat.Cadence), pas sur son cycle de travail.

Exigences : la boucle daemon passe par Cadence("log_retention", cycle_s=INTERVAL_S) ;
un cycle reussi -> cycle_termine(ok=True) ; un cycle en echec -> cycle_termine(ok=False).
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


class _StopLoop(BaseException):
    pass


@pytest.fixture()
def retention(monkeypatch):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location(
        "forge_log_retention_nr_coeur",
        ROOT / "tools" / "forge_log_retention.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    appels = []

    class FausseCadence:
        def __init__(self, nom, cycle_s, **k):
            appels.append(("cadence", nom, cycle_s))

        def tour(self):
            appels.append("tour")
            return True

        def cycle_termine(self, ok=True, **extra):
            appels.append(("fin", ok))
            raise _StopLoop()

        def dormir(self, stop=None):
            appels.append("dormir")
            raise _StopLoop()

    from app import forge_heartbeat as HB
    monkeypatch.setattr(HB, "Cadence", FausseCadence)
    try:
        from nokido_agent.app import forge_heartbeat as HB_pkg
        monkeypatch.setattr(HB_pkg, "Cadence", FausseCadence)
    except ImportError:
        pass
    monkeypatch.setattr(sys, "argv", ["forge_log_retention.py", "--daemon"])
    return mod, appels


def test_un_cycle_reussi_passe_par_la_cadence_du_coeur(retention, monkeypatch):
    mod, appels = retention
    monkeypatch.setattr(mod, "run_retention", lambda dry=False: {"ok": True})
    with pytest.raises(_StopLoop):
        mod.main()
    assert ("cadence", "log_retention", mod.INTERVAL_S) in appels
    assert "tour" in appels
    assert ("fin", True) in appels


def test_un_cycle_en_echec_le_dit(retention, monkeypatch):
    mod, appels = retention

    def panne(dry=False):
        raise RuntimeError("base verrouillee")

    monkeypatch.setattr(mod, "run_retention", panne)
    with pytest.raises(_StopLoop):
        mod.main()
    assert ("fin", False) in appels

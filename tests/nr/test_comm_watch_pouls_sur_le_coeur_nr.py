# -*- coding: utf-8 -*-
"""NR -- comm_watch bat sur le COEUR (forge_heartbeat.Cadence), pas sur son cycle de travail."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


class _StopBoucle(BaseException):
    pass


@pytest.fixture()
def comm_watch(monkeypatch):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location(
        "forge_comm_watch_nr_coeur", ROOT / "tools" / "forge_comm_watch.py"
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

        def dormir(self, stop=None):
            appels.append("dormir")
            raise _StopBoucle()

    from nokido_agent.app import forge_heartbeat as HB
    monkeypatch.setattr(HB, "Cadence", FausseCadence)
    return mod, appels


def test_un_cycle_reussi_passe_par_la_cadence_du_coeur(comm_watch, monkeypatch):
    mod, appels = comm_watch
    monkeypatch.setattr(mod, "run_once", lambda: [])
    with pytest.raises(_StopBoucle):
        mod.main(["--daemon", "--interval=900"])
    assert ("cadence", "comm_watch", 900) in appels
    assert "tour" in appels
    assert ("fin", True) in appels


def test_un_cycle_en_echec_le_dit(comm_watch, monkeypatch):
    mod, appels = comm_watch

    def panne():
        raise RuntimeError("disque indisponible")

    monkeypatch.setattr(mod, "run_once", panne)
    with pytest.raises(_StopBoucle):
        mod.main(["--daemon", "--interval=900"])
    assert ("fin", False) in appels

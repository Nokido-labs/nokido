# -*- coding: utf-8 -*-
"""NR -- forge_ingestion_pipeline : organe reflexe qui bat sur le coeur (Cadence).

Exigences :
  (1) Un evenement recu dans la file est traite IMMEDIATEMENT (sans attendre cycle_s / cad.tour()).
  (2) Pendant l'attente (tranches de cad.tick_s), le pouls bat (battre/dormir appele).
  (3) Un echec de scan_and_process est declare via cad.cycle_termine(ok=False).
"""
import importlib.util
import queue
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def pipeline(monkeypatch, tmp_path):
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location(
        "forge_ingestion_pipeline_nr_coeur",
        ROOT / "app" / "forge_ingestion_pipeline.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "WATCH_DIR", tmp_path / "watch")
    appels = []

    class FausseCadence:
        tick_s = 0.01

        def __init__(self, nom, cycle_s, **k):
            appels.append(("cadence", nom, cycle_s))

        def tour(self):
            appels.append("tour")
            return False

        def cycle_termine(self, ok=True, **extra):
            appels.append(("fin", ok))

        def battre(self):
            appels.append("battre")
            return True

        def dormir(self, stop=None):
            appels.append("dormir")

    from nokido_agent.app import forge_heartbeat as HB
    monkeypatch.setattr(HB, "Cadence", FausseCadence)

    # Faux watchdog pour determinisme sans dependance OS
    class FauxObserver:
        def schedule(self, handler, path, recursive=False):
            pass

        def start(self):
            pass

        def stop(self):
            pass

        def join(self, timeout=None):
            pass

    fake_obs_mod = types.ModuleType("watchdog.observers")
    fake_obs_mod.Observer = FauxObserver
    fake_evt_mod = types.ModuleType("watchdog.events")
    fake_evt_mod.FileSystemEventHandler = object
    fake_wd = types.ModuleType("watchdog")
    monkeypatch.setitem(sys.modules, "watchdog", fake_wd)
    monkeypatch.setitem(sys.modules, "watchdog.observers", fake_obs_mod)
    monkeypatch.setitem(sys.modules, "watchdog.events", fake_evt_mod)

    return mod, appels


def test_evenement_traite_sans_attendre_cycle_s(pipeline, monkeypatch):
    mod, appels = pipeline
    scans = []

    def faux_scan(top_k=10):
        scans.append(top_k)
        if len(scans) >= 2:
            raise KeyboardInterrupt("arret test")
        return {"processed": 1}

    class FausseQueue:
        def __init__(self, maxsize=0):
            self._items = [{"path": "a.txt", "kind": "created"}]

        def get(self, timeout=None):
            if self._items:
                return self._items.pop(0)
            raise queue.Empty()

    monkeypatch.setattr(mod, "scan_and_process", faux_scan)
    monkeypatch.setattr(queue, "Queue", FausseQueue)

    mod.daemon_loop(interval_s=300, top_k=5)
    # 2 scans (boot + event) sans jamais avoir eu besoin que cad.tour() retourne True
    assert len(scans) == 2
    assert ("fin", True) in appels
    assert "battre" in appels


def test_pouls_bat_pendant_attente_et_echec_declare_ok_false(pipeline, monkeypatch):
    mod, appels = pipeline
    tours = []

    def faux_scan(top_k=10):
        tours.append("scan")
        if len(tours) == 1:
            return {"processed": 0}
        raise RuntimeError("panne scan")

    class FausseQueueVide:
        def __init__(self, maxsize=0):
            self._vides = 0

        def get(self, timeout=None):
            self._vides += 1
            if self._vides >= 3:
                raise KeyboardInterrupt("arret test")
            raise queue.Empty()

    monkeypatch.setattr(mod, "scan_and_process", faux_scan)
    monkeypatch.setattr(queue, "Queue", FausseQueueVide)

    # Premier scan OK, puis 2 tranches vides -> battre appele pendant l'attente
    mod.daemon_loop(interval_s=300, top_k=5)
    assert appels.count("battre") >= 2
    assert "tour" in appels

    # Verification que l'echec est declare ok=False
    appels.clear()
    tours.clear()

    def scan_en_echec(top_k=10):
        raise RuntimeError("erreur fatale")

    class FausseQueueUnEvent:
        def __init__(self, maxsize=0):
            self._n = 0

        def get(self, timeout=None):
            self._n += 1
            if self._n == 1:
                return {"path": "b.txt", "kind": "created"}
            raise KeyboardInterrupt("arret test")

    monkeypatch.setattr(mod, "scan_and_process", scan_en_echec)
    monkeypatch.setattr(queue, "Queue", FausseQueueUnEvent)

    mod.daemon_loop(interval_s=300, top_k=5)
    assert ("fin", False) in appels

# -*- coding: utf-8 -*-
"""NR -- l'organe afferent bat sur le COEUR (forge_heartbeat.Cadence), pas sur son cycle de travail."""
import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


class _ArretBoucle(BaseException):
    pass


@pytest.fixture()
def afferent(monkeypatch):
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location(
        "forge_organ_afferent_nr_coeur",
        ROOT / "app" / "forge_organ_afferent.py",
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
            raise _ArretBoucle()

    from nokido_agent.app import forge_heartbeat as HB

    monkeypatch.setattr(HB, "Cadence", FausseCadence)
    monkeypatch.setattr(mod.spine, "collecter", lambda: {"ingeres": 0, "refuses": 0})
    faux_diag = types.SimpleNamespace(run_cycle=lambda: {"score": 100, "gaps": []})
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_health_diagnostic", faux_diag)
    return mod, appels


def test_un_cycle_reussi_passe_par_la_cadence_du_coeur(afferent, monkeypatch):
    mod, appels = afferent
    monkeypatch.setattr(mod, "battre_medies", lambda: {"hub": {"etat": "emis"}})
    with pytest.raises(_ArretBoucle):
        mod.boucle(300.0)
    assert ("cadence", "organ_afferent", 300.0) in appels
    assert "tour" in appels
    assert ("fin", True) in appels


def test_un_cycle_en_echec_le_dit(afferent, monkeypatch):
    mod, appels = afferent

    def panne():
        raise RuntimeError("dependance endormie")

    monkeypatch.setattr(mod, "battre_medies", panne)
    with pytest.raises(_ArretBoucle):
        mod.boucle(300.0)
    assert ("fin", False) in appels

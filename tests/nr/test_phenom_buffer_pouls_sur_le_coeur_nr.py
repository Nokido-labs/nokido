# -*- coding: utf-8 -*-
"""NR -- phenom_buffer bat sur le COEUR (forge_heartbeat.Cadence), pas sur son cycle de travail.

Exigences : la boucle serve() passe par Cadence("phenom_buffer", cycle_s=interval) ;
un cycle reussi -> cycle_termine(ok=True) ; un cycle en echec -> cycle_termine(ok=False).
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def phenom(monkeypatch):
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "app"))
    spec = importlib.util.spec_from_file_location(
        "forge_phenomenological_buffer_nr_coeur",
        ROOT / "app" / "forge_phenomenological_buffer.py",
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

    import forge_heartbeat as HB
    monkeypatch.setattr(HB, "Cadence", FausseCadence)
    return mod, appels


def test_un_cycle_reussi_passe_par_la_cadence_du_coeur(phenom, monkeypatch):
    mod, appels = phenom
    monkeypatch.setattr(mod, "update", lambda use_llm=False: "etat nominal")
    mod.serve(interval=300, rounds=1, use_llm=False)
    assert ("cadence", "phenom_buffer", 300) in appels
    assert "tour" in appels
    assert ("fin", True) in appels


def test_un_cycle_en_echec_le_dit(phenom, monkeypatch):
    mod, appels = phenom

    def panne(use_llm=False):
        raise RuntimeError("dependance endormie")

    monkeypatch.setattr(mod, "update", panne)
    mod.serve(interval=300, rounds=1, use_llm=False)
    assert ("fin", False) in appels

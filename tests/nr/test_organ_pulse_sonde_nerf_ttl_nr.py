# -*- coding: utf-8 -*-
"""NR -- 26/11 : le lot A (fba73c167) isole plug_report() dans un sous-processus (RAM rendue a l'OS), mais ce
sous-processus reimporte TOUS les modules coeur a chaque pouls : la RAM etait echangee contre du CPU recurrent.
Le rapport est garde NERVE_PROBE_TTL_S ; deux pouls rapproches ne lancent qu'une sonde."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("organ_pulse_ttl", ROOT / "tools" / "forge_organ_pulse.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_deux_pouls_rapproches_une_seule_sonde(monkeypatch):
    m = _module()
    appels = []

    class _R:
        returncode = 0
        stdout = "@@" + json.dumps({"severed": [], "plugged": ["a"]})

    def faux_run(*a, **k):
        appels.append(a)
        return _R()

    monkeypatch.setattr(subprocess, "run", faux_run)
    m._NERVE_CACHE = None
    m._check_nerve_plug()
    m._check_nerve_plug()
    assert len(appels) == 1
    assert m.NERVE_PROBE_TTL_S >= 600

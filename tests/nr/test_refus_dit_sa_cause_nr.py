# -*- coding: utf-8 -*-
"""NR consigne S (26/11) : un refus ou une alerte de pression NOMME sa cause."""
from __future__ import annotations

from unittest.mock import patch

from nokido_agent.app import forge_resource_manager as rm
from nokido_agent.tools import forge_organ_pulse as op


def _snap(**kw):
    s = {"ram_pct": 40.0, "cpu_pct": 10.0, "gpu_pct": None, "disk_pct": 50.0, "tdr_recent": 0,
         "ts": 0.0, "top_procs": []}
    s.update(kw)
    return s


def _cause(snap):
    with patch.object(rm, "get_snapshot", return_value=snap), \
            patch.object(rm, "fresh_ram_pct", return_value=(snap["ram_pct"], "psutil", True)):
        return (rm.throttle_cause(cortisol_threshold=1.01, tdr_quarantine=False),
                rm.should_throttle(cortisol_threshold=1.01, tdr_quarantine=False))


def test_refus_cpu_nomme_cpu():
    cause, trop = _cause(_snap(cpu_pct=97.0))
    assert trop is True
    assert cause[0] == "CPU" and cause[1] == 97.0


def test_refus_disque_nomme_disque():
    cause, trop = _cause(_snap(disk_pct=99.0))
    assert trop is True and cause[0] == "DISQUE"


def test_pas_de_pression_pas_de_cause():
    cause, trop = _cause(_snap())
    assert trop is False and cause is None


def test_alerte_ram_cite_le_processus():
    top = [{"pid": 4242, "name": "gros_python.exe", "ram_gb": 7.5},
           {"pid": 1, "name": "b.exe", "ram_gb": 1.0}]
    with patch.object(rm, "get_snapshot", return_value=_snap(top_procs=top)), \
            patch("psutil.virtual_memory") as vm:
        vm.return_value.percent = 93.0
        etat, detail = op._check_ram()
    assert etat == op.EMBOLIE
    assert "gros_python.exe" in detail and "4242" in detail

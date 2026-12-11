# -*- coding: utf-8 -*-
"""NR -- 24/11 gpu.temperature_c / gpu.puissance sortent de D3DKMT (type 62) au lieu d'un {} silencieux.

Mesure (job_eda4fe282bb5) : D3DKMT rend temp=500 (50,0 C) power=50 sur l'iGPU, mais _d3dkmt_perf_igpu passait
ctypes.byref(perf) dans un champ c_void_p -> TypeError avale par un except marque muet-ok : canaux toujours absents.
Contrat : avec un gdi32 qui remplit la structure, la fonction rend gtmp et gpwr ; une panne est DITE une fois.
"""
import ctypes
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="ctypes.wintypes Windows")


def _module():
    spec = importlib.util.spec_from_file_location("vitals_d3dkmt_nr", ROOT / "app" / "forge_vitals_channels.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class _FauxGdi32:
    def D3DKMTEnumAdapters2(self, ref):
        enum = ref._obj
        if enum.pAdapters:
            enum.pAdapters[0].hAdapter = 42
        enum.NumAdapters = 1
        return 0

    def D3DKMTQueryAdapterInfo(self, ref):
        q = ref._obj
        if not isinstance(q.pPrivateDriverData, int):
            raise TypeError("pPrivateDriverData doit etre une adresse")
        # D3DKMT_ADAPTER_PERFDATA (64 o) : FanRPM @48, Power @52, Temperature @56
        temp = ctypes.c_ulong.from_address(q.pPrivateDriverData + 56)
        power = ctypes.c_ulong.from_address(q.pPrivateDriverData + 52)
        temp.value, power.value = 500, 50
        return 0

    def D3DKMTCloseAdapter(self, ref):
        return 0


def test_temperature_et_puissance_rendues(monkeypatch):
    m = _module()
    monkeypatch.setattr(ctypes, "WinDLL", lambda nom: _FauxGdi32())
    out = m._d3dkmt_perf_igpu()
    assert out.get("gtmp") == 50.0
    assert out.get("gpwr") == 5.0

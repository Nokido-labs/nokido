# -*- coding: utf-8 -*-
"""NR -- 24/11 windows.vm_memoire_mo compte TOUTES les VM legeres (vmmem*), pas trois noms figes.

Mesure du 24/11 (job_f2de6a677c5b) : canal a 0 alors que le garde RAM voyait `vmmemCmZygote` a 0,8 Go -- le lot D
(50e4f2e9a) ne cherchait que vmmem / vmmemwsl / vmwp. Contrat : tout process dont le nom commence par `vmmem`, plus
`vmwp`, est somme ; un process sans rapport ne l'est pas.
"""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("vitals_vm_nr", ROOT / "app" / "forge_vitals_channels.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _proc(nom, mo):
    return SimpleNamespace(info={"name": nom, "memory_info": SimpleNamespace(private=mo * 2 ** 20, rss=mo * 2 ** 20)})


def test_vmmem_cmzygote_et_wsl_comptes(monkeypatch):
    import sys

    import psutil
    for mod in ("pythoncom", "win32com", "win32com.client"):  # COM hors sujet : seule la somme psutil est testee
        monkeypatch.setitem(sys.modules, mod, None)
    m = _module()
    procs = [_proc("vmmemCmZygote", 800), _proc("vmmemWSL", 100), _proc("vmwp.exe", 10), _proc("firefox.exe", 900)]
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: iter(procs))
    vals, _note = m.grp_windows_lot_d({})
    assert vals.get("wvmm") == 910.0

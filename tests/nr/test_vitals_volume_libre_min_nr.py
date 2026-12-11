# -*- coding: utf-8 -*-
"""NR -- 24/11 disque.volume_libre_min_go ignore les PETITS volumes (< 16 Go au total).

Mesure du 24/11 (job_3d0a24495f8b) : le canal valait 2,38 Go et a fait croire a un disque presque plein ; c'etait G:,
un volume de 2,4 Go presque VIDE. Un minimum en Go absolus est domine par la taille du plus petit volume, pas par son
remplissage. Contrat : les volumes de moins de 16 Go au total ne comptent pas ; s'il n'en reste aucun, canal absent.
"""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
GO = 2 ** 30


def _module(monkeypatch):
    spec = importlib.util.spec_from_file_location("vitals_volume_nr", ROOT / "app" / "forge_vitals_channels.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "_pdh_collecter", lambda: "pdh coupe pour le test")
    return m


def _volumes(monkeypatch, tailles):
    import psutil
    parts = [SimpleNamespace(mountpoint=mp, opts="rw,fixed", fstype="NTFS") for mp in tailles]
    monkeypatch.setattr(psutil, "disk_partitions", lambda all=False: parts)
    monkeypatch.setattr(psutil, "disk_usage",
                        lambda mp: SimpleNamespace(total=tailles[mp][0] * GO, free=tailles[mp][1] * GO))


def test_petit_volume_ignore(monkeypatch):
    m = _module(monkeypatch)
    _volumes(monkeypatch, {"C:\\": (930.0, 109.7), "G:\\": (2.4, 2.38), "D:\\": (283.7, 52.45)})
    vals, _note = m.grp_disque({})
    assert vals.get("dvlm") == 52.45


def test_que_des_petits_volumes_canal_absent(monkeypatch):
    m = _module(monkeypatch)
    _volumes(monkeypatch, {"G:\\": (2.4, 2.38)})
    vals, _note = m.grp_disque({})
    assert "dvlm" not in vals

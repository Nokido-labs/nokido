# -*- coding: utf-8 -*-
"""NR -- 24/11 le bac `sandbox="windows"` ne laisse plus son dossier lf_wsb_* dans le Temp.

Mesure du 24/11 (robocopy owner) : ~50 dossiers lf_wsb_* restaient dans %LOCALAPPDATA%\\Temp :
ToolRegistry._exec_windows_sandbox faisait mkdtemp(prefix="lf_wsb_") sans jamais le retirer. Contrat : le dossier
est retire en sortie, succes, delai depasse ou WindowsSandbox.exe absent ; elapsed_ms est une DUREE (< 60 s ici).
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def registre(monkeypatch, tmp_path):
    for p in (str(ROOT), str(ROOT / "app")):
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location("registre_wsb_nr", ROOT / "app" / "forge_mcp_registry.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    crees = []
    vrai_mkdtemp = tempfile.mkdtemp

    def _mkdtemp(*a, **k):
        k["dir"] = str(tmp_path)
        p = vrai_mkdtemp(*a, **k)
        crees.append(Path(p))
        return p

    monkeypatch.setattr(tempfile, "mkdtemp", _mkdtemp)
    m._CREES = crees
    return m


def _restants(registre):
    assert registre._CREES, "le bac n'a cree aucun dossier : le test ne prouverait rien"
    return [p for p in registre._CREES if p.exists()]


def test_succes_retire_le_dossier(registre, monkeypatch, tmp_path):
    import subprocess

    class _Proc:
        def __init__(self, args, **kw):
            Path(args[1]).with_name("output.txt").write_text("ok", encoding="utf-8")

        def terminate(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", _Proc)
    r = registre.ToolRegistry._exec_windows_sandbox(None, "echo ok", timeout=5)
    assert r["ok"] is True and r["stdout"] == "ok"
    assert r["elapsed_ms"] < 60000
    assert _restants(registre) == []


def test_executable_absent_retire_le_dossier(registre, monkeypatch, tmp_path):
    import subprocess

    def _absent(*a, **k):
        raise FileNotFoundError("WindowsSandbox.exe")

    monkeypatch.setattr(subprocess, "Popen", _absent)
    r = registre.ToolRegistry._exec_windows_sandbox(None, "echo ok", timeout=5)
    assert r["ok"] is False
    assert _restants(registre) == []

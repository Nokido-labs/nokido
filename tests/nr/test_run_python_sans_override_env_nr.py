"""NR — `FORGE_DEV_MODE` (variable d'environnement) n'allege plus les controles de `run python` (owner 12/12, EXG-C11 :
le mode dev ATTESTE est le seul override). Avant : poser la variable reduisait la liste des motifs dangereux a trois."""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))
sec = pytest.importorskip("forge_mcp_security")

ECHANTILLONS = ["import os\nos.system('dir')", "import subprocess\nsubprocess.run(['x'])", "open('a').read()",
                "import shutil\nshutil.rmtree('x')", "print(1)", "eval('1')", "__import__('os')",
                "import ctypes", "import socket"]


def _verdict(code):
    try:
        sec.validate_run_action("python", code)
        return "admis"
    except ValueError as e:
        return "refus:" + str(e)[:60]


def test_variable_env_ne_change_aucun_verdict(monkeypatch):
    monkeypatch.setattr(sec, "_mode_dev_atteste", lambda: False)
    monkeypatch.delenv("FORGE_DEV_MODE", raising=False)
    sans = [_verdict(c) for c in ECHANTILLONS]
    monkeypatch.setenv("FORGE_DEV_MODE", "1")
    avec = [_verdict(c) for c in ECHANTILLONS]
    assert sans == avec, "FORGE_DEV_MODE modifie encore un verdict"
    assert any(v.startswith("refus") for v in sans), "aucun motif dangereux refuse : echantillon inoperant"


def test_attestation_allege_mais_garde_le_noyau(monkeypatch):
    monkeypatch.setattr(sec, "_mode_dev_atteste", lambda: True)
    for c in ("eval('1')", "exec('x=1')", "__import__('os')"):
        assert _verdict(c).startswith("refus"), c


def test_verificateur_en_panne_vaut_non_arme(monkeypatch):
    def _boom():
        raise RuntimeError("panne")
    monkeypatch.setitem(sys.modules, "forge_dev_mode", type(sys)("forge_dev_mode"))
    sys.modules["forge_dev_mode"].verifier_attestation = _boom
    assert sec._mode_dev_atteste() is False

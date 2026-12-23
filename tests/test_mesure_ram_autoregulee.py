from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

BENCH_DIR = Path(__file__).resolve().parent.parent / "tools" / "bench"
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import mesure_ram_autoregulee as mra


def test_dry_run_n_endort_rien(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["mesure_ram_autoregulee.py", "--dry-run"])
    with patch.object(mra, "mesurer_ram_organisme_mo", return_value=512.0):
        with patch.object(mra, "appeler_liberer_ram") as mock_lib:
            rc = mra.main()
    assert rc == 0
    mock_lib.assert_not_called()
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    assert out["plancher_atteint_mo"] == 512.0
    assert out["organes_endormis"] == []


def test_liberer_ram_et_stabilite_post_mesure(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["mesure_ram_autoregulee.py", "--stabilisation", "0"])
    with patch.object(mra, "mesurer_ram_organisme_mo", side_effect=[1024.0, 420.5]):
        with patch.object(mra, "appeler_liberer_ram", return_value={"action": ["rag_worker", "tts"]}):
            rc = mra.main()
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is False
    assert out["ram_avant_mo"] == 1024.0
    assert out["ram_apres_mo"] == 420.5
    assert out["plancher_atteint_mo"] == 420.5
    assert out["organes_endormis"] == ["rag_worker", "tts"]


def test_erreur_liberer_ram_retourne_json_erreur(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["mesure_ram_autoregulee.py", "--stabilisation", "0"])
    with patch.object(mra, "mesurer_ram_organisme_mo", return_value=800.0):
        with patch.object(mra, "appeler_liberer_ram", side_effect=RuntimeError("hub hors ligne")):
            rc = mra.main()
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["code"] == "ERR_LIBERER_RAM"
    assert "hub hors ligne" in out["error"]

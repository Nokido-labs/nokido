from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

BENCH_DIR = Path(__file__).resolve().parent.parent / "tools" / "bench"
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import mesure_profil_noeud as mpn


def test_dry_run_retourne_json_valide(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["mesure_profil_noeud.py", "--packs", "packA,packB", "--dry-run"])
    rc = mpn.main()
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    assert out["packs_installes"] == ["general", "packA", "packB"]
    assert out["iterations"] == []


def test_erreur_disque_retourne_json_erreur(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        ["mesure_profil_noeud.py", "--packs", "packA", "--repetitions", "1", "--repos", "0"],
    )
    with patch.object(mpn, "trouver_port_libre", return_value=19999):
        with patch.object(mpn.shutil, "disk_usage", side_effect=OSError("disque inaccessible")):
            rc = mpn.main()
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["code"] == "ERR_MESURE_NOEUD"
    assert "disque inaccessible" in out["error"]

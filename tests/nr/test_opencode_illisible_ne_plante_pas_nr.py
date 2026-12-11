"""NR -- opencode.db illisible (PermissionError, compte bac) : l'indexeur rend ILLISIBLE, il ne plante pas la passe.

Mesure 28/11 : sous LaForgeSbxOffline, Path.exists() sur ~/.local/share/opencode/opencode.db leve WinError 5 ;
index_opencode_sessions n'attrapait que FileNotFoundError -> index_incremental entier tombait. UNKNOWN != NO :
un refus d'acces n'est ni « absent » ni « vide ».
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
import forge_conv_indexer as ci  # noqa: E402


def test_permission_refusee_rend_illisible_sans_lever(monkeypatch, tmp_path):
    def _refus(_p):
        raise PermissionError(5, "Accès refusé", str(tmp_path / "opencode.db"))
        yield  # pragma: no cover

    monkeypatch.setattr(ci, "iter_opencode_chunks", _refus)
    r = ci.index_opencode_sessions(db_path=tmp_path / "opencode.db")
    assert r["ok"] is False, r
    assert r.get("etat") == "ILLISIBLE", r


def test_absente_reste_distincte_de_illisible(monkeypatch, tmp_path):
    def _absente(_p):
        raise FileNotFoundError(str(tmp_path / "opencode.db"))
        yield  # pragma: no cover

    monkeypatch.setattr(ci, "iter_opencode_chunks", _absente)
    r = ci.index_opencode_sessions(db_path=tmp_path / "opencode.db")
    assert r["ok"] is False and r.get("etat") != "ILLISIBLE", r

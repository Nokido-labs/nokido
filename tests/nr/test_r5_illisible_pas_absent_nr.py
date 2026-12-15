"""NR : des identifiants du bac ILLISIBLES ne se disent pas « compte non provisionne » (UNKNOWN != NO).

12/12 : console owner non elevee, .sandbox_creds (SYSTEM+Admins) illisible -> R5_COMPTE_EXEC_ABSENT affirme pour un
compte que le hub utilisait (preuve oracle sous LaForgeSbxExec)."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_sandbox_exec as sx  # noqa: E402


def _reset(monkeypatch):
    monkeypatch.setattr(sx, "_R5_SIGNALE", False)


def test_creds_illisibles_disent_illisible(monkeypatch, caplog):
    _reset(monkeypatch)

    def refus():
        raise PermissionError("acces refuse")

    monkeypatch.setattr(sx, "_load_creds", refus)
    with caplog.at_level(logging.WARNING):
        assert sx.compte_code_non_fiable(False) == sx.USER_OFFLINE
    assert "R5_COMPTE_EXEC_ILLISIBLE" in caplog.text and "PermissionError" in caplog.text
    assert "R5_COMPTE_EXEC_ABSENT" not in caplog.text


def test_compte_vraiment_absent_dit_absent(monkeypatch, caplog):
    _reset(monkeypatch)
    with caplog.at_level(logging.WARNING):
        assert sx.compte_code_non_fiable(False, creds={sx.USER_OFFLINE: "x"}) == sx.USER_OFFLINE
    assert "R5_COMPTE_EXEC_ABSENT" in caplog.text and "ILLISIBLE" not in caplog.text


def test_compte_present(monkeypatch):
    _reset(monkeypatch)
    assert sx.compte_code_non_fiable(False, creds={sx.USER_EXEC: "x"}) == sx.USER_EXEC

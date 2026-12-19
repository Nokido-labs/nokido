"""NR : des identifiants du bac ILLISIBLES ne se disent pas « compte non provisionne » (UNKNOWN != NO).

12/12 : console owner non elevee, .sandbox_creds (SYSTEM+Admins) illisible -> R5_COMPTE_EXEC_ABSENT affirme pour un
compte que le hub utilisait (preuve oracle sous LaForgeSbxExec).

SEC-COF-017 (17/12) : plus de REPLI vers LaForgeSbxOffline (compte qui LIT le coffre) : absent ou illisible, le code
non fiable est REFUSE (CompteExecIndisponible), et le motif reste exact (illisible != absent)."""
import logging
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_sandbox_exec as sx  # noqa: E402


def _reset(monkeypatch):
    monkeypatch.setattr(sx, "_R5_SIGNALE", False)


def test_creds_illisibles_disent_illisible(monkeypatch, caplog):
    _reset(monkeypatch)

    def refus():
        raise PermissionError("acces refuse")

    monkeypatch.setattr(sx, "_load_creds", refus)
    with caplog.at_level(logging.WARNING), pytest.raises(sx.CompteExecIndisponible) as e:
        sx.compte_code_non_fiable(False)
    assert "R5_COMPTE_EXEC_ILLISIBLE" in str(e.value) and "PermissionError" in str(e.value)
    assert "R5_COMPTE_EXEC_ABSENT" not in str(e.value)
    assert "R5_COMPTE_EXEC_ILLISIBLE" in caplog.text


def test_compte_vraiment_absent_dit_absent(monkeypatch, caplog):
    _reset(monkeypatch)
    with caplog.at_level(logging.WARNING), pytest.raises(sx.CompteExecIndisponible) as e:
        sx.compte_code_non_fiable(False, creds={sx.USER_OFFLINE: "x"})
    assert "R5_COMPTE_EXEC_ABSENT" in str(e.value) and "ILLISIBLE" not in str(e.value)


def test_jamais_de_repli_vers_le_compte_qui_lit_le_coffre(monkeypatch):
    """SEC-COF-017 : quelle que soit la cause, le compte rendu n'est JAMAIS USER_OFFLINE."""
    _reset(monkeypatch)
    for creds in ({}, {sx.USER_OFFLINE: "x"}, {sx.USER_ONLINE: "y"}):
        with pytest.raises(sx.CompteExecIndisponible):
            sx.compte_code_non_fiable(False, creds=creds)
    assert sx.compte_code_non_fiable(True, creds={}) == sx.USER_ONLINE   # en ligne : inchange


def test_compte_present(monkeypatch):
    _reset(monkeypatch)
    assert sx.compte_code_non_fiable(False, creds={sx.USER_EXEC: "x"}) == sx.USER_EXEC

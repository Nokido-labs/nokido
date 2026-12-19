# -*- coding: utf-8 -*-
"""NR SEC-COF-010 / SEC-ENV-001 : aucun enfant n'herite des secrets de son parent."""
from __future__ import annotations

from app.forge_secrets import est_un_secret
from tools.forge_bridge_launch import environnement_mediee


def test_sec_env_001_canaris_secrets_et_jetons_exclus_de_l_enfant():
    """Un secret reconnu par est_un_secret et FORGE_TOKEN_* sont absents de l'env enfant."""
    secret_canari = "OPENAI_API_KEY"
    assert est_un_secret(secret_canari)

    parent_env = {
        "PATH": r"C:\Windows\System32",
        "SYSTEMROOT": r"C:\Windows",
        secret_canari: "sk-canari-factice-0000",
        "FORGE_TOKEN_X": "jeton-appelant-factice-0000",
        "NOKIDO_JOB_SUBJECT_TOKEN": "jeton-sujet-factice-0000",
    }

    enfant_env = environnement_mediee({}, base=parent_env)

    assert secret_canari not in enfant_env
    assert "FORGE_TOKEN_X" not in enfant_env
    assert "NOKIDO_JOB_SUBJECT_TOKEN" not in enfant_env
    assert enfant_env["PATH"] == parent_env["PATH"]
    assert enfant_env["SYSTEMROOT"] == parent_env["SYSTEMROOT"]


# SEC-COF-010 cliquet (17/12) : `spawn_as_sandbox_jobbed` replie os.environ dans l'enfant. Les appelants recenses
# filtrent AVANT l'appel (runas : _preparer_environnement ; mediation : environnement_mediee). Tout nouvel appelant
# doit filtrer lui aussi, puis etre ajoute ici apres revue -- sinon il transmettrait les secrets du parent au bac.
_APPELANTS_FILTRANTS = {"app/forge_sandbox_exec.py", "tools/forge_bridge_launch.py", "tools/forge_runas_launcher.py"}


def test_sec_env_001_cliquet_appelants_de_la_primitive():
    import re
    import subprocess
    from pathlib import Path

    racine = Path(__file__).resolve().parents[2]
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(racine), "grep", "-l", "spawn_as_sandbox_jobbed(",
                        "--", "*.py"], capture_output=True, text=True, errors="replace")
    assert r.returncode in (0, 1), "git grep illisible : %s" % r.stderr[:200]
    appelants = {l.strip() for l in r.stdout.splitlines() if l.strip() and not re.match(r"tests/", l.strip())}
    assert appelants, "aucun appelant trouve : recensement ILLISIBLE, pas vide"
    inconnus = appelants - _APPELANTS_FILTRANTS
    assert not inconnus, "nouvel appelant de spawn_as_sandbox_jobbed sans revue d'environnement : %s" % sorted(inconnus)


def test_sec_env_001_variables_non_secretes_utiles_conservees():
    """Les variables non secretes utiles (PATH, SYSTEMROOT) sont conservees."""
    parent_env = {
        "PATH": r"C:\Windows\System32;C:\Python311",
        "SYSTEMROOT": r"C:\Windows",
        "MISTRAL_API_KEY": "mistral-canari-factice",
    }

    enfant_env = environnement_mediee({}, base=parent_env)

    assert enfant_env["PATH"] == parent_env["PATH"]
    assert enfant_env["SYSTEMROOT"] == parent_env["SYSTEMROOT"]
    assert "MISTRAL_API_KEY" not in enfant_env


def test_sec_env_002_spawn_sans_environ_refuse():
    """spawn_as_sandbox_jobbed sans environ explicite leve EnvironManquantError."""
    import pytest
    from app.forge_sandbox_exec import EnvironManquantError, spawn_as_sandbox_jobbed

    with pytest.raises(EnvironManquantError):
        spawn_as_sandbox_jobbed("cmd.exe")


def test_sec_env_002_spawn_environ_explicite_sans_heritage_os_environ(monkeypatch):
    """spawn_as_sandbox_jobbed transmet environ explicite sans copier os.environ."""
    import sys
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app import forge_sandbox_exec as mod

    monkeypatch.setenv("CANARI_PARENT_SECRET", "ne-pas-heriter")
    monkeypatch.setattr(mod, "_refus_hors_windows", lambda _l: None)
    monkeypatch.setattr(mod, "_load_creds", lambda: {mod.USER_OFFLINE: "pwd"})

    captured_env = {}

    def fake_creer(_token, _app, _cmd, _pa, _ta, _heriter, _flags, env, _cwd, _si):
        captured_env.update(env)
        return (MagicMock(), MagicMock(), 1234, 5678)

    monkeypatch.setattr(mod, "_creer_processus_as_user", fake_creer)

    fake_win32con = SimpleNamespace(
        LOGON32_LOGON_BATCH=4,
        LOGON32_PROVIDER_DEFAULT=0,
        HANDLE_FLAG_INHERIT=1,
        CREATE_SUSPENDED=4,
    )
    fake_win32api = MagicMock()
    fake_win32api.STD_OUTPUT_HANDLE = -11
    fake_win32api.STD_ERROR_HANDLE = -12
    fake_win32file = MagicMock()
    fake_win32job = MagicMock()
    fake_win32job.QueryInformationJobObject.return_value = {"BasicLimitInformation": {"LimitFlags": 0}}
    fake_win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    fake_win32process = MagicMock()
    fake_win32profile = MagicMock()
    fake_win32profile.CreateEnvironmentBlock.return_value = {}
    fake_win32security = MagicMock()
    fake_win32security.LogonUser.return_value = MagicMock()

    for name, fake in (
        ("win32api", fake_win32api),
        ("win32con", fake_win32con),
        ("win32file", fake_win32file),
        ("win32job", fake_win32job),
        ("win32process", fake_win32process),
        ("win32profile", fake_win32profile),
        ("win32security", fake_win32security),
    ):
        monkeypatch.setitem(sys.modules, name, fake)

    res = mod.spawn_as_sandbox_jobbed("cmd.exe", environ={"FOO": "bar"})
    assert res["ok"] is True
    assert captured_env["FOO"] == "bar"
    assert "CANARI_PARENT_SECRET" not in captured_env


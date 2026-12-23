"""Cause racine mesuree 15/12 (6 livraisons de deleges = NR sans code, dont AGY 7eb85657e) : le rejeu de la preuve RED
lancait pytest SANS --basetemp ; les fixtures tmp_path allaient sous %TEMP%/pytest-of-<owner>, refuse au compte du bac
a sable (PermissionError WinError 5 sur pytest-current). Preuve RED INDETERMINEE -> A_REVOIR, jamais la tache de suite
qui ecrit le code. Le rejeu porte un basetemp PROPRE, sous son dossier temporaire."""
import re
from pathlib import Path

_SRC = (Path(__file__).resolve().parents[2] / "tools" / "forge_task_executor.py").read_text(encoding="utf-8")


def _appel_rejeu_red() -> str:
    i = _SRC.index("pytest_rejeu_red.ini")
    j = _SRC.index("timeout=timeout, env=env)", i)
    return _SRC[i:j]


def test_le_rejeu_du_contrat_tests_verts_porte_un_basetemp_propre():
    """Mesure 15/12 (tache de suite job_9882003e) : tests VERTS au JUnit mais pytest rc=1 sur le PermissionError de
    pytest-of-<owner> -> contrat tests_verts ILLISIBLE -> PARTIEL alors que le code etait livre."""
    i = _SRC.index('tempfile.mkdtemp(prefix="rejeu_contrat_")')
    j = _SRC.index("timeout=timeout or _REJEU_TIMEOUT_S", i)
    appel = _SRC[i:j]
    assert re.search(r'"--basetemp",\s*str\(Path\(tmp\)', appel), "rejeu du contrat sans basetemp propre"


def test_le_rejeu_red_porte_un_basetemp_propre(tmp_path, monkeypatch):
    import subprocess
    import sys
    import tempfile
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import forge_task_executor as fte

    rejeu_dir = tmp_path / "red_replay_x"
    rejeu_dir.mkdir()
    monkeypatch.setattr(tempfile, "mkdtemp", lambda prefix="": str(rejeu_dir))
    monkeypatch.setattr(fte, "_env_git", lambda: {})
    monkeypatch.setattr(fte, "_python_des_tests", lambda: sys.executable)

    appels = []

    def _fake_run(cmd, **_kw):
        appels.append(list(cmd))
        if "worktree" in cmd:
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=1, stdout="1 failed in 0.01s\n", stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    etat, _extrait = fte._rejouer_tests_sur_commit(str(tmp_path), "HEAD", ["tests/nr/test_x_nr.py"])
    assert etat == "ROUGE"
    pytest_cmds = [c for c in appels if "-m" in c and "pytest" in c]
    assert len(pytest_cmds) == 1
    cmd = pytest_cmds[0]
    assert "--basetemp" in cmd, "sans basetemp, tmp_path meurt en PermissionError dans le bac a sable"
    basetemp = Path(cmd[cmd.index("--basetemp") + 1])
    assert basetemp.parent == rejeu_dir, "le basetemp vit sous le dossier temporaire du rejeu"

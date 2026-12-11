"""NR : propagation de LAFORGE_AGENT et LAFORGE_AGENT_CHANNEL=EXECUTOR dans les commits de delegues."""
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from tools import forge_task_executor as fte


def _spy_commit(monkeypatch, wt: Path, agent):
    """Espionne subprocess.run pour capturer l'env passe a `git commit`."""
    captured_envs = []

    def fake_run(cmd, *args, **kwargs):
        if isinstance(cmd, list) and "commit" in cmd:
            captured_envs.append(dict(kwargs.get("env") or {}))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if isinstance(cmd, list) and "rev-parse" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="deadbeef123456\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(fte, "_intent_rendu", lambda _d: False)
    monkeypatch.setattr(fte, "_chemins_status", lambda _wt: {"app/foo.py"})
    monkeypatch.setattr(fte, "_reecritures_destructrices", lambda _out: [])
    monkeypatch.setattr(fte, "_derogation_critique", lambda _tid: False)
    monkeypatch.setattr(fte, "_suivis_non_livres", lambda _g, _ex: "")
    monkeypatch.setattr(subprocess, "run", fake_run)
    with patch.object(fte, "_db", side_effect=RuntimeError("no db")):
        fte._committer_pour_agent(str(wt), "job_test", '{"commit_message": "feat: test"}', agent)
    return captured_envs


def test_committer_pour_agent_propage_laforge_agent_nr(monkeypatch, tmp_path):
    monkeypatch.delenv("LAFORGE_AGENT", raising=False)
    monkeypatch.delenv("LAFORGE_AGENT_CHANNEL", raising=False)
    envs = _spy_commit(monkeypatch, tmp_path, "antigravity")
    assert len(envs) == 1
    assert envs[0].get("LAFORGE_AGENT") == "ANTIGRAVITY"
    assert envs[0].get("LAFORGE_AGENT_CHANNEL") == "EXECUTOR"


def test_committer_pour_codex_propage_laforge_agent_nr(monkeypatch, tmp_path):
    monkeypatch.delenv("LAFORGE_AGENT", raising=False)
    monkeypatch.delenv("LAFORGE_AGENT_CHANNEL", raising=False)
    captured = []

    def fake_run(cmd, *args, **kwargs):
        if isinstance(cmd, list) and "commit" in cmd:
            captured.append(dict(kwargs.get("env") or {}))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(fte, "_intent_rendu", lambda _d: False)
    monkeypatch.setattr(fte, "_chemins_status", lambda _wt: {"app/foo.py"})
    monkeypatch.setattr(fte, "_reecritures_destructrices", lambda _out: [])
    monkeypatch.setattr(fte, "_derogation_critique", lambda _tid: False)
    monkeypatch.setattr(fte, "_suivis_non_livres", lambda _g, _ex: "")
    monkeypatch.setattr(subprocess, "run", fake_run)
    with patch.object(fte, "_db", side_effect=RuntimeError("no db")):
        fte._committer_pour_codex(str(tmp_path), "job_codex", '{"commit_message": "feat: codex"}')
    assert len(captured) == 1
    assert captured[0].get("LAFORGE_AGENT") == "CODEX"
    assert captured[0].get("LAFORGE_AGENT_CHANNEL") == "EXECUTOR"


def test_committer_deux_temps_propage_laforge_agent_nr(monkeypatch, tmp_path):
    monkeypatch.delenv("LAFORGE_AGENT", raising=False)
    monkeypatch.delenv("LAFORGE_AGENT_CHANNEL", raising=False)
    captured = []

    def fake_run(cmd, *args, **kwargs):
        if isinstance(cmd, list) and "commit" in cmd:
            captured.append(dict(kwargs.get("env") or {}))
        if isinstance(cmd, list) and "rev-parse" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="deadbeef123456\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(fte, "_rejouer_tests_sur_commit", lambda *a, **k: ("ROUGE", "1 failed"))
    fte._committer_deux_temps(
        str(tmp_path), ["git", "-C", str(tmp_path)],
        ["tests/test_a.py"], ["app/a.py"], "feat: 2t", "corps", "ANTIGRAVITY",
    )
    assert len(captured) == 2
    for env in captured:
        assert env.get("LAFORGE_AGENT") == "ANTIGRAVITY"
        assert env.get("LAFORGE_AGENT_CHANNEL") == "EXECUTOR"


@pytest.mark.parametrize("agent_vide", ["", "   ", None])
def test_committer_pour_agent_vide_ne_pose_rien_nr(monkeypatch, tmp_path, agent_vide):
    monkeypatch.delenv("LAFORGE_AGENT", raising=False)
    monkeypatch.delenv("LAFORGE_AGENT_CHANNEL", raising=False)
    envs = _spy_commit(monkeypatch, tmp_path, agent_vide)
    assert len(envs) == 1
    assert "LAFORGE_AGENT" not in envs[0]
    assert "LAFORGE_AGENT_CHANNEL" not in envs[0]

"""NR: provenance (LAFORGE_AGENT_CHANNEL=RECONCILE, agent d'origine) dans _achever."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import forge_merge_gate as mg  # noqa: E402


def _init_repo(repo: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(repo), check=True)
    f = repo / "a.txt"
    f.write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "a.txt"], cwd=str(repo), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo), check=True)
    f.write_text("v2\n", encoding="utf-8")
    subprocess.run(["git", "add", "a.txt"], cwd=str(repo), check=True)


def test_achever_pose_canal_reconcile_conserve_agent_et_cite_origine(monkeypatch, tmp_path):
    _init_repo(tmp_path)
    monkeypatch.setenv("LAFORGE_AGENT", "INTEGRATEUR_X")

    captured = []
    real_run = subprocess.run

    def spy_run(cmd, *args, **kwargs):
        if isinstance(cmd, list) and "commit" in cmd:
            captured.append({"cmd": cmd, "env": kwargs.get("env")})
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(mg.subprocess, "run", spy_run)
    monkeypatch.setattr(mg, "_avis_arene", lambda *a, **kw: None)

    r = {"applique": False}
    plan = {"a_integrer": ["a.txt"]}
    out = mg._achever(r, plan, tmp_path, tests=None, message="integre(X): test", origine={"agent": "OPENCODE_TEST"})

    assert out["applique"] is True
    assert len(captured) == 1
    env = captured[0]["env"]
    assert env is not None
    assert env["LAFORGE_AGENT_CHANNEL"] == "RECONCILE"
    assert env["LAFORGE_AGENT"] == "INTEGRATEUR_X"

    msg_log = real_run(
        ["git", "log", "-1", "--pretty=%B"],
        cwd=str(tmp_path), capture_output=True, text=True, check=True,
    ).stdout
    assert "agent d'origine du lot : OPENCODE_TEST" in msg_log


def test_achever_origine_absente_mentionne_inconnu(monkeypatch, tmp_path):
    _init_repo(tmp_path)
    monkeypatch.delenv("LAFORGE_AGENT", raising=False)
    monkeypatch.setattr(mg, "_avis_arene", lambda *a, **kw: None)

    r = {"applique": False}
    plan = {"a_integrer": ["a.txt"]}
    out = mg._achever(r, plan, tmp_path, tests=None, message="integre(Y): sans origine", origine=None)

    assert out["applique"] is True
    msg_log = subprocess.run(
        ["git", "log", "-1", "--pretty=%B"],
        cwd=str(tmp_path), capture_output=True, text=True, check=True,
    ).stdout
    assert "agent d'origine du lot : INCONNU" in msg_log

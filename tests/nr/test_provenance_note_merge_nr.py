"""NR : hook .githooks/post-merge pose la note laforge-agent sur merge --no-ff sans ecraser l'existant."""
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _git(repo: Path, *args, env=None):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", env=env, check=True,
    )


def _init_repo_with_hooks(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "TestUser")
    _git(repo, "config", "user.email", "test@example.com")

    hooks_dir = repo / ".githooks"
    hooks_dir.mkdir()
    shutil.copy2(ROOT / ".githooks" / "post-merge", hooks_dir / "post-merge")
    tools_dir = repo / "tools"
    tools_dir.mkdir()
    shutil.copy2(ROOT / "tools" / "forge_git_gate.py", tools_dir / "forge_git_gate.py")

    _git(repo, "config", "core.hooksPath", ".githooks")

    (repo / "base.txt").write_text("base\n", encoding="utf-8")
    _git(repo, "add", "base.txt")
    _git(repo, "commit", "-m", "init")
    return repo


def test_post_merge_no_ff_pose_note_et_ne_recouvre_pas_nr(tmp_path):
    repo = _init_repo_with_hooks(tmp_path)
    _git(repo, "checkout", "-b", "feat")
    (repo / "feat.txt").write_text("feat\n", encoding="utf-8")
    _git(repo, "add", "feat.txt")
    _git(repo, "commit", "-m", "feat commit")
    sha2 = _git(repo, "rev-parse", "HEAD").stdout.strip()
    _git(repo, "notes", "--ref", "laforge-agent", "add", "-m", "ANTIGRAVITY|EXECUTOR", sha2)

    _git(repo, "checkout", "main")
    env = dict(os.environ, LAFORGE_AGENT="CLAUDE", LAFORGE_AGENT_CHANNEL="STDIO_CLAUDE")
    _git(repo, "merge", "--no-ff", "feat", "-m", "merge feat", env=env)

    note = _git(repo, "notes", "--ref", "laforge-agent", "show", "HEAD").stdout.strip()
    assert f"CLAUDE|STDIO_CLAUDE MERGE de {sha2[:12]}" in note
    assert "ANTIGRAVITY|EXECUTOR" in note

    # Une note existante ne doit jamais etre ecrasee (sans -f)
    res = subprocess.run(
        ["python", str(repo / ".githooks" / "post-merge")],
        cwd=str(repo), capture_output=True, text=True, encoding="utf-8",
        env=dict(os.environ, LAFORGE_AGENT="CODEX", LAFORGE_AGENT_CHANNEL="EXECUTOR"),
    )
    assert res.returncode == 0
    note_after = _git(repo, "notes", "--ref", "laforge-agent", "show", "HEAD").stdout.strip()
    assert note_after == note


def test_post_merge_fast_forward_aucune_note_nr(tmp_path):
    repo = _init_repo_with_hooks(tmp_path)
    _git(repo, "checkout", "-b", "ff")
    (repo / "ff.txt").write_text("ff\n", encoding="utf-8")
    _git(repo, "add", "ff.txt")
    _git(repo, "commit", "-m", "ff commit")

    _git(repo, "checkout", "main")
    _git(repo, "merge", "--ff-only", "ff")

    res = subprocess.run(
        ["git", "-C", str(repo), "notes", "--ref", "laforge-agent", "show", "HEAD"],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert res.returncode != 0

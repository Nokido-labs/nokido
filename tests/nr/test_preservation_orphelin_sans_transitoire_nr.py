"""NR -- la preservation d'un worktree orphelin ne committe JAMAIS les transitoires.

19/11 : reconcilier_worktree_orphelin committait `git add -- <tous les chemins>` et n'ecartait que le marqueur
.nokido.agent. Le commit 5c016e0b6 a ainsi emporte .claude_headless_mcp.json (config ecrite par l'executeur).
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(60)

RACINE = Path(__file__).resolve().parents[2]
SOURCE = RACINE / "tools" / "forge_worktree.py"


def _mod():
    spec = importlib.util.spec_from_file_location("forge_worktree_nr_preservation", SOURCE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("chemin", [
    ".claude_headless_mcp.json",
    "racine/.claude_headless_mcp.json",
    ".nokido.agent",
    "nokido.lock",
    "sandbox/bt_x/pytest-1/f.txt",
    "sandbox/bt_x/f.txt",
])
def test_transitoire_ecarte(chemin):
    m = _mod()
    assert m._transitoire_de_worktree(chemin) is True


@pytest.mark.parametrize("chemin", [
    "tools/a.py",
    "tests/nr/test_a.py",
    "docs/x.json",
    "sandbox/tasks.db",
    "tools/mcp_json.py",
])
def test_livrable_garde(chemin):
    m = _mod()
    assert m._transitoire_de_worktree(chemin) is False


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, errors="replace", check=False)


def test_preservation_committe_le_code_sans_la_config_mcp(tmp_path, monkeypatch):
    if shutil.which("git") is None:
        pytest.skip("git absent")
    m = _mod()
    # Tache libre (le sujet est la preservation, pas la lecture de tasks.db).
    monkeypatch.setattr(m, "_tache_est_en_vol", lambda *a, **k: (False, None))
    wt = tmp_path / "wt_agent"
    wt.mkdir()
    _git(wt, "init", "-q")
    _git(wt, "config", "user.email", "nr@example.invalid")
    _git(wt, "config", "user.name", "nr")
    (wt / "base.txt").write_text("base\n", encoding="utf-8")
    _git(wt, "add", "base.txt")
    _git(wt, "commit", "-q", "-m", "base")
    (wt / "tools").mkdir()
    (wt / "tools" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (wt / ".claude_headless_mcp.json").write_text("{}\n", encoding="utf-8")

    # 19/11 : la racine doit EXISTER (git lance dans un dossier absent leve WinError 267) ; elle reste sans alpha.
    racine = tmp_path / "racine_sans_alpha"
    racine.mkdir()
    res = m.reconcilier_worktree_orphelin(
        wt, root=racine, tasks_db=tmp_path / "absent.db",
        registre=set(), notifier=lambda *a, **k: None, vivacite=None, emettre=None,
    )
    fichiers_commits = _git(wt, "show", "--name-only", "--format=", "HEAD").stdout.split()
    assert "tools/a.py" in fichiers_commits
    assert ".claude_headless_mcp.json" not in fichiers_commits
    assert ".claude_headless_mcp.json" in res.get("transitoires_ecartes", [])

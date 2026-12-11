"""NR : lire_journal_commits sur les commits de MERGE (--no-ff)."""

import subprocess
from pathlib import Path

from tools import forge_pair_mcp


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )


def test_lire_journal_commits_merge_no_ff_et_filtre_prive(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "alpha")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")

    (repo / "init.txt").write_text("init\n", encoding="utf-8")
    _git(repo, "add", "init.txt")
    _git(repo, "commit", "-m", "feat: init")
    _git(repo, "update-ref", "refs/remotes/origin/alpha", "HEAD")

    _git(repo, "checkout", "-b", "branche_feat")
    (repo / "public_feat.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "secret_prive_doc.txt").write_text("confidentiel\n", encoding="utf-8")
    _git(repo, "add", "public_feat.py", "secret_prive_doc.txt")
    _git(repo, "commit", "-m", "feat: ajout branche")
    sha_parent2 = _git(repo, "rev-parse", "HEAD").stdout.strip()
    _git(repo, "notes", "--ref=laforge-agent", "add", "-m", "GIT:user|AGENT_X", sha_parent2)

    _git(repo, "checkout", "alpha")
    _git(repo, "merge", "--no-ff", "branche_feat", "-m", "Merge branche_feat")

    monkeypatch.setattr(
        forge_pair_mcp,
        "_git_pair",
        lambda args: subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        ),
    )
    monkeypatch.setattr(forge_pair_mcp, "_sujets_ou_refus", lambda: ({"mots": ["secret_prive"]}, ""))

    res = forge_pair_mcp.lire_journal_commits(n=5, branche="alpha")
    assert res["ok"] is True
    assert res["fichiers_retires"] >= 1

    merge_entry = res["commits"][0]
    assert "public_feat.py" in merge_entry["fichiers"]
    assert "secret_prive_doc.txt" not in merge_entry["fichiers"]
    assert merge_entry["provenance"] == f"MERGE de {sha_parent2[:7]} : GIT:user|AGENT_X"

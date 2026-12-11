from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tools import forge_merge_gate as MG


def _git(args, cwd):
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, errors="replace")
    assert r.returncode == 0, f"git {args} failed: {r.stderr or r.stdout}"
    return r.stdout.strip()


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(["init", "-b", "alpha"], repo)
    _git(["config", "user.name", "Test"], repo)
    _git(["config", "user.email", "test@example.com"], repo)
    (repo / ".gitignore").write_text("*_secrets*\n", encoding="utf-8")
    (repo / "README.md").write_text("init\n", encoding="utf-8")
    _git(["add", ".gitignore", "README.md"], repo)
    _git(["commit", "-m", "init"], repo)
    return repo


def test_reconcilier_sauvegarde_fichier_ignore_abandonne_avec_regle(tmp_path):
    repo = _init_repo(tmp_path)
    cible = "docs/AUDIT_P0_COURTAGE_SECRETS_20261202.md"
    sauv = tmp_path / "sauvegarde"
    (sauv / "docs").mkdir(parents=True)
    (sauv / cible).write_text("# audit\n", encoding="utf-8")
    (sauv / "manifeste.json").write_text(json.dumps({"tache": "t1", "fichiers": [cible]}), encoding="utf-8")

    res = MG.reconcilier_sauvegarde(
        str(sauv),
        [cible],
        apply=True,
        agent="agy",
        sujet="test ignore",
        root=repo,
    )
    assert res["applique"] is False
    assert res["decision"].startswith("ABANDON")
    assert "DEJA DANS ALPHA" not in res["decision"]
    assert "*_secrets*" in res["decision"]


def test_reconcilier_commit_fichier_ignore_abandonne_avec_regle(tmp_path):
    repo = _init_repo(tmp_path)
    cible = "docs/AUDIT_P0_COURTAGE_SECRETS_20261202.md"
    _git(["checkout", "-b", "wip/test"], repo)
    (repo / "docs").mkdir(parents=True)
    (repo / cible).write_text("# audit\n", encoding="utf-8")
    _git(["add", "-f", cible], repo)
    _git(["commit", "-m", "force ignored"], repo)
    sha = _git(["rev-parse", "HEAD"], repo)
    _git(["checkout", "alpha"], repo)

    res = MG.reconcilier(
        sha,
        [cible],
        apply=True,
        agent="agy",
        sujet="test ignore",
        root=repo,
    )
    assert res["applique"] is False
    assert res["decision"].startswith("ABANDON")
    assert "DEJA DANS ALPHA" not in res["decision"]
    assert "*_secrets*" in res["decision"]

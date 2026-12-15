"""NR repro CI 13/12 (job_fc32200be006, bloc 8) : `git show <sha>:<chemin>` faisait d'abord un stat() de l'argument
comme nom de fichier du worktree ; au-dela de 260 caracteres (pytest_basetemp profond du worktree de preuve),
git meurt « failed to stat ... Filename too long » (rc 128) et la promotion echoue. Le `--` final dit a git
que l'argument est une revision : aucun stat, chemin long ou court."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


def _fdp():
    spec = importlib.util.spec_from_file_location("fdp_chemin_long", RACINE / "tools" / "forge_dist_publish.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _git(cwd, *args):
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", str(cwd), *args], capture_output=True, text=True,
                          errors="replace", check=True).stdout.strip()


def _depot_au_workflow_long(tmp_path):
    """Depot dont le chemin `<sha>:<workflow>` vu depuis sa racine depasse 260 caracteres, alors que chaque fichier
    reel reste sous 255 (creable sans prise en charge des chemins longs)."""
    src = tmp_path / "src"
    src.mkdir()
    base = len(str(src))
    longueur = max(23, 272 - base - 42)          # 1 (sep) + 40 (sha) + 1 (:) + workflow
    rel = ".github/workflows/" + "w" * (longueur - 22) + ".yml"
    if base + 1 + len(rel) > 255:
        pytest.skip("basetemp trop profond pour creer le fichier lui-meme (%d car.)" % base)
    (src / rel).parent.mkdir(parents=True)
    (src / rel).write_text("name: publication\n", encoding="utf-8")
    _git(src, "init", "-q")
    _git(src, "add", "-A")
    _git(src, "-c", "user.name=nr", "-c", "user.email=nr@example.invalid", "commit", "-q", "-m", "init")
    return src, rel, _git(src, "rev-parse", "HEAD")


def test_workflow_embarque_meme_si_le_chemin_de_l_argument_depasse_260(tmp_path, monkeypatch):
    fdp = _fdp()
    src, rel, sha = _depot_au_workflow_long(tmp_path)
    assert len(str(src)) + 1 + len(sha) + 1 + len(rel) > 260
    monkeypatch.setattr(fdp, "ROOT", src)
    monkeypatch.setattr(fdp, "WORKFLOWS_DIST", (rel,))
    dist = tmp_path / "d"
    fdp._embarquer_workflows_dist(sha, dist)
    assert (dist / rel).read_text(encoding="utf-8") == "name: publication\n"


def test_un_workflow_absent_fait_toujours_echouer_la_promotion(tmp_path, monkeypatch):
    fdp = _fdp()
    src, _rel, sha = _depot_au_workflow_long(tmp_path)
    monkeypatch.setattr(fdp, "ROOT", src)
    monkeypatch.setattr(fdp, "WORKFLOWS_DIST", (".github/workflows/absent.yml",))
    with pytest.raises(SystemExit):
        fdp._embarquer_workflows_dist(sha, tmp_path / "d")

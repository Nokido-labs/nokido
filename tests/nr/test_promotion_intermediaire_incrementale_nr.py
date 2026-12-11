"""NR — voie `--interim` : commits incrementaux sur `next`, sans tag, `main` intact.

Depots git temporaires, aucun reseau, jamais le vrai depot dist.
"""
import importlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
fdp = importlib.import_module("forge_dist_publish")

_ENV = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "safe.directory=*",
        "-c", "commit.gpgsign=false"]


def _git(cwd, *a):
    return subprocess.run(["git", *_ENV, *a], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()


def _commit_source(src: Path, fichiers: dict, msg: str) -> str:
    for rel, txt in fichiers.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8")
    _git(src, "add", "-A")
    _git(src, "commit", "-m", msg)
    return _git(src, "rev-parse", "HEAD")


@pytest.fixture
def monde(tmp_path, monkeypatch):
    src, dist = tmp_path / "src", tmp_path / "dist"
    src.mkdir()
    dist.mkdir()
    _git(src, "init", "-b", "main")
    _git(dist, "init", "-b", "main")
    (dist / "RELEASE.txt").write_text("release", encoding="utf-8")
    _git(dist, "add", "-A")
    _git(dist, "commit", "-m", "release")
    base = {rel: "name: x\n" for rel in fdp.WORKFLOWS_DIST}
    base["a.txt"] = "alpha\n"
    base["b.txt"] = "bravo\n"
    sha1 = _commit_source(src, base, "s1")
    monkeypatch.setattr(fdp, "ROOT", src)
    monkeypatch.setattr(fdp, "TMP", tmp_path)
    monkeypatch.setattr(fdp, "ensure_dist_repo", lambda d, r: None)
    return SimpleNamespace(src=src, dist=dist, sha1=sha1)


def _main(monkeypatch, dist, *extra):
    monkeypatch.setattr(sys, "argv", ["x", "--source", "HEAD", "--dist-path", str(dist), *extra])
    return fdp.main()


def test_deux_promotions_interim_deux_commits_sur_next(monde, monkeypatch):
    dist = monde.dist
    main_avant = _git(dist, "rev-parse", "main")
    assert _main(monkeypatch, dist, "--interim") == 0
    sha2 = _commit_source(monde.src, {"a.txt": "alpha modifie\n"}, "s2")
    assert _main(monkeypatch, dist, "--interim") == 0

    log = _git(dist, "log", "--format=%H %s", "next", f"^{main_avant}").splitlines()
    assert len(log) == 2
    assert "interim" in log[0] and sha2 in log[0]
    assert "interim" in log[1] and monde.sha1 in log[1]
    # le second commit ne contient que le fichier modifie
    fichiers = _git(dist, "diff", "--name-only", "next~1", "next").splitlines()
    assert fichiers == ["a.txt"]
    # aucun tag, main inchange
    assert _git(dist, "tag", "-l") == ""
    assert _git(dist, "rev-parse", "main") == main_avant


def test_next_locale_existante_n_est_pas_reinitialisee(monde, monkeypatch):
    _main(monkeypatch, monde.dist, "--interim")
    pointe = _git(monde.dist, "rev-parse", "next")
    _git(monde.dist, "checkout", "main")
    assert fdp._preparer_branche_next(monde.dist, {}).startswith("next")
    assert _git(monde.dist, "rev-parse", "next") == pointe


def test_sans_interim_et_sans_version_refuse(monde, monkeypatch):
    with pytest.raises(SystemExit):
        _main(monkeypatch, monde.dist)
    assert _git(monde.dist, "branch", "--list", "next") == ""


def test_interim_avec_version_refuse(monde, monkeypatch):
    with pytest.raises(SystemExit):
        _main(monkeypatch, monde.dist, "--interim", "--version", "1.2.3")


def test_release_apres_interim_repart_de_main_et_laisse_next(monde, monkeypatch):
    dist = monde.dist
    main_avant = _git(dist, "rev-parse", "main")
    _main(monkeypatch, dist, "--interim")
    next_avant = _git(dist, "rev-parse", "next")
    assert _git(dist, "branch", "--show-current") == "next"
    fdp._placer_sur_main(dist)
    assert _git(dist, "branch", "--show-current") == "main"
    fdp.sync_snapshot(monde.sha1, dist)
    assert fdp.commit_version(dist, "1.0.0", monde.sha1) is True
    assert _git(dist, "rev-parse", "HEAD^") == main_avant
    assert _git(dist, "rev-parse", "next") == next_avant


def test_placer_sur_main_refuse_sans_main_avec_historique(monde):
    _git(monde.dist, "checkout", "-b", "autre")
    _git(monde.dist, "branch", "-D", "main")
    with pytest.raises(SystemExit):
        fdp._placer_sur_main(monde.dist)


def test_placer_sur_main_premier_init_ne_fait_rien(tmp_path):
    vide = tmp_path / "vide"
    vide.mkdir()
    _git(vide, "init", "-b", "main")
    fdp._placer_sur_main(vide)

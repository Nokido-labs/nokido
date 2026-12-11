"""NR — une promotion `--interim` refuse un secret (UTF-8 ou latin-1 non decodable).

Depots git temporaires, aucun reseau, valeur de secret INVENTEE (format AWS reconnu).
"""
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
fdp = importlib.import_module("forge_dist_publish")

_ENV = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "safe.directory=*",
        "-c", "commit.gpgsign=false"]
# valeur factice, assemblee ici pour ne pas figurer en clair dans le depot
_SECRET = "AKIA" + "Q7R2M5XT9WLD3HNB"


def _git(cwd, *a):
    return subprocess.run(["git", *_ENV, *a], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()


def _monde(tmp_path, monkeypatch, fichiers_bytes: dict):
    src, dist = tmp_path / "src", tmp_path / "dist"
    src.mkdir()
    dist.mkdir()
    _git(src, "init", "-b", "main")
    _git(dist, "init", "-b", "main")
    (dist / "RELEASE.txt").write_text("release", encoding="utf-8")
    _git(dist, "add", "-A")
    _git(dist, "commit", "-m", "release")
    for rel in fdp.WORKFLOWS_DIST:
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text("name: x\n", encoding="utf-8")
    for rel, data in fichiers_bytes.items():
        (src / rel).write_bytes(data)
    _git(src, "add", "-A")
    _git(src, "commit", "-m", "s1")
    monkeypatch.setattr(fdp, "ROOT", src)
    monkeypatch.setattr(fdp, "TMP", tmp_path)
    monkeypatch.setattr(fdp, "ensure_dist_repo", lambda d, r: None)
    monkeypatch.setattr(sys, "argv", ["x", "--source", "HEAD", "--dist-path", str(dist),
                                      "--interim"])
    return dist


def test_source_propre_est_promue(tmp_path, monkeypatch):
    dist = _monde(tmp_path, monkeypatch, {"a.txt": b"rien a voir\n"})
    assert fdp.main() == 0
    assert "interim" in _git(dist, "log", "-1", "--format=%s", "next")


def test_secret_factice_dans_la_source_refuse(tmp_path, monkeypatch):
    dist = _monde(tmp_path, monkeypatch,
                  {"conf.txt": f"cle = {_SECRET}\n".encode("utf-8")})
    with pytest.raises(RuntimeError, match="secret"):
        fdp.main()
    assert _git(dist, "log", "--format=%s", "next", "--not", "main") == ""


def test_secret_factice_dans_fichier_latin1_refuse(tmp_path, monkeypatch):
    donnees = ("caf\xe9 = d\xe9j\xe0 vu\ncle = %s\n" % _SECRET).encode("latin-1")
    with pytest.raises(UnicodeDecodeError):
        donnees.decode("utf-8")
    dist = _monde(tmp_path, monkeypatch, {"notes.txt": donnees})
    with pytest.raises(RuntimeError, match="secret"):
        fdp.main()
    assert _git(dist, "log", "--format=%s", "next", "--not", "main") == ""

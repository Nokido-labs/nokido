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
                          text=True, errors="replace").stdout.strip()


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


def _monde_chemins(tmp_path, monkeypatch, fichiers_bytes: dict):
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
        cible = src / rel
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_bytes(data)
    _git(src, "add", "-A")
    _git(src, "commit", "-m", "s1")
    monkeypatch.setattr(fdp, "ROOT", src)
    monkeypatch.setattr(fdp, "TMP", tmp_path)
    monkeypatch.setattr(fdp, "ensure_dist_repo", lambda d, r: None)
    monkeypatch.setattr(sys, "argv", ["x", "--source", "HEAD", "--dist-path", str(dist),
                                      "--interim"])
    return src, dist


def test_fichier_hors_liste_blanche_exclu_et_aucun_commit_alpha(tmp_path, monkeypatch):
    src, dist = _monde_chemins(
        tmp_path,
        monkeypatch,
        {
            "a.txt": b"public\n",
            "docs/ip/brevet.md": b"confidentiel\n",
            "docs/interne_non_publie.md": b"interne\n",
            "sandbox/prive.txt": b"bac\n",
            ".env": b"VAR=1\n",
        },
    )
    assert fdp.main() == 0
    arbre = set(_git(dist, "ls-tree", "-r", "--name-only", "next").splitlines())
    assert "a.txt" in arbre
    assert "docs/ip/brevet.md" not in arbre
    assert "docs/interne_non_publie.md" not in arbre
    assert "sandbox/prive.txt" not in arbre
    assert ".env" not in arbre
    sha_alpha = _git(src, "rev-parse", "HEAD")
    commits_next = set(_git(dist, "rev-list", "next").splitlines())
    assert sha_alpha not in commits_next


def test_promotion_refuse_chemin_prive_dans_nom_de_fichier(tmp_path, monkeypatch):
    _src, dist = _monde_chemins(
        tmp_path,
        monkeypatch,
        {"cfg/localhost/net.txt": b"ok\n"},
    )
    with pytest.raises(RuntimeError, match="chemins owner residuels"):
        fdp.main()
    assert _git(dist, "log", "--format=%s", "next", "--not", "main") == ""


def test_promotion_refuse_chemin_prive_dans_fichier_latin1(tmp_path, monkeypatch):
    donnees = b"caf\xe9 = %USERPROFILE%\\secret\n"
    _src, dist = _monde_chemins(tmp_path, monkeypatch, {"notes.txt": donnees})
    with pytest.raises(RuntimeError, match="chemins owner residuels"):
        fdp.main()
    assert _git(dist, "log", "--format=%s", "next", "--not", "main") == ""


def test_promotion_refuse_fail_closed_si_profil_public_absent(tmp_path, monkeypatch):
    _src, dist = _monde_chemins(tmp_path, monkeypatch, {"a.txt": b"ok\n"})
    sys.path.insert(0, str(REPO / "app"))
    eg = importlib.import_module("forge_git_egress")
    monkeypatch.setattr(eg, "load_manifest", lambda: {"profiles": {}})
    with pytest.raises(RuntimeError, match="public"):
        fdp.main()
    assert _git(dist, "log", "--format=%s", "next", "--not", "main") == ""

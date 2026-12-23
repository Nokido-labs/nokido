"""NR PUB-INTERIM-004 (spec 19/12) : le commit `interim` porte le journal (date | auteur | sujet) des commits couverts
depuis la promotion precedente, passe par les MEMES gardes que le contenu publie ; un journal non assaini fait refuser
la promotion. Depots git temporaires, aucun reseau, jamais le vrai depot dist (meme monde que
test_promotion_intermediaire_incrementale_nr).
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
                          text=True, encoding="utf-8", errors="replace").stdout.strip()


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
    sha1 = _commit_source(src, base, "premier changement s1")
    monkeypatch.setattr(fdp, "ROOT", src)
    monkeypatch.setattr(fdp, "TMP", tmp_path)
    monkeypatch.setattr(fdp, "ensure_dist_repo", lambda d, r: None)
    return SimpleNamespace(src=src, dist=dist, sha1=sha1)


def _interim(monkeypatch, dist):
    monkeypatch.setattr(sys, "argv", ["x", "--source", "HEAD", "--dist-path", str(dist), "--interim"])
    return fdp.main()


def test_journal_liste_les_commits_couverts_depuis_la_promotion_precedente(monde, monkeypatch):
    assert _interim(monkeypatch, monde.dist) == 0
    msg1 = _git(monde.dist, "log", "-1", "--format=%B", "next")
    assert "Commits couverts (date | auteur | sujet)" in msg1
    assert "promotion precedente illisible" in msg1, "le dist ne portait aucun SHA : le journal doit le DIRE"
    assert "| premier changement s1" in msg1

    _commit_source(monde.src, {"a.txt": "alpha modifie\n"}, "second changement s2")
    assert _interim(monkeypatch, monde.dist) == 0
    msg2 = _git(monde.dist, "log", "-1", "--format=%B", "next")
    assert "| second changement s2" in msg2
    assert "premier changement s1" not in msg2, "le journal ne couvre que le delta depuis la promotion precedente"
    assert "promotion precedente illisible" not in msg2


def test_journal_caviarde_l_identifiant_de_client_oauth(monde, monkeypatch):
    assert _interim(monkeypatch, monde.dist) == 0
    client = "OAUTH_" + "nkc_" + "Zz9Yy8Xx7Ww6"
    _commit_source(monde.src, {"a.txt": "alpha modifie\n"}, "integre(%s): fix(x): y" % client)
    assert _interim(monkeypatch, monde.dist) == 0
    msg = _git(monde.dist, "log", "-1", "--format=%B", "next")
    assert "integre(OAUTH_<client>): fix(x): y" in msg
    assert client not in msg


def test_message_long_passe_par_fichier_jamais_en_argument(monde, monkeypatch):
    """Essai a blanc 19/12 (job_2e0493325a27) : journal de 651 lignes -> `git commit -m` -> WinError 206."""
    journal = ["- 2026-12-19 | user | sujet %04d %s" % (i, "x" * 60) for i in range(900)]  # ~ 80 000 caracteres
    monkeypatch.setattr(fdp, "journal_interim", lambda s, d, plafond=200: journal)
    vus = []
    vrai_run = fdp.run

    def espion(cmd, *a, **k):
        vus.append(list(cmd))
        return vrai_run(cmd, *a, **k)

    monkeypatch.setattr(fdp, "run", espion)
    assert _interim(monkeypatch, monde.dist) == 0
    commits = [c for c in vus if "commit" in c]
    assert commits and all("-m" not in c and sum(map(len, c)) < 2000 for c in commits), commits
    msg = _git(monde.dist, "log", "-1", "--format=%B", "next")
    assert "sujet 0899" in msg, "le message entier, journal compris, doit etre dans le commit"


def test_journal_portant_un_secret_refuse_la_promotion(monde, monkeypatch):
    assert _interim(monkeypatch, monde.dist) == 0
    avant = _git(monde.dist, "rev-parse", "next")
    faux_jeton = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"  # assemble a l'execution : rien dans la source
    _commit_source(monde.src, {"a.txt": "alpha modifie\n"}, "fuite %s" % faux_jeton)
    try:
        rc = _interim(monkeypatch, monde.dist)
    except (RuntimeError, SystemExit):
        rc = "refus"
    assert rc != 0, "un sujet de commit portant un secret doit faire refuser la promotion"
    assert _git(monde.dist, "rev-parse", "next") == avant, "aucun commit interim ne doit partir"

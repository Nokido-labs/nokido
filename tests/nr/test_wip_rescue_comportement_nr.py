"""NR comportemental de tools/forge_wip_rescue.py (constat pair ChatGPT 12/12, recup_worktree_20261212,
approuve ordre-25abeac6d37a). Le seul NR existant (`test_appui_forge_wip_rescue_nr`) ne verifiait que le chargement.

Intention gardee (c130c6c91, 11/06) : filet anti-perte MULTI-AGENT -- capturer tout l'uncommitted (suivi + non suivi +
suppressions) sur une branche `wip/rescue-*` SANS toucher le working tree ni l'index reel. Defauts couverts :
  1. index temporaire concatene sous `<REPO>/.git/` : faux dans un worktree lie (`.git` y est un FICHIER) ;
  2. suffixe constant + `branch -f` : une 2e capture ECRASAIT l'unique point de recuperation ;
  3. codes de retour non controles : « OK » possible apres un echec git.
Chemin reel : le script est lance tel quel (LAFORGE_ROOT -> depot temporaire), comme en production.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "forge_wip_rescue.py"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git absent")

_ID = {"GIT_AUTHOR_NAME": "nr", "GIT_AUTHOR_EMAIL": "nr@example.invalid",
       "GIT_COMMITTER_NAME": "nr", "GIT_COMMITTER_EMAIL": "nr@example.invalid",
       "GIT_CONFIG_NOSYSTEM": "1"}


def _git(repo, *args):
    env = dict(os.environ, **_ID)
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace", env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _depot(tmp_path) -> Path:
    repo = tmp_path / "depot"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "suivi.txt").write_text("v1\n", encoding="utf-8")
    (repo / "a_supprimer.txt").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "suivi.txt", "a_supprimer.txt")
    _git(repo, "commit", "-q", "-m", "base")
    # travail non commite d'« autres agents » : modif suivie, fichier non suivi, suppression, et un fichier indexe
    (repo / "suivi.txt").write_text("v2 non commite\n", encoding="utf-8")
    (repo / "nouveau.txt").write_text("non suivi\n", encoding="utf-8")
    (repo / "a_supprimer.txt").unlink()
    (repo / "indexe.txt").write_text("dans l'index reel\n", encoding="utf-8")
    _git(repo, "add", "indexe.txt")
    return repo


def _lancer(repo, *args):
    env = dict(os.environ, **_ID, LAFORGE_ROOT=str(repo), PYTHONUTF8="1")
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, errors="replace",
                          env=env)


def _branches(repo):
    return [b.strip() for b in _git(repo, "branch", "--list", "wip/rescue-*", "--format=%(refname:short)").splitlines()
            if b.strip()]


def _etat(repo):
    return (_git(repo, "status", "--porcelain"), _git(repo, "diff", "--cached"), _git(repo, "diff"),
            (repo / "suivi.txt").read_text(encoding="utf-8"))


def test_capture_complete_sans_toucher_index_ni_arbre(tmp_path):
    repo = _depot(tmp_path)
    avant = _etat(repo)
    r = _lancer(repo, "essai")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _etat(repo) == avant, "working tree ou index reel modifie"
    (br,) = _branches(repo)
    assert _git(repo, "show", f"{br}:suivi.txt") == "v2 non commite\n"
    assert _git(repo, "show", f"{br}:nouveau.txt") == "non suivi\n"
    assert _git(repo, "show", f"{br}:indexe.txt") == "dans l'index reel\n"
    assert "a_supprimer.txt" not in _git(repo, "ls-tree", "--name-only", br)


def test_capture_dans_un_worktree_lie(tmp_path):
    repo = _depot(tmp_path)
    _git(repo, "stash", "-u", "-q")
    wt = tmp_path / "wt"
    _git(repo, "worktree", "add", "-q", "-b", "travail", str(wt))
    assert (wt / ".git").is_file(), "precondition : .git est un fichier dans un worktree lie"
    (wt / "suivi.txt").write_text("travail du worktree\n", encoding="utf-8")
    (wt / "neuf_wt.txt").write_text("non suivi wt\n", encoding="utf-8")
    r = _lancer(wt, "wt")
    assert r.returncode == 0, r.stdout + r.stderr
    (br,) = _branches(wt)
    assert _git(wt, "show", f"{br}:suivi.txt") == "travail du worktree\n"
    assert _git(wt, "show", f"{br}:neuf_wt.txt") == "non suivi wt\n"
    assert not list((repo / ".git").glob("wip-rescue-index*")), "index temporaire laisse derriere"


def test_deux_captures_ne_s_ecrasent_jamais(tmp_path):
    repo = _depot(tmp_path)
    assert _lancer(repo).returncode == 0
    (premiere,) = _branches(repo)
    sha1 = _git(repo, "rev-parse", premiere).strip()
    (repo / "suivi.txt").write_text("v3\n", encoding="utf-8")
    assert _lancer(repo).returncode == 0                      # suffixe par defaut : distinct
    assert _lancer(repo, "meme").returncode == 0
    (repo / "suivi.txt").write_text("v4\n", encoding="utf-8")
    assert _lancer(repo, "meme").returncode == 0              # meme suffixe explicite : jamais ecrase
    branches = _branches(repo)
    assert len(branches) == 4, branches
    assert _git(repo, "rev-parse", premiere).strip() == sha1, "le premier point de recuperation a ete deplace"


def test_echec_git_jamais_annonce_ok(tmp_path):
    repo = tmp_path / "pas_de_head"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "f.txt").write_text("x\n", encoding="utf-8")
    r = _lancer(repo, "x")
    assert r.returncode != 0
    assert "OK" not in r.stdout
    assert _branches(repo) == []

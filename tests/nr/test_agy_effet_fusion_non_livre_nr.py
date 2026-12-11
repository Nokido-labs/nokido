"""NR -- une fusion n'est pas du travail produit, et une delegation sans commit propre n'est pas un SUCCESS.

2026-10-13 : AGY a fusionne alpha dans sa branche (1 commit de fusion apportant 1337 commits d'ailleurs), modifie
forge_session_context.py, puis s'est arrete sur 5 fichiers NON committes. Le drain a ecrit « commits produits :
1338 » et relaye SUCCESS. Du travail non committe dans un worktree n'est ni relisible par le hub ni fusionnable.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(60)

SOURCE = Path(__file__).resolve().parents[2] / "tools" / "forge_task_executor.py"


def _mod():
    spec = importlib.util.spec_from_file_location("task_exec_nr_fusion", SOURCE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _git(d, *args):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    # core.longpaths : pre-vol job_3dadc8d69fc8 (famille C, cause lue grace a 655f77d97) -- `rebase` y
    # echouait « fatal: failed to stat ...: Filename too long » : le basetemp du worktree de reference
    # depasse MAX_PATH une fois les fichiers d'etat du rebase ajoutes. Sans incidence hors Windows.
    longs = "false" if os.environ.get("NOKIDO_NR_SANS_LONGPATHS") == "1" else "true"   # contre-epreuve du NR
    p = subprocess.run(["git", "-c", "safe.directory=*", "-c", "core.longpaths=%s" % longs, "-c", "user.name=nr",
                        "-c", "user.email=nr@x", "-C", str(d), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    # Pre-vol job_78ff0afe59db (famille C) : `rebase` a echoue dans le bloc pur, vert isole, et
    # check=True avalait la sortie de git -- cause ILLISIBLE. L'echec porte desormais rc + stderr
    # + les variables d'environnement qui influencent git (HOME, XDG, TEMP), pour nommer la fuite.
    if p.returncode:
        indices = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "XDG_CONFIG_HOME", "TEMP", "TMP")}
        raise AssertionError("git %s -> rc=%s\nstderr: %s\nenv: %s"
                             % (" ".join(args), p.returncode, (p.stderr or "").strip()[-800:], indices))


def _commit(d, nom):
    (d / nom).write_text(nom, encoding="utf-8")
    _git(d, "add", nom)
    _git(d, "commit", "-q", "-m", nom)


def test_une_fusion_n_est_pas_du_travail_produit(tmp_path):
    m = _mod()
    _git(tmp_path, "init", "-q", "-b", "travail")
    _commit(tmp_path, "base.txt")
    _git(tmp_path, "checkout", "-q", "-b", "alpha")
    for i in range(3):
        _commit(tmp_path, "alpha%d.txt" % i)
    _git(tmp_path, "checkout", "-q", "travail")
    avant = m._etat_git(str(tmp_path))
    _git(tmp_path, "merge", "-q", "--no-ff", "-m", "sync alpha", "alpha")
    (tmp_path / "session.py").write_text("travail en cours", encoding="utf-8")
    effet = m._effet_observe(str(tmp_path), avant)
    assert "commits produits : 0" in effet and "1 fusion" in effet, effet
    assert "fichiers non commites : 1" in effet, effet


def test_un_commit_propre_apres_fusion_compte_un(tmp_path):
    m = _mod()
    _git(tmp_path, "init", "-q", "-b", "travail")
    _commit(tmp_path, "base.txt")
    _git(tmp_path, "checkout", "-q", "-b", "alpha")
    _commit(tmp_path, "alpha0.txt")
    _git(tmp_path, "checkout", "-q", "travail")
    avant = m._etat_git(str(tmp_path))
    _git(tmp_path, "merge", "-q", "--no-ff", "-m", "sync alpha", "alpha")
    _commit(tmp_path, "osmoregulation.py")
    assert "commits produits : 1" in m._effet_observe(str(tmp_path), avant)


def test_non_livre_si_aucun_commit_et_travail_laisse():
    m = _mod()
    effet = "[effet observe] commits produits : 0 (4b06baa74..1296eece5) ; fichiers non commites : 5"
    assert m._non_livre(effet, "Je teste ... Je valide ...") == (
        "[NON LIVRE] aucun commit propre, 5 fichier(s) non committe(s)")


def test_pas_non_livre_pour_un_rapport_qui_pointe_son_artefact_ni_pour_un_commit():
    m = _mod()
    effet0 = "[effet observe] commits produits : 0 (a..b) ; fichiers non commites : 1"
    assert m._non_livre(effet0, '{"pointer_ref": "file:rapport.md"}') is None
    assert m._non_livre("[effet observe] commits produits : 2 (a..b) ; fichiers non commites : 3", "") is None
    assert m._non_livre("[effet observe] commits produits : 0 (a..b) ; fichiers non commites : 0", "") is None
    assert m._non_livre("[effet observe] git ILLISIBLE dans x : rien n'est prouve", "") is None


# 22/10 (bug_juge_compte_les_commits_d_alpha_comme_livraison) : `--first-parent --no-merges` n'ecarte que les
# FUSIONS ; un ff-only ou un rebase sur alpha pendant la tache rend alpha lineaire et `avant..apres` le compte.
def _depot_alpha(d):
    _git(d, "init", "-q", "-b", "alpha")
    _commit(d, "base.txt")
    _git(d, "checkout", "-q", "-b", "wip")


def _alpha_avance(d, n=3):
    _git(d, "checkout", "-q", "alpha")
    for i in range(n):
        _commit(d, "alpha%d.txt" % i)
    _git(d, "checkout", "-q", "wip")


def test_ff_sur_alpha_sans_commit_propre_compte_zero(tmp_path):
    m = _mod()
    _depot_alpha(tmp_path)
    _alpha_avance(tmp_path)
    avant = m._etat_git(str(tmp_path))
    _git(tmp_path, "merge", "-q", "--ff-only", "alpha")
    effet = m._effet_observe(str(tmp_path), avant)
    assert "commits produits : 0" in effet, effet


def test_ff_sur_alpha_puis_un_commit_propre_compte_un(tmp_path):
    m = _mod()
    _depot_alpha(tmp_path)
    _alpha_avance(tmp_path)
    avant = m._etat_git(str(tmp_path))
    _git(tmp_path, "merge", "-q", "--ff-only", "alpha")
    _commit(tmp_path, "mien.txt")
    effet = m._effet_observe(str(tmp_path), avant)
    assert "commits produits : 1" in effet, effet


def test_rebase_tient_sous_un_chemin_profond(tmp_path):
    """NR 2026-11-15 (famille C du pre-vol job_3dadc8d69fc8) : sous le basetemp profond du worktree de reference,
    `git rebase` echouait « Filename too long » (MAX_PATH). Contre-epreuve : NOKIDO_NR_SANS_LONGPATHS=1 doit le
    faire echouer sous Windows."""
    profond = tmp_path
    while len(str(profond)) < 200:
        profond = profond / ("p" * 30)
    profond.mkdir(parents=True)
    m = _mod()
    _depot_alpha(profond)
    _commit(profond, "mien0.txt")
    _alpha_avance(profond)
    avant = m._etat_git(str(profond))
    _git(profond, "rebase", "-q", "alpha")
    _commit(profond, "mien1.txt")
    assert "commits produits : 2" in m._effet_observe(str(profond), avant)


def test_rebase_sur_alpha_compte_seulement_les_commits_propres(tmp_path):
    m = _mod()
    _depot_alpha(tmp_path)
    _commit(tmp_path, "mien0.txt")
    _alpha_avance(tmp_path)
    avant = m._etat_git(str(tmp_path))
    _git(tmp_path, "rebase", "-q", "alpha")
    _commit(tmp_path, "mien1.txt")
    effet = m._effet_observe(str(tmp_path), avant)
    assert "commits produits : 2" in effet, effet

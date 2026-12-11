"""NR 30/11 : un worktree de tache ENREGISTRE dans git mais sans `.git` (creation ou retrait interrompu) ne doit pas
faire echouer la tache comme « travail non committe ».

Mesure (logs/task_executor_claude_headless_oauth.log 18:42, P1a.2 job_775bfdad) : harness endormi -> tache laissee
en attente -> `git worktree remove` refuse (« validation failed ... .git does not exist »), la voie reliquat exigeait
un worktree DESENREGISTRE -> False -> `_wt_tache_ouvrir` lancait `rev-parse` dans un dossier sans .git (donc dans le
depot parent), branche differente -> REFUS -> tache failed a tort. Sans .git, git ne peut rien y tracer : prune, puis
le reliquat s'efface.
"""

from __future__ import annotations

import subprocess

import tools.forge_task_executor as te


def _git(cwd, *args):
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", str(cwd), *args], capture_output=True, text=True,
                          errors="replace")


def _depot(tmp_path):
    depot = tmp_path / "depot"
    depot.mkdir()
    _git(depot, "init", "-q", "-b", "alpha")
    # un VRAI fichier : un index vide + tete detachee est lu (a raison) comme une « creation interrompue »
    (depot / "README.md").write_text("depot de test\n", encoding="utf-8")
    _git(depot, "add", "README.md")
    _git(depot, "-c", "user.email=nr@local", "-c", "user.name=nr", "commit", "-q", "-m", "racine")
    return depot


def test_worktree_enregistre_sans_git_est_retire(tmp_path):
    depot = _depot(tmp_path)
    chemin = tmp_path / "taches" / "agent_x_123456789abc"
    assert _git(depot, "worktree", "add", "--detach", str(chemin), "alpha").returncode == 0
    (chemin / ".git").unlink()                      # l'etat mesure : dossier present, enregistre, sans .git
    assert chemin.exists()
    assert te._wt_tache_retirer(chemin, depot=depot) is True
    assert not chemin.exists()
    assert str(chemin.name) not in _git(depot, "worktree", "list").stdout


def test_ouvrir_apres_reliquat_sans_git_ne_refuse_pas(tmp_path):
    depot = _depot(tmp_path)
    racine = tmp_path / "taches"
    task_id = "job_775bfdad_nr"
    chemin = racine / ("%s_%s" % ("agent_x", te._wt_court(task_id)))
    assert _git(depot, "worktree", "add", "--detach", str(chemin), "alpha").returncode == 0
    (chemin / ".git").unlink()
    ouvert = te._wt_tache_ouvrir("agent_x", task_id, depot=depot, racine=racine)
    assert (ouvert / ".git").exists()


def test_worktree_avec_travail_non_committe_reste_conserve(tmp_path):
    depot = _depot(tmp_path)
    chemin = tmp_path / "taches" / "agent_y_123456789abc"
    assert _git(depot, "worktree", "add", "--detach", str(chemin), "alpha").returncode == 0
    (chemin / "travail.py").write_text("x = 1\n", encoding="utf-8")
    assert te._wt_tache_retirer(chemin, depot=depot) is False      # garde inchangee : le travail n'est jamais efface
    assert (chemin / "travail.py").exists()


def test_status_illisible_conserve_le_worktree(tmp_path, monkeypatch):
    # UNKNOWN != NO : `_chemins_travail` lisait un status None comme « aucun travail » -> remove --force.
    depot = _depot(tmp_path)
    chemin = tmp_path / "taches" / "agent_z_123456789abc"
    assert _git(depot, "worktree", "add", "--detach", str(chemin), "alpha").returncode == 0
    (chemin / "travail.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(te, "_chemins_status", lambda wt: None)
    assert te._wt_tache_retirer(chemin, depot=depot) is False
    assert (chemin / "travail.py").exists()

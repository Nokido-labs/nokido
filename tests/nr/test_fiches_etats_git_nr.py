# -*- coding: utf-8 -*-
"""NR 06/12 (3e critique ChatGPT, P1-3) : fiches_non_commitees ne comparait que la PRESENCE du chemin dans HEAD ; une
fiche commise puis modifiee (index ou fichier) passait pour commise. Etats par BLOB : HEAD, index, fichier de travail
-> UNTRACKED / STAGED / WORKTREE_MODIFIED / CLEAN_HEAD ; erreur git = None, jamais une liste vide."""
import subprocess

from nokido_agent.app import forge_watch_agent as W


def _git(r, *a):
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "core.autocrlf=false", "-C", str(r),
                    *a], check=True, capture_output=True)


def _depot(tmp_path):
    r = tmp_path
    v = r / "docs" / "veilles"
    v.mkdir(parents=True)
    _git(r, "init", "-q")
    _git(r, "config", "core.autocrlf", "false")  # hash-object lit la config DU DEPOT (comme git add)
    for n in ("a", "b", "c"):
        (v / ("fiche_%s.md" % n)).write_text("# %s\n" % n, encoding="utf-8")
    _git(r, "add", "docs/veilles")
    _git(r, "commit", "-q", "-m", "init")
    (v / "fiche_b.md").write_text("# b modifiee\n", encoding="utf-8")       # fichier != index
    (v / "fiche_c.md").write_text("# c indexee\n", encoding="utf-8")        # index != HEAD
    _git(r, "add", "docs/veilles/fiche_c.md")
    (v / "fiche_d.md").write_text("# d\n", encoding="utf-8")                # jamais ajoutee
    (v / "fiche_e.md").write_text("# e\n", encoding="utf-8")                # ajoutee, pas dans HEAD
    _git(r, "add", "docs/veilles/fiche_e.md")
    return r


def test_etats_par_blob(tmp_path):
    e = W.etats_git_fiches(_depot(tmp_path))
    assert e == {"fiche_a.md": "CLEAN_HEAD", "fiche_b.md": "WORKTREE_MODIFIED", "fiche_c.md": "STAGED",
                 "fiche_d.md": "UNTRACKED", "fiche_e.md": "STAGED"}, e


def test_non_commitees_tout_sauf_clean_head(tmp_path):
    assert W.fiches_non_commitees(_depot(tmp_path)) == ["fiche_b.md", "fiche_c.md", "fiche_d.md", "fiche_e.md"]


def test_erreur_git_illisible_jamais_vide(tmp_path):
    (tmp_path / "docs" / "veilles").mkdir(parents=True)
    (tmp_path / "docs" / "veilles" / "fiche_z.md").write_text("z", encoding="utf-8")
    assert W.etats_git_fiches(tmp_path) is None   # pas un depot git
    assert W.fiches_non_commitees(tmp_path) is None

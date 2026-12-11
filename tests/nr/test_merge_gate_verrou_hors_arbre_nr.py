"""NR -- le verrou d'integration ne s'ecrit JAMAIS dans l'arbre de travail (rejeu certifiant 7f0fca394).

`reconcilier` posait `nokido_integration.lock` dans `.git` s'il etait un dossier, SINON a la racine de l'arbre. Or
dans un sous-module ou un worktree `.git` est un FICHIER : la CI de reference a vu le verrou apparaitre dans le
worktree juge et a refuse la capture (`CAPTURE_REFUSED ... nokido_integration.lock [INATTENDU]`).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_merge_gate as mg  # noqa: E402


def test_depot_classique_le_verrou_va_dans_le_dossier_git(tmp_path):
    (tmp_path / ".git").mkdir()
    assert mg._dossier_verrou(tmp_path) == tmp_path / ".git"


def test_sous_module_le_verrou_va_dans_modules(tmp_path):
    modules = tmp_path / "parent" / ".git" / "modules" / "Nokido"
    modules.mkdir(parents=True)
    arbre = tmp_path / "parent" / "Nokido"
    arbre.mkdir()
    (arbre / ".git").write_text("gitdir: ../.git/modules/Nokido\n", encoding="utf-8")
    assert mg._dossier_verrou(arbre) == modules.resolve()


def test_worktree_le_verrou_va_dans_le_depot_commun(tmp_path):
    commun = tmp_path / "depot" / ".git"
    wt_meta = commun / "worktrees" / "ci-reference-x"
    wt_meta.mkdir(parents=True)
    (wt_meta / "commondir").write_text("../..\n", encoding="utf-8")
    arbre = tmp_path / "worktree"
    arbre.mkdir()
    (arbre / ".git").write_text("gitdir: %s\n" % wt_meta, encoding="utf-8")
    assert mg._dossier_verrou(arbre) == commun.resolve()


def test_git_illisible_jamais_l_arbre(tmp_path):
    assert mg._dossier_verrou(tmp_path) != tmp_path


def test_reconcilier_dans_un_worktree_ne_pose_rien_dans_l_arbre(tmp_path, monkeypatch):
    """Chemin reel : `reconcilier` (le travail d'integration est neutralise, seul le verrou est juge)."""
    commun = tmp_path / "depot" / ".git"
    wt_meta = commun / "worktrees" / "w"
    wt_meta.mkdir(parents=True)
    (wt_meta / "commondir").write_text("../..\n", encoding="utf-8")
    arbre = tmp_path / "worktree"
    arbre.mkdir()
    (arbre / ".git").write_text("gitdir: %s\n" % wt_meta, encoding="utf-8")
    monkeypatch.setattr(mg, "_reconcilier_impl", lambda *a, **k: {"decision": "NEUTRALISE"})
    assert mg.reconcilier("0" * 40, [], root=str(arbre))["decision"] == "NEUTRALISE"
    assert not (arbre / "nokido_integration.lock").exists()
    assert (commun / "nokido_integration.lock").exists()

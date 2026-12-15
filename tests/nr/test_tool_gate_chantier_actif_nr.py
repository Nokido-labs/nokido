"""NR -- chantier actif (decision owner 12/12) : le deny natif de forge_tool_gate laisse ecrire dans un worktree de
chantier DECLARE et dans lui seul.

Paye le 12/12 : regle owner « tout chantier en worktree », mais le deny natif prenait `tools/forge_*.py` d'un worktree
pour le depot vivant et `governed_edit` n'ecrit que dans le depot principal -- le Lot 0a de la SPEC CI n'avait plus
AUCUN chemin d'ecriture. Comportement observe par `decide()` (le point d'entree du hook), jamais une sous-chaine.
"""
import importlib.util
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("forge_tool_gate_nr_chantier", RACINE / "tools" / "forge_tool_gate.py")
tg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tg)

REFUS_NATIF = "écriture native sur le dépôt Nokido refusée"


def _poste(tmp_path: Path, nom: str, branche: str | None, gitdir_sous_nokido: bool = True, fichier_git: bool = True):
    """Monte un poste factice : <tmp>/Script python IA/{Nokido/.git/worktrees/<nom>, nokido_worktrees/<nom>}."""
    base = tmp_path / "Script python IA"
    gitdir = (base / "Nokido" / ".git" / "worktrees" / nom) if gitdir_sous_nokido else (base / "Autre" / ".git" / nom)
    gitdir.mkdir(parents=True)
    (gitdir / "HEAD").write_text(("ref: refs/heads/%s\n" % branche) if branche else "0123456789abcdef\n",
                                 encoding="utf-8")
    wt = base / "nokido_worktrees" / nom
    (wt / "tools").mkdir(parents=True)
    if fichier_git:
        (wt / ".git").write_text("gitdir: %s\n" % gitdir.as_posix(), encoding="utf-8")
    return wt / "tools" / "forge_ci_reference.py"


@pytest.fixture
def enforce(monkeypatch):
    monkeypatch.setattr(tg, "_enforce_on", lambda: True)


def _decide(cible) -> dict:
    return tg.decide("claude", "CLAUDE", "Edit", {"file_path": str(cible)}, ring=1)


def test_worktree_de_chantier_declare_n_est_pas_refuse(tmp_path, enforce):
    d = _decide(_poste(tmp_path, "chantier_ci", "chantier/ci-lot0a"))
    assert REFUS_NATIF not in str(d.get("reason") or ""), d


@pytest.mark.parametrize("cas, kw", [
    ("tache deleguee", {"branche": "tache/claude_headless/x"}),
    ("HEAD detache", {"branche": None}),
    ("copie sans .git", {"branche": "chantier/x", "fichier_git": False}),
    ("gitdir d'un autre depot", {"branche": "chantier/x", "gitdir_sous_nokido": False}),
])
def test_un_worktree_non_declare_reste_refuse(tmp_path, enforce, cas, kw):
    d = _decide(_poste(tmp_path, "wt", **kw))
    assert d.get("action") == "block" and REFUS_NATIF in str(d.get("reason") or ""), (cas, d)


def test_une_traversee_hors_du_chantier_reste_refusee(tmp_path, enforce):
    """Le chemin passe par un chantier DECLARE mais `..` le ramene dans le depot vivant : refus."""
    cible = _poste(tmp_path, "chantier_ci", "chantier/ci-lot0a")
    traversee = str(cible.parent.parent) + "/../../Nokido/tools/forge_ci_reference.py"
    d = _decide(traversee)
    assert d.get("action") == "block" and REFUS_NATIF in str(d.get("reason") or ""), d


def test_le_depot_principal_reste_refuse(tmp_path, enforce):
    cible = tmp_path / "Script python IA" / "Nokido" / "tools" / "forge_ci_reference.py"
    d = _decide(cible)
    assert d.get("action") == "block" and REFUS_NATIF in str(d.get("reason") or ""), d

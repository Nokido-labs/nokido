"""NR contrat owner 12/12 (constat pair ChatGPT recup_worktree_20261212, ordre-25abeac6d37a) :
une generation STABLE exige un arbre PROPRE.

Avant : le statut decoulait des seuls tests ; une capture sur un arbre portant des modifications SUIVIES non
commitees pouvait etre STABLE alors que son point de retour (`depot.sha`) ne reconstruit que HEAD -- pas l'arbre
teste. Contrat : tests verts + arbre sale -> CANDIDATE avec le motif ecrit. Les NON SUIVIS restent hors de `propre`
(decision payee le 2026-09-07 : le depot en porte en permanence, les compter rendait STABLE impossible) ; ils restent
comptes dans `depot.non_suivis`.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_generation as G  # noqa: E402


def _faux_git(suivis_modifies: str, non_suivis: str = ""):
    def _git(*args, cwd=None):
        if args[:2] == ("rev-parse", "HEAD"):
            return "a" * 40
        if args[:1] == ("status",) and "--untracked-files=no" in args:
            return suivis_modifies
        if args[:1] == ("status",):
            return (suivis_modifies + "\n" + non_suivis).strip()
        return ""
    return _git


@pytest.fixture
def isole(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "DOSSIER", tmp_path / "gen")
    monkeypatch.setattr(G, "DOSSIER_ATTENTE", tmp_path / "attente")
    for nom, val in (("_lock", lambda: {}), ("_empreinte_capacites", lambda: {}), ("_submodules", lambda: []),
                     ("_paquets", lambda: {}), ("_prochain_numero", lambda: 1),
                     ("_gain_vs_precedente", lambda *a, **k: None), ("_append_oplog", lambda *a, **k: None)):
        monkeypatch.setattr(G, nom, val)
    return monkeypatch


def test_tests_verts_sur_arbre_sale_restent_candidate(isole):
    isole.setattr(G, "_git", _faux_git(" M app/forge_x.py"))
    gen = G.capturer(tests={"pure": "PASS"})
    assert gen["statut"] == "CANDIDATE"
    assert "propre" in gen["statut_raison"] or "sale" in gen["statut_raison"]
    assert gen["depot"]["propre"] is False


def test_tests_verts_sur_arbre_propre_sont_stables(isole):
    isole.setattr(G, "_git", _faux_git("", non_suivis="?? manifeste_regenere.json"))
    gen = G.capturer(tests={"pure": "PASS"})
    assert gen["statut"] == "STABLE", "un non-suivi ne doit pas empecher STABLE (decision 2026-09-07)"
    assert gen["depot"]["non_suivis"] == 1


def test_echec_reste_rejete_meme_sur_arbre_sale(isole):
    isole.setattr(G, "_git", _faux_git(" M app/forge_x.py"))
    assert G.capturer(tests={"pure": "FAIL"})["statut"] == "REJETEE"


def test_le_motif_est_ecrit_sur_disque(isole, tmp_path):
    isole.setattr(G, "_git", _faux_git(" M app/forge_x.py"))
    G.capturer(tests={"pure": "PASS"})
    (fichier,) = list((tmp_path / "gen").glob("GEN-*.json"))
    disque = json.loads(fichier.read_text(encoding="utf-8"))
    assert disque["statut"] == "CANDIDATE" and disque["statut_raison"]

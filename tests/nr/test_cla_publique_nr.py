"""NR 02/12 : le controle ICLA part au depot PUBLIC et y pointe vers une branche qui existe.

Mesure : cla.yml n'existait que dans le depot prive ; le public (ou arrivent les PR externes, modele AGPLv3 +
commercial) n'avait aucun controle CLA. Et cla.yml liait le texte de la CLA en /blob/alpha/, branche absente du
public (branches mesurees : main, stats) -> 404 pour le contributeur. Choix owner 02/12 : publier.
"""
import ast
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _workflows_dist():
    arbre = ast.parse((RACINE / "tools" / "forge_dist_publish.py").read_text(encoding="utf-8"))
    for noeud in arbre.body:
        if isinstance(noeud, ast.Assign) and any(getattr(c, "id", "") == "WORKFLOWS_DIST" for c in noeud.targets):
            return ast.literal_eval(noeud.value)
    raise AssertionError("WORKFLOWS_DIST introuvable : ILLISIBLE, pas sain")


def test_cla_est_embarque_au_public():
    assert ".github/workflows/cla.yml" in _workflows_dist()


def test_cla_utilise_le_fork_souverain_epingle():
    """Owner 02/12 : l'action amont est ARCHIVEE ; le fork Nokido-labs/cla-action, epingle par sha, la remplace."""
    texte = (RACINE / ".github" / "workflows" / "cla.yml").read_text(encoding="utf-8")
    assert "contributor-assistant/github-action@" not in texte
    assert "uses: Nokido-labs/cla-action@ca4a40a7d1004f18d9960b404b97e5f30a505a08" in texte
    assert "archived-uses" not in (RACINE / ".github" / "zizmor.yml").read_text(encoding="utf-8")


def test_cla_ne_lie_pas_une_branche_absente_du_public():
    texte = (RACINE / ".github" / "workflows" / "cla.yml").read_text(encoding="utf-8")
    assert "Nokido-labs/nokido/blob/alpha/" not in texte
    assert "Nokido-labs/nokido/blob/main/docs/CLA.md" in texte

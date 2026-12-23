"""NR 19/12 (OpenSSF documentation_interface) : la reference de l'interface MCP du hub est generee depuis le
catalogue vivant (forge_reference_interface) et reste a jour.

Les references ecrites a la main (docs/HUB_MCP_USAGE.md, docs/LAFORGE_MCP_INVENTORY.md) avaient vieilli depuis aout
sans que rien ne le signale. Ce test echoue des qu'un outil, un parametre ou une description du catalogue change sans
que docs/reference/INTERFACE_MCP.md soit regenere.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import forge_reference_interface as ri  # noqa: E402


def test_catalogue_lisible_et_non_vide():
    outils = ri.catalogue()
    noms = [o.get("name") for o in outils]
    assert len(outils) > 20 and all(noms), "catalogue MCP vide ou outil sans nom"
    assert len(set(noms)) == len(noms), "outil en double dans le catalogue"


def test_rendu_couvre_chaque_outil_et_le_contrat_de_sortie():
    outils = ri.catalogue()
    texte = ri.rendre(outils)
    for o in outils:
        assert "\n## %s\n" % o["name"] in texte, "outil absent de la reference : %s" % o["name"]
    assert "## Contrat de sortie" in texte


def test_reference_du_depot_a_jour():
    attendu = ri.rendre(ri.catalogue())
    assert ri.SORTIE.exists(), "reference absente : LAFORGE_PYTHON tools/forge_reference_interface.py"
    actuel = ri.SORTIE.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert actuel == attendu, "reference perimee : regenerer avec tools/forge_reference_interface.py"

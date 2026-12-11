"""NR 26/11 : --effort compatible avec le modele AGY reellement lance.

Mesure agy_job_8fdfaf97 : « --effort is not supported for model gemini-pro-orchestrator-neon » -> RIEN_PRODUIT.
"""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for p in (str(RACINE), str(RACINE / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as te  # noqa: E402


@pytest.mark.parametrize("modele", ["gemini-pro-orchestrator-neon", "gemini-pro-orchestrator",
                                    "gemini-pro-orchestrator-argon"])
def test_orchestrator_sans_effort(modele):
    assert te.effort_pour_modele_agy(modele, "low") == ""


@pytest.mark.parametrize("modele,attendu", [("gemini-4-neon-xhigh", "xhigh"),
                                            ("claude-opus-5-5-high", "high"), ("gemini-4-hydrogen-low", "low")])
def test_niveau_du_nom_prime(modele, attendu):
    assert te.effort_pour_modele_agy(modele, "low") == attendu


@pytest.mark.parametrize("modele", ["gemini-3.8-flash-low", "gemini-3.8-flash-medium", "gemini-3.8-flash-high"])
def test_flash_38_sans_effort(modele):
    """01/12 (mesure agy_job_c570461d, journal agy l.printmode.go:311) : « invalid model selection (--model
    "gemini-3.8-flash-medium" --effort "medium"): --effort is not supported for model » -> RIEN_PRODUIT, et TOUT repli
    d'un modele force indisponible tombait la-dessus. La famille 3.8-flash ne prend plus aucun --effort."""
    assert te.effort_pour_modele_agy(modele, "high") == ""


def test_modele_sans_niveau_garde_la_table():
    assert te.effort_pour_modele_agy("gemini-3.1-pro", "high") == "high"

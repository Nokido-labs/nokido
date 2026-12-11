"""NR 28/11 (decision owner : binome de chercheurs, modele PAR ROLE) : sur le slot AGY-GCP, une consigne peut choisir
son modele Vertex par une ligne `modele_agy: <id>` -- liste blanche seulement. Sans elle, le modele force du service
(LAFORGE_AGY_MODEL) reste servi tel quel ; un id hors liste blanche est ignore (jamais transmis a agy)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_task_executor as T  # noqa: E402


@pytest.fixture
def slot_gcp(monkeypatch):
    monkeypatch.setenv("LAFORGE_AGY_MODEL", "gemini-4-neon-high")
    monkeypatch.setattr(T, "_slot_agy", lambda: "gcp")


def test_consigne_choisit_son_modele_sur_le_slot_gcp(slot_gcp):
    desc = "taille: S\nmodele_agy: gemini-4-carbon-high\nconsigne:X.md@abc"
    assert T._modele_agy(desc) == "gemini-4-carbon-high"


def test_sans_directive_le_modele_force_reste_servi(slot_gcp):
    assert T._modele_agy("taille: S\nconsigne:X.md@abc") == "gemini-4-neon-high"


def test_id_hors_liste_blanche_ignore(slot_gcp):
    assert T._modele_agy("modele_agy: gpt-5;whoami\ntaille: S") == "gemini-4-neon-high"
    assert T._modele_agy("modele_agy: gemini-4-carbon-turbo") == "gemini-4-neon-high"


def test_effort_suit_le_niveau_du_modele_choisi(slot_gcp):
    assert T.effort_pour_modele_agy(T._modele_agy("modele_agy: gemini-4-carbon-high"), "low") == "high"
    assert T.effort_pour_modele_agy(T._modele_agy("modele_agy: gemini-4-neon-xhigh"), "low") == "xhigh"


# 28/11 (owner, 2e mesure : 27 modeles JOIGNABLES) : la liste blanche est la liste MESUREE, id par id.
@pytest.mark.parametrize("modele", ["gemini-4-hydrogen-xhigh", "gemini-3.8-flash-high", "gemini-3.5-flash",
                                    "gemini-3.1-pro-low-thinking", "gemini-3-flash-preview", "gemini-pro-orchestrator",
                                    "gemini-4-argon-low"])
def test_ids_mesures_acceptes(slot_gcp, modele):
    assert T._modele_agy("modele_agy: %s" % modele) == modele


@pytest.mark.parametrize("modele", ["gemini-4-carbon-xhigh", "gemini-4-argon-xhigh", "claude-opus-5-5-high",
                                    "claude-sonnet-5-5-high", "gemini-3.6-flash-high"])
def test_ids_non_joignables_refuses(slot_gcp, modele):
    assert T._modele_agy("modele_agy: %s" % modele) == "gemini-4-neon-high"


def test_max_omet_le_drapeau_effort():
    assert T.effort_pour_modele_agy("claude-opus-5-5-max", "low") == ""


def test_id_vertex_ignore_hors_slot_gcp(monkeypatch):
    """05/12 : depuis le choix owner du 01/12 (a7a662eaa, NR test_agy_modele_dynamique_abonnement_nr), hors slot GCP
    la directive est HONOREE si l'id est dans la liste ABONNEMENT. Ce qui reste interdit : un id Vertex seul (hors
    abonnement) transmis a agy sur l'abonnement."""
    monkeypatch.setenv("LAFORGE_AGY_MODEL", "gemini-4-neon-high")
    monkeypatch.setattr(T, "_slot_agy", lambda: "oauth")
    vertex_seul = "gemini-3.1-pro-low-thinking"
    assert vertex_seul in T._MODELES_VERTEX_AGY_GCP and vertex_seul not in T._MODELES_AGY_ABONNEMENT
    assert T._modele_agy("modele_agy: %s" % vertex_seul) != vertex_seul

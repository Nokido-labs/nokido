"""Tests NR pour le contrôleur de relance pur `decider_relance` (expérience P1)."""
from __future__ import annotations

import copy
import pytest

from app.forge_swarm_blackboard import (
    DIRECTION_PATIENCE,
    DIRECTION_SEUIL_STAGNE,
    decider_relance,
)

ACTIONS_VALIDES = {"continuer", "reflechir", "consolider", "pivoter"}


def test_defauts_utilisent_constantes_tableau_noir():
    assert decider_relance.__kwdefaults__["patience"] == DIRECTION_PATIENCE
    assert decider_relance.__kwdefaults__["seuil_stagne"] == DIRECTION_SEUIL_STAGNE
    res_seuil = decider_relance({"etat": "en_cours", "sans_amelioration": DIRECTION_SEUIL_STAGNE}, [])
    assert res_seuil["action"] == "pivoter"
    res_palier = decider_relance({"etat": "en_cours", "sans_amelioration": DIRECTION_SEUIL_STAGNE - 1}, [])
    assert res_palier["action"] == "consolider"
    res_ralenti = decider_relance({"etat": "en_cours", "sans_amelioration": 1}, [])
    assert res_ralenti["action"] == "reflechir"


def test_bras_c_main_inchange_patience_seuil_stagne():
    """Le bras C de `main` passe patience=DIRECTION_SEUIL_STAGNE : sa sequence reflechir/consolider/pivoter ne bouge pas."""
    p = DIRECTION_SEUIL_STAGNE
    actions = [decider_relance({"etat": "en_cours", "sans_amelioration": n}, [], patience=p)["action"]
               for n in range(0, p + 1)]
    assert actions == ["continuer", "reflechir", "consolider", "pivoter"]


@pytest.mark.parametrize(
    "direction",
    [
        {"etat": "ouverte"},
        {"etat": "ouverte", "sans_amelioration": 0},
        {"etat": "en_cours"},
        {"etat": "en_cours", "sans_amelioration": None},
    ],
)
def test_direction_neuve_continuer_sans_illisible(direction):
    res = decider_relance(direction, [])
    assert res["action"] == "continuer"
    assert "ILLISIBLE" not in res["raison"]
    assert res["axe_suivant"] is None


def test_stagnation_action_non_continuer():
    direction = {"etat": "stagne", "sans_amelioration": DIRECTION_SEUIL_STAGNE, "axe_suivant": "axe_b"}
    historique = [{"de": "en_cours", "vers": "stagne", "raison": "stagnation"}]
    res = decider_relance(direction, historique)
    assert res["action"] in ACTIONS_VALIDES
    assert res["action"] != "continuer"
    assert res["axe_suivant"] == "axe_b"


def test_progression_recente_continuer():
    direction = {"etat": "en_cours", "sans_amelioration": 0}
    historique = [{"de": "stagne", "vers": "en_cours", "raison": "amelioration 100"}]
    res = decider_relance(direction, historique)
    assert res["action"] == "continuer"
    assert res["axe_suivant"] is None


def test_direction_morte_pivoter():
    direction = {"etat": "morte", "sans_amelioration": DIRECTION_PATIENCE, "axe_suivant": "axe_c"}
    historique = [{"de": "stagne", "vers": "morte", "raison": "patience epuisee"}]
    res = decider_relance(direction, historique)
    assert res["action"] == "pivoter"
    assert res["axe_suivant"] == "axe_c"


@pytest.mark.parametrize(
    "direction,historique",
    [
        (None, []),
        ({}, []),
        ({"etat": "", "sans_amelioration": 0}, []),
        ({"etat": "en_cours", "sans_amelioration": -1}, []),
        ({"etat": "ouverte", "sans_amelioration": -1}, []),
        ({"etat": "en_cours", "sans_amelioration": "abc"}, []),
        ({"etat": "en_cours", "sans_amelioration": True}, []),
        ({"etat": "etat_inconnu", "sans_amelioration": 0}, []),
        ({"etat": "en_cours", "sans_amelioration": 0}, "pas_une_liste"),
    ],
)
def test_etat_illisible_ou_incomplet_continuer_illisible(direction, historique):
    res = decider_relance(direction, historique)
    assert res["action"] == "continuer"
    assert "ILLISIBLE" in res["raison"]
    assert res["axe_suivant"] is None


def test_fonction_pure_entrees_inchangees():
    direction = {"etat": "en_cours", "sans_amelioration": 2, "axe_suivant": "axe_d"}
    historique = [{"de": None, "vers": "en_cours", "raison": "ouverture"}]
    dir_avant = copy.deepcopy(direction)
    hist_avant = copy.deepcopy(historique)

    res = decider_relance(direction, historique)

    assert res["action"] in ACTIONS_VALIDES
    assert direction == dir_avant
    assert historique == hist_avant

"""NR : l'arbre des roadmaps lit le champ `etat` de tout item JSON, comme le decompte SSoT.

Vecu 13/11 : 4 items JSON lus SANS_MARQUEUR par `forge_roadmap_keeper.arbre` alors que le SSoT les lisait :
`{"intent": "FACT_PROPOSED", "etat": "PARTIEL", ...}` (ecrit tel quel par forge_roadmap_verif_appliquer, qui pose
`etat` dans tout JSON qui en porte un) et `{"intent": "ROADMAP_ITEM", "etat": "ouvert"}` (casse). Liste blanche
gardee : un `etat` inconnu reste SANS_MARQUEUR, jamais devine.
"""
import os
import sys
import types

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _d in (os.path.join(_RACINE, "tools"), _RACINE):
    if _d not in sys.path:
        sys.path.insert(0, _d)

keeper = pytest.importorskip("forge_roadmap_keeper", reason="arbre non importable")

FAITS = [
    {"key": "k_fact", "value": '{"intent": "FACT_PROPOSED", "etat": "PARTIEL", "verification": "[PARTIEL x]"}'},
    {"key": "k_casse", "value": '{"intent": "ROADMAP_ITEM", "etat": "ouvert", "titre": "t", "reste": "r"}'},
    {"key": "k_clos", "value": '{"intent": "FACT_PROPOSED", "etat": "CLOS", "verification": "[CLOS PERIME x]"}'},
    {"key": "k_inconnu", "value": '{"intent": "FACT_PROPOSED", "etat": "PEUT_ETRE"}'},
    {"key": "k_prose", "value": "[PARTIEL 2026-11-13 : x] item"},
]


@pytest.fixture()
def etats(monkeypatch, tmp_path):
    faux = types.ModuleType("forge_swarm_blackboard")
    faux.read_zone = lambda *a, **k: list(FAITS)
    for nom in ("nokido_agent", "nokido_agent.app"):
        monkeypatch.setitem(sys.modules, nom, types.ModuleType(nom))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_swarm_blackboard", faux)
    doc = keeper.arbre(out=str(tmp_path / "arbre.json"))
    return {it["cle"]: it["etat"] for it in doc["items"]}


def test_etat_json_hors_roadmap_item_est_lu(etats):
    assert etats["k_fact"] == "PARTIEL"
    assert etats["k_clos"] == "CLOS"


def test_etat_json_en_minuscules_est_lu(etats):
    assert etats["k_casse"] == "OUVERT"


def test_etat_inconnu_reste_sans_marqueur_et_la_prose_inchangee(etats):
    assert etats["k_inconnu"] == "SANS_MARQUEUR"
    assert etats["k_prose"] == "PARTIEL"

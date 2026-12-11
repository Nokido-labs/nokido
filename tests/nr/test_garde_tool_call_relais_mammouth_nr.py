"""NR 28/11 (job_c29f9cf5 : `[modele: mammouth/gpt-5.5]` refuse TOOL_CALL_NON_DECLARE ; le cache models.dev ne
contient AUCUN modele du fournisseur `mammouth`, qui RELAIE des modeles connus) : pour le relais mammouth, la capacite
se lit sous les fournisseurs d'origine du meme id ; acceptee seulement si TOUS ceux qui le declarent disent
`tool_call: true` (liste blanche) ; absent partout ou contradictoire -> refus, comme avant."""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_task_executor as T  # noqa: E402

REG = {
    "aihubmix": {"models": {"gpt-5.5": {"tool_call": True}, "mixte": {"tool_call": True}}},
    "requesty": {"models": {"gpt-5.5": {"tool_call": True}, "mixte": {"tool_call": False}}},
    "openai": {"models": {"gpt-4o": {"tool_call": True}}},
}


def test_relais_mammouth_herite_d_une_declaration_unanime():
    assert T.garde_tool_call("mammouth/gpt-5.5", REG) is None


def test_relais_mammouth_contradiction_refusee():
    assert str(T.garde_tool_call("mammouth/mixte", REG)).startswith("TOOL_CALL_NON_DECLARE")


def test_relais_mammouth_inconnu_partout_refuse():
    assert str(T.garde_tool_call("mammouth/inexistant", REG)).startswith("TOOL_CALL_NON_DECLARE")


def test_autre_fournisseur_inchange_pas_d_heritage():
    assert str(T.garde_tool_call("requesty/gpt-4o", REG)).startswith("TOOL_CALL_NON_DECLARE")
    assert T.garde_tool_call("openai/gpt-4o", REG) is None

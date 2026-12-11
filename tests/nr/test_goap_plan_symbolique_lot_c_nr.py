"""NR lot C (consigne goap_symbolique_solide.md) : but du catalogue -> moteur SYMBOLIQUE sans LLM ;
plan LLM degenere (cas reel 1988492b : 9 sous-buts, tous `blackboard_propose_fact`) -> refus PLAN_DEGENERE."""
import asyncio
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from nokido_agent.app import forge_goap as g  # noqa: E402


def _sg(nom, methode="blackboard_propose_fact"):
    return {"name": nom, "actions": [{"jsonrpc": "2.0", "method": methode, "params": {}, "id": nom}]}


PLAN_1988492B = {"goal": "Rattrapage de veille", "plan_id": "1988492b",
                 "subgoals": [_sg(n) for n in ("orchestration_initiale", "outillage_cache", "digestion", "pipeline_B")]}


def test_plan_1988492b_degenere_meme_methode():
    assert g.detecter_plan_degenere(PLAN_1988492B) == "MEME_METHODE"


def test_plan_sain_non_degenere():
    plan = {"subgoals": [_sg("lire", "query"), _sg("ecrire", "governed_edit")]}
    assert g.detecter_plan_degenere(plan) is None


def test_action_non_executable_et_sous_but_vide():
    assert g.detecter_plan_degenere({"subgoals": [_sg("a", "query"), _sg("b", "")]}) == "ACTION_NON_EXECUTABLE"
    assert g.detecter_plan_degenere({"subgoals": [_sg("a", "query"), {"name": "b", "actions": []}]}) == "SANS_EFFET"


def test_but_du_catalogue_moteur_symbolique_sans_llm():
    async def llm(*a, **kw):
        raise AssertionError("le LLM ne doit pas etre appele pour un but du catalogue")

    etat = {"veille_lancee": True, "veille_completed": True}
    res, plan_obj = asyncio.run(g.planifier("fiche_ecrite", {"etat": etat, "job_id": "wj_x"}, 2, llm_plan_fn=llm))
    assert res["moteur"] == "symbolique" and plan_obj is None
    assert res["but"] == "fiche_ecrite" and isinstance(res["plan"], list)


def test_plan_llm_degenere_refuse_nomme():
    class _Plan:
        def to_dict(self):
            return dict(PLAN_1988492B)

    async def llm(goal, context=None, ring_max=2):
        return _Plan()

    res, plan_obj = asyncio.run(g.planifier("un but libre hors catalogue", {}, 2, llm_plan_fn=llm))
    assert res["moteur"] == "llm" and res["refus"] == "PLAN_DEGENERE" and res["motif"] == "MEME_METHODE"
    assert plan_obj is None  # jamais execute

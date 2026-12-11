"""NR -- GOAP : une reponse tronquee relance en demandant un plan COURT.

Mesure 23/11 (job_fd280e0d8966) : « GOAP decomposition failed after 3 attempts : LLM not
valid JSON: Unterminated string ... (char 1477) ». Le modele etait plafonne (600 jetons
cloud, 420 local) ; les 3 tentatives rejouaient la meme demande et se coupaient au meme
endroit. Une troncature doit changer la demande : moins d'etapes, textes courts.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "app")]

goap = pytest.importorskip("app.forge_goap")

# 24/11 : l'action `read` (absente de ALLOWED_METHODS) etait ecartee en silence et laissait un sous-objectif
# VIDE accepte ; le planner le refuse desormais (test_goap_plan_sans_valeur_factice_nr) -> action ring 1 reelle.
PLAN_VALIDE = json.dumps({
    "goal": "g",
    "subgoals": [{"name": "lire", "actions": [
        {"jsonrpc": "2.0", "method": "opsec_status", "params": {}, "id": "a1"}]}],
})


def test_troncature_relance_avec_plan_court(monkeypatch):
    monkeypatch.setattr(goap, "persist_plan", lambda *a, **k: None)
    monkeypatch.setattr(goap, "_template_plan", lambda *a, **k: None)
    goap.invalidate_plan_cache()
    prompts: list[str] = []

    async def faux_llm(prompt, system):
        prompts.append(prompt)
        if len(prompts) == 1:
            return '{"goal": "g", "subgoals": [{"name": "lire", "desc": "texte coup'
        return PLAN_VALIDE

    asyncio.run(goap.decompose_goal("objectif tronque NR", {}, ring_max=1, llm_call_fn=faux_llm))
    assert len(prompts) == 2, "la troncature doit provoquer exactement une relance"
    assert "COURT" in prompts[1], "la relance apres troncature doit demander un plan court"

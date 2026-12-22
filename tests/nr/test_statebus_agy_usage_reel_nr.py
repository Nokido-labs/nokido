"""NR -- statebus AGY, lot 3 : formes RELEVEES sur une session reelle (15/12, job_a0bab894, agy hydrogen-low).

Mesure : result.usage = {input_tokens 21537, output_tokens 535, thinking_tokens 241, cache_read_tokens 17750,
total_tokens 22072} ; step_type `user_input` emis (index 0, DONE) ; init porte le modele. L'etat gardait seulement
entree/sortie (reflexion et cache perdus) et comptait `user_input` comme inconnu.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "app"))
import forge_task_executor as fte  # noqa: E402

USAGE = {"input_tokens": 21537, "output_tokens": 535, "thinking_tokens": 241, "cache_read_tokens": 17750,
         "total_tokens": 22072}
SESSION = [
    {"event": "init", "conversation_id": "c1", "model": "gemini-4-hydrogen-low"},
    {"event": "step_update", "step_update": {"conversation_id": "c1", "step_index": 0, "state": "DONE",
                                             "step_type": "user_input"}},
    {"event": "step_update", "step_update": {"step_index": 2, "state": "ACTIVE", "step_type": "tool",
                                             "tool_info": {"name": "call_mcp_tool", "parameters": {}}}},
    {"event": "result", "result": {"conversation_id": "c1", "status": "SUCCESS", "response": "ok",
                                   "duration_seconds": 5.53, "num_turns": 1, "usage": USAGE}},
]


def _flux(lignes):
    f = fte.FluxAgy("t", "gemini-4-hydrogen-low")
    evs = []
    for l in lignes:
        evs += f.consommer(json.dumps(l))
    return f, evs


def test_usage_complet_garde_reflexion_et_cache():
    f, _ = _flux(SESSION)
    tok = f.etat()["tokens"]
    assert tok == {"entree": 21537, "sortie": 535, "reflexion": 241, "cache_lu": 17750, "total": 22072}


def test_user_input_et_checkpoint_reconnus_jamais_inconnus():
    extra = [{"event": "step_update", "step_update": {"step_index": 5, "state": "DONE", "step_type": "checkpoint"}}]
    f, evs = _flux(SESSION + extra)
    assert f.etat()["inconnus"] == 0
    assert not [e for e in evs if e["type"] == "agy.inconnu"]


def test_usage_par_etape_n_ecrase_pas_le_cumul():
    etape = {"event": "step_update", "step_update": {"step_index": 3, "state": "DONE", "step_type": "agent_response",
                                                     "text_delta": "x", "usage": {"input_tokens": 9,
                                                                                  "output_tokens": 1}}}
    f, _ = _flux(SESSION + [etape])
    assert f.etat()["tokens"]["entree"] == 21537


def test_modele_lu_dans_init():
    f, evs = _flux(SESSION)
    assert f.etat()["modele_effectif"] == "gemini-4-hydrogen-low"
    assert evs[0]["modele_effectif"] == "gemini-4-hydrogen-low"


def test_type_reellement_inconnu_reste_brut():
    f, evs = _flux(SESSION + [{"event": "step_update", "step_update": {"step_type": "nouveau_type", "step_index": 9}}])
    assert f.etat()["inconnus"] == 1 and "nouveau_type" in evs[-1]["brut"]

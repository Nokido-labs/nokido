"""NR : le planificateur GOAP refuse toute valeur factice (path/to, <...>, os.system,
sous-objectif vide), genere plan_id=uuid4 en code, garantit JSON + plafond jetons,
et replie sur _template_plan ou leve un refus nomme en cas d'echec.

Rouge avant correction de app/forge_goap.py ; vert apres. Aucun appel reel.
"""
from __future__ import annotations

import asyncio
import json
import sys
import types
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_goap as goap  # noqa: E402


def _isoler(monkeypatch, *, avec_template=False):
    monkeypatch.setattr(goap, "persist_plan", lambda *a, **k: True)
    if not avec_template:
        monkeypatch.setattr(goap, "_template_plan", lambda *a, **k: None)
    goap.invalidate_plan_cache()


def _plan_json(subgoals, *, plan_id="<uuid court>"):
    return json.dumps(
        {
            "goal": "objectif test",
            "plan_id": plan_id,
            "parallel": False,
            "subgoals": subgoals,
        },
        ensure_ascii=False,
    )


def test_plan_id_toujours_uuid4_du_code(monkeypatch):
    _isoler(monkeypatch)
    brut = _plan_json(
        [
            {
                "name": "inspection_rag",
                "taille": "S",
                "actions": [
                    {
                        "jsonrpc": "2.0",
                        "method": "rag_search",
                        "params": {"query": "forge_goap"},
                        "id": "a1",
                    }
                ],
            }
        ],
        plan_id="id_factice_du_llm",
    )

    async def faux_llm(prompt, system):
        return brut

    plan = asyncio.run(
        goap.decompose_goal("analyser le bus m2m", {}, ring_max=2, llm_call_fn=faux_llm)
    )
    assert plan.plan_id != "id_factice_du_llm"
    parsed = uuid.UUID(plan.plan_id)
    assert parsed.version == 4


@pytest.mark.parametrize(
    "chemin_factice",
    [
        "path/to/module.py",
        "/path/to/repo/app.py",
        "C:\\path\\to\\file.py",
        "<file_path>",
        "<chemin>",
        "app/<…>.py",
        "<...>",
    ],
)
def test_refus_chemin_factice_et_chevrons(monkeypatch, chemin_factice):
    _isoler(monkeypatch)
    brut = _plan_json(
        [
            {
                "name": "lire_fichier",
                "actions": [
                    {
                        "jsonrpc": "2.0",
                        "method": "get_file_skeleton",
                        "params": {"file_path": chemin_factice},
                        "id": "a1",
                    }
                ],
            }
        ]
    )

    async def faux_llm(prompt, system):
        return brut

    with pytest.raises(goap.GOAPError) as exc_info:
        asyncio.run(
            goap.decompose_goal(
                "inspecter la configuration",
                {},
                ring_max=2,
                max_retries=0,
                llm_call_fn=faux_llm,
            )
        )
    assert "REFUS_" in str(exc_info.value)


def test_refus_os_system(monkeypatch):
    _isoler(monkeypatch)
    brut = _plan_json(
        [
            {
                "name": "exec_script",
                "actions": [
                    {
                        "jsonrpc": "2.0",
                        "method": "run_python",
                        "params": {"code": "import os\nos.system('echo danger')"},
                        "id": "a1",
                    }
                ],
            }
        ]
    )

    async def faux_llm(prompt, system):
        return brut

    with pytest.raises(goap.GOAPError) as exc_info:
        asyncio.run(
            goap.decompose_goal(
                "executer un controle",
                {},
                ring_max=2,
                max_retries=0,
                llm_call_fn=faux_llm,
            )
        )
    assert "os.system" in str(exc_info.value) or "REFUS_COMMANDE_INTERDITE" in str(exc_info.value)


@pytest.mark.parametrize(
    "subgoals",
    [
        [],
        [{"name": "", "actions": [{"jsonrpc": "2.0", "method": "rag_search", "params": {"query": "x"}, "id": "1"}]}],
        [{"name": "   ", "actions": [{"jsonrpc": "2.0", "method": "rag_search", "params": {"query": "x"}, "id": "1"}]}],
        [{"name": "etape_sans_action", "actions": []}],
        [
            {
                "name": "hors_ring",
                "actions": [{"jsonrpc": "2.0", "method": "bruteforce_ssh", "params": {}, "id": "1"}],
            }
        ],
    ],
)
def test_refus_sous_objectif_vide(monkeypatch, subgoals):
    _isoler(monkeypatch)
    brut = _plan_json(subgoals)

    async def faux_llm(prompt, system):
        return brut

    with pytest.raises(goap.GOAPError) as exc_info:
        asyncio.run(
            goap.decompose_goal(
                "objectif sans etapes valides",
                {},
                ring_max=2,
                max_retries=0,
                llm_call_fn=faux_llm,
            )
        )
    assert "REFUS_" in str(exc_info.value)


def test_echec_llm_repli_template_ou_refus_nomme(monkeypatch):
    _isoler(monkeypatch)

    async def llm_casse(prompt, system):
        raise RuntimeError("modele injoignable")

    # 1. Sans template applicable -> refus nomme GOAPRefusalError (sous-classe GOAPError)
    with pytest.raises(goap.GOAPRefusalError) as exc_info:
        asyncio.run(
            goap.decompose_goal(
                "objectif ouvert impossible sans modele",
                {},
                ring_max=2,
                max_retries=0,
                llm_call_fn=llm_casse,
            )
        )
    assert exc_info.value.code.startswith("REFUS_")

    # 2. Template applicable en repli apres echec LLM -> plan template + uuid4 + repli DIT
    goap.invalidate_plan_cache()
    appels_tpl = {"n": 0}

    def tpl_au_deuxieme_appel(goal, ring_max):
        appels_tpl["n"] += 1
        if appels_tpl["n"] == 1:
            return None
        sg = goap.SubGoal(
            name="code_analysis",
            actions=[
                {
                    "jsonrpc": "2.0",
                    "method": "get_file_skeleton",
                    "params": {"file_path": "app/forge_goap.py"},
                    "id": "t1",
                }
            ],
        )
        return goap.PlanTree(goal=goal, plan_id=str(uuid.uuid4()), subgoals=[sg], ring_max=ring_max)

    monkeypatch.setattr(goap, "_template_plan", tpl_au_deuxieme_appel)
    plan_repli = asyncio.run(
        goap.decompose_goal(
            "squelette de app/forge_goap.py",
            {},
            ring_max=2,
            max_retries=0,
            llm_call_fn=llm_casse,
        )
    )
    assert appels_tpl["n"] == 2
    assert uuid.UUID(plan_repli.plan_id).version == 4
    assert plan_repli.repli and "_template_plan" in plan_repli.repli


def test_plafond_jetons_suffisant_et_sortie_json_ollama(monkeypatch):
    _isoler(monkeypatch)
    monkeypatch.setenv("LAFORGE_PLANNER_MODEL", "laforge-qwen:latest")
    monkeypatch.delenv("LAFORGE_PLANNER_MAX_TOKENS", raising=False)
    appels_post = []

    fake_requests = types.SimpleNamespace(
        get=lambda url, timeout=3.0: types.SimpleNamespace(
            status_code=200,
            json=lambda: {"models": [{"name": "laforge-qwen:latest"}]},
        ),
        post=lambda url, json=None, timeout=90: (
            appels_post.append(json),
            types.SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "message": {
                        "content": _plan_json(
                            [
                                {
                                    "name": "inspection",
                                    "taille": "S",
                                    "actions": [
                                        {
                                            "jsonrpc": "2.0",
                                            "method": "rag_search",
                                            "params": {"query": "goap"},
                                            "id": "a1",
                                        }
                                    ],
                                }
                            ]
                        )
                    }
                },
            ),
        )[1],
    )
    monkeypatch.setitem(sys.modules, "requests", fake_requests)

    plan = asyncio.run(goap.decompose_goal("verifier le bus de messages", {}, ring_max=2))
    assert len(appels_post) == 1
    payload = appels_post[0]
    assert payload["format"] == "json"
    assert payload["options"]["num_predict"] >= 1500
    assert uuid.UUID(plan.plan_id).version == 4

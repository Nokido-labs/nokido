"""NR : fidelite du modele demande (jamais de bascule silencieuse vers gemini-3.5-flash-lite),
repli dit et borne au catalogue reel, et resolution (executant, modele, effort) par sous-objectif
via forge_palier_effort.resoudre.

Rouge avant correction de app/forge_goap.py ; vert apres. Aucun appel modele reel.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_goap as goap  # noqa: E402
import forge_palier_effort as palier_mod  # noqa: E402
import forge_task_executor as exec_mod  # noqa: E402


def _plan_multi_json():
    return json.dumps(
        {
            "goal": "analyser et refactorer le module cible",
            "plan_id": "factice",
            "parallel": False,
            "subgoals": [
                {
                    "name": "lire_squelette",
                    "taille": "S",
                    "actions": [
                        {
                            "jsonrpc": "2.0",
                            "method": "get_file_skeleton",
                            "params": {"file_path": "app/forge_goap.py"},
                            "id": "a1",
                        }
                    ],
                },
                {
                    "name": "refactor_architecture_complet",
                    "taille": "L",
                    "actions": [
                        {
                            "jsonrpc": "2.0",
                            "method": "run_python",
                            "params": {"code": "print('plan')"},
                            "id": "a2",
                        },
                        {
                            "jsonrpc": "2.0",
                            "method": "rag_search",
                            "params": {"query": "architecture"},
                            "id": "a3",
                        },
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def _patch_router(monkeypatch, fake_cls):
    for mod_name in ("app.forge_llm_router", "nokido_agent.app.forge_llm_router"):
        try:
            __import__(mod_name)
        except ImportError:
            continue
        mod = sys.modules.get(mod_name)
        if mod is not None:
            monkeypatch.setattr(mod, "LLMRouter", fake_cls)


def _isoler(monkeypatch):
    monkeypatch.setattr(goap, "persist_plan", lambda *a, **k: True)
    monkeypatch.setattr(goap, "_template_plan", lambda *a, **k: None)
    monkeypatch.delenv("LAFORGE_PLANNER_MODEL", raising=False)
    monkeypatch.delenv("LAFORGE_PLANNER_LOCAL_ONLY", raising=False)
    goap.invalidate_plan_cache()


def test_modele_demande_egal_modele_appele_sans_gemini_fantome(monkeypatch):
    _isoler(monkeypatch)
    modeles_appeles_ollama = []
    appels_router = []

    fake_requests = types.SimpleNamespace(
        get=lambda url, timeout=3.0: types.SimpleNamespace(
            status_code=200,
            json=lambda: {"models": [{"name": "laforge-qwen:latest"}]},
        ),
        post=lambda url, json=None, timeout=90: (
            modeles_appeles_ollama.append(json.get("model")),
            types.SimpleNamespace(
                status_code=200,
                json=lambda: {"message": {"content": _plan_multi_json()}},
            ),
        )[1],
    )
    monkeypatch.setitem(sys.modules, "requests", fake_requests)

    class RouterInterdit:
        def __init__(self):
            self._slots = {}

        def call_cascade(self, *a, **kw):
            appels_router.append((a, kw))
            raise AssertionError("LLMRouter ne doit pas remplacer laforge-qwen:latest disponible")

    _patch_router(monkeypatch, RouterInterdit)

    plan = asyncio.run(goap.decompose_goal("planifier une tache ouverte", {}, ring_max=2))
    assert modeles_appeles_ollama == ["laforge-qwen:latest"]
    assert appels_router == []
    assert plan.modele_demande == "laforge-qwen:latest"
    assert plan.modele_appele == "laforge-qwen:latest"
    assert plan.repli is None


def test_repli_dit_et_jamais_vers_modele_absent_du_catalogue_reel(monkeypatch, caplog):
    _isoler(monkeypatch)
    # laforge-qwen:latest absent du catalogue Ollama local -> repli declenche
    monkeypatch.setattr(goap, "_catalogue_ollama", lambda *a, **k: ["qwen2.5-coder:7b"])
    monkeypatch.setattr(goap, "_catalogue_cloud_reel", lambda: ["gemini-2.5-flash-lite"])

    appels_slots = []

    class FakeSlot:
        def __init__(self, models):
            self.config = {"models": list(models)}

    class FakeRouterValide:
        def __init__(self):
            self._slots = {
                "gemini_pro": FakeSlot(["gemini/gemini-3.5-flash-lite"]),
                "groq_llama": FakeSlot(["groq/llama-3.3-70b-versatile"]),
            }

        def call_cascade(self, prompt, **kwargs):
            # Le slot gemini_pro (gemini-3.5-flash-lite, hors catalogue) doit etre retire avant l'appel
            assert "gemini_pro" not in self._slots
            appels_slots.append(list(self._slots.keys()))
            return {
                "ok": True,
                "text": _plan_multi_json(),
                "provider": "groq_llama",
                "model": "groq/llama-3.3-70b-versatile",
                "requested_model": "groq/llama-3.3-70b-versatile",
            }

    _patch_router(monkeypatch, FakeRouterValide)

    with caplog.at_level(logging.WARNING):
        plan = asyncio.run(goap.decompose_goal("planifier avec repli catalogue", {}, ring_max=2))

    assert appels_slots == [["groq_llama"]]
    assert plan.modele_demande == "laforge-qwen:latest"
    assert plan.modele_appele == "groq/llama-3.3-70b-versatile"
    assert plan.repli is not None and "laforge-qwen:latest" in plan.repli
    assert "groq/llama-3.3-70b-versatile" in plan.repli
    assert any("repli" in rec.getMessage() for rec in caplog.records)

    # Si le routeur repond malgre tout avec gemini-3.5-flash-lite -> REFUS nomme
    goap.invalidate_plan_cache()

    class FakeRouterFantome:
        def __init__(self):
            self._slots = {}

        def call_cascade(self, prompt, **kwargs):
            return {
                "ok": True,
                "text": _plan_multi_json(),
                "provider": "gemini_pro",
                "model": "gemini/gemini-3.5-flash-lite",
                "requested_model": "gemini/gemini-3.5-flash-lite",
            }

    _patch_router(monkeypatch, FakeRouterFantome)
    with pytest.raises(goap.GOAPRefusalError) as exc_info:
        asyncio.run(goap.decompose_goal("planifier avec repli fantome", {}, ring_max=2, max_retries=0))
    assert "REFUS_REPLI_HORS_CATALOGUE" in str(exc_info.value)


def test_chaque_sous_objectif_porte_executant_modele_effort_via_resoudre(monkeypatch, tmp_path):
    _isoler(monkeypatch)
    monkeypatch.setattr(exec_mod, "surface_est_indisponible", lambda *a, **k: None)

    census_vierge = tmp_path / "census_absent.json"
    appels_resoudre = []
    orig_resoudre = palier_mod.resoudre

    def spy_resoudre(surface, taille="M", effort=None, escalade=None, census=None, maintenant=None):
        res = orig_resoudre(surface, taille=taille, effort=effort, escalade=escalade, census=census, maintenant=maintenant)
        appels_resoudre.append((surface, taille, res["modele"], res["effort"]))
        return res

    monkeypatch.setattr(palier_mod, "resoudre", spy_resoudre)

    async def faux_llm(prompt, system):
        return _plan_multi_json()

    plan = asyncio.run(
        goap.decompose_goal(
            "analyser et refactorer le module",
            context={"census": str(census_vierge)},
            ring_max=2,
            llm_call_fn=faux_llm,
        )
    )
    assert len(plan.subgoals) == 2
    assert len(appels_resoudre) >= 2

    sg_s, sg_l = plan.subgoals
    # S -> local gratuit (OPENCODE / qwen2.5-coder:7b), effort bas/sans drapeau
    assert sg_s.executant == "OPENCODE"
    assert sg_s.modele == palier_mod.TABLE["opencode"]["S"][0]
    assert sg_s.effort is None

    # L -> fort + haut (ANTIGRAVITY, modele L de la table, effort high)
    assert sg_l.executant == "ANTIGRAVITY"
    assert sg_l.modele == palier_mod.TABLE["agy"]["L"][0]
    assert sg_l.effort == "high"

    d = plan.to_dict()
    for sg_dict in d["subgoals"]:
        assert sg_dict.get("executant")
        assert "modele" in sg_dict
        assert "effort" in sg_dict


def test_codex_et_claude_oauth_en_dernier_recours_et_takehome_antigravity_prioritaire(monkeypatch, tmp_path):
    _isoler(monkeypatch)
    census_vierge = tmp_path / "census_absent.json"

    # 1. Primaires indisponibles -> dernier recours CODEX / CLAUDE_HEADLESS_OAUTH
    indispo = {"OPENCODE", "ANTIGRAVITY", "VIBE", "CLAUDE_HEADLESS"}
    monkeypatch.setattr(
        exec_mod,
        "surface_est_indisponible",
        lambda agent, *a, **k: ("indispo" if str(agent).upper() in indispo else None),
    )

    async def faux_llm(prompt, system):
        return _plan_multi_json()

    plan_secours = asyncio.run(
        goap.decompose_goal(
            "planifier en mode degrade",
            context={"census": str(census_vierge)},
            ring_max=2,
            llm_call_fn=faux_llm,
        )
    )
    for sg in plan_secours.subgoals:
        assert sg.executant in ("CODEX", "CLAUDE_HEADLESS_OAUTH")

    # 2. Take-home -> ANTIGRAVITY en tete (meme pour S et L) quand il est disponible
    goap.invalidate_plan_cache()
    monkeypatch.setattr(exec_mod, "surface_est_indisponible", lambda *a, **k: None)

    plan_th = asyncio.run(
        goap.decompose_goal(
            "optimiser kernel_v2.py pour le take-home",
            context={"census": str(census_vierge)},
            ring_max=2,
            llm_call_fn=faux_llm,
        )
    )
    assert all(sg.executant == "ANTIGRAVITY" for sg in plan_th.subgoals)
    assert plan_th.subgoals[1].modele == palier_mod.TABLE["agy"]["L"][0]
    assert plan_th.subgoals[1].effort == "high"

    # 3. ANTIGRAVITY indisponible sur take-home -> REPLI sur les candidats de la taille (owner 24/11 : le take-home
    #    n'est jamais publie mais n'est PAS prive ; tous les executants peuvent y travailler, AGY en tete).
    goap.invalidate_plan_cache()
    monkeypatch.setattr(
        exec_mod,
        "surface_est_indisponible",
        lambda agent, *a, **k: ("epuise" if str(agent).upper() == "ANTIGRAVITY" else None),
    )
    plan_repli = asyncio.run(
        goap.decompose_goal(
            "optimiser kernel_v2.py pour le take-home",
            context={"census": str(census_vierge)},
            ring_max=2,
            max_retries=0,
            llm_call_fn=faux_llm,
        )
    )
    assert plan_repli.subgoals
    assert all(sg.executant and sg.executant != "ANTIGRAVITY" for sg in plan_repli.subgoals)

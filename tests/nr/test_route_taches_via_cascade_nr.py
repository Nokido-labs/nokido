"""NR B90-1 etape 3 (16/12) : route_taches delegue a LLMRouter.call_cascade."""
from __future__ import annotations

import asyncio

from nokido_agent.app import forge_llm_router as lr


def test_tache_critique_famille_non_capable_jamais_forcee_nr(monkeypatch):
    """Revue 16/12 (B90-1 etape 3) : une tache CRITIQUE (forge_route_solver) avec provider=groq ne doit jamais
    partir en call_cascade force sur un slot groq : call_cascade ne connait pas le meme vocabulaire de
    criticite (use_case), la garde anti-Goodhart de route_taches doit choisir une famille capable."""
    from nokido_agent.tools.forge_route_solver import CRITICAL_TASKS, critical_capable_providers

    tache = sorted(CRITICAL_TASKS)[0]
    capables = set(critical_capable_providers())
    appels = []

    def fake_call_cascade(self, **kwargs):
        appels.append(kwargs)
        return {"ok": True, "text": "ok", "provider": kwargs.get("forced_provider") or "gemini_flash",
                "elapsed_ms": 1.0, "attempts": []}

    monkeypatch.setattr(lr.LLMRouter, "call_cascade", fake_call_cascade)
    res = asyncio.run(lr.route_taches(tache, {"prompt": "Audite ce code.", "provider": "groq"}))
    slots_capables = {s for f in capables for s in lr._FAMILLE_VERS_SLOTS.get(f, [])}
    for a in appels:
        assert a["forced_provider"] not in lr._FAMILLE_VERS_SLOTS["groq"], a
        assert a["forced_provider"] in slots_capables, (a, capables)
    if res.get("ok"):
        assert res["selected_provider"] not in lr._FAMILLE_VERS_SLOTS["groq"]


def test_tache_non_critique_groq_delegue_a_call_cascade(monkeypatch):
    appels = []

    def fake_call_cascade(self, **kwargs):
        appels.append(kwargs)
        return {
            "ok": True,
            "text": "resume ok",
            "provider": kwargs.get("forced_provider") or "groq_fast",
            "model": "llama-3.1-8b-instant",
            "elapsed_ms": 12.0,
            "attempts": [],
        }

    monkeypatch.setattr(lr.LLMRouter, "call_cascade", fake_call_cascade)
    res = asyncio.run(
        lr.route_taches("summarize_short", {"prompt": "Resume ce texte.", "provider": "groq"})
    )
    assert res["ok"] is True
    assert res["selected_provider"] in lr._FAMILLE_VERS_SLOTS["groq"]
    assert len(appels) == 1
    assert appels[0]["forced_provider"] == lr._FAMILLE_VERS_SLOTS["groq"][0]


def test_py_compile_reste_servi_par_chemin_local_sans_call_cascade(monkeypatch):
    appels_cascade = []

    def fake_call_cascade(self, **kwargs):
        appels_cascade.append(kwargs)
        return {"ok": True, "provider": "groq_fast", "attempts": []}

    async def fake_local(task_type, payload):
        return {"ok": True, "task_type": task_type, "local": True}

    monkeypatch.setattr(lr.LLMRouter, "call_cascade", fake_call_cascade)
    monkeypatch.setattr(lr, "_local", fake_local)

    res = asyncio.run(lr.route_taches("py_compile", {"prompt": "print(1)"}))
    assert res["ok"] is True
    assert res["local"] is True
    assert appels_cascade == []


def test_tache_critique_force_local_refuse_sans_call_cascade(monkeypatch):
    appels_cascade = []

    def fake_call_cascade(self, **kwargs):
        appels_cascade.append(kwargs)
        return {"ok": True, "provider": "ollama_local", "attempts": []}

    monkeypatch.setattr(lr.LLMRouter, "call_cascade", fake_call_cascade)

    res = asyncio.run(
        lr.route_taches("security_audit", {"prompt": "Audit critique", "force_local": True})
    )
    assert res["ok"] is False
    assert appels_cascade == []


def test_echec_total_cascade_retourne_tried_non_vide(monkeypatch):
    def fake_call_cascade(self, **kwargs):
        return {
            "ok": False,
            "error": "tous les slots ont echoue",
            "attempts": [("groq_fast", "429"), ("gemini_flash", "timeout")],
        }

    monkeypatch.setattr(lr.LLMRouter, "call_cascade", fake_call_cascade)

    res = asyncio.run(
        lr.route_taches("summarize_short", {"prompt": "Resume ce texte.", "provider": "groq"})
    )
    assert res["ok"] is False
    assert res.get("tried")
    assert "groq_fast" in res["tried"]


def test_famille_perplexity_disponible_appelle_ask_sans_call_cascade(monkeypatch):
    from nokido_agent.app import forge_agent_proxy as ap

    appels_ask = []
    appels_cascade = []

    async def fake_ask(**kwargs):
        appels_ask.append(kwargs)
        return {"ok": True, "text": "reponse web", "latency_ms": 10.0}

    def fake_call_cascade(self, **kwargs):
        appels_cascade.append(kwargs)
        return {"ok": True, "provider": "groq_fast", "attempts": []}

    monkeypatch.setattr(lr, "status", lambda: {"perplexity": {"available": True}})
    monkeypatch.setattr(ap, "ask", fake_ask)
    monkeypatch.setattr(lr.LLMRouter, "call_cascade", fake_call_cascade)

    res = asyncio.run(
        lr.route_taches("summarize_short", {"prompt": "Cherche X", "provider": "perplexity"})
    )
    assert res["ok"] is True
    assert res["selected_provider"] == "perplexity"
    assert len(appels_ask) == 1
    assert appels_ask[0]["provider_name"] == "perplexity"
    assert appels_cascade == []


def test_famille_perplexity_en_echec_delegue_call_cascade_sans_forced_provider(monkeypatch):
    from nokido_agent.app import forge_agent_proxy as ap

    appels_cascade = []

    async def fake_ask(**kwargs):
        return {"ok": False, "error": "perplexity indisponible"}

    def fake_call_cascade(self, **kwargs):
        appels_cascade.append(kwargs)
        return {"ok": False, "error": "cascade epuisee", "attempts": [("groq_fast", "429")]}

    monkeypatch.setattr(lr, "status", lambda: {"perplexity": {"available": True}})
    monkeypatch.setattr(ap, "ask", fake_ask)
    monkeypatch.setattr(lr.LLMRouter, "call_cascade", fake_call_cascade)

    res = asyncio.run(
        lr.route_taches("summarize_short", {"prompt": "Cherche X", "provider": "perplexity"})
    )
    assert res["ok"] is False
    assert len(appels_cascade) == 1
    assert "forced_provider" not in appels_cascade[0]
    assert "perplexity" in res["tried"]


def test_tache_critique_famille_sans_slot_non_capable_jamais_ask(monkeypatch):
    from nokido_agent.app import forge_agent_proxy as ap
    from nokido_agent.tools.forge_route_solver import CRITICAL_TASKS

    tache = sorted(CRITICAL_TASKS)[0]
    appels_ask = []
    appels_cascade = []

    async def fake_ask(**kwargs):
        appels_ask.append(kwargs)
        return {"ok": True, "text": "ok"}

    def fake_call_cascade(self, **kwargs):
        appels_cascade.append(kwargs)
        return {"ok": True, "provider": "claude_sonnet", "attempts": []}

    monkeypatch.setattr(lr, "status", lambda: {"perplexity": {"available": True}})
    monkeypatch.setattr(ap, "ask", fake_ask)
    monkeypatch.setattr(lr.LLMRouter, "call_cascade", fake_call_cascade)

    res = asyncio.run(
        lr.route_taches(tache, {"prompt": "Audite ce code.", "provider": "perplexity"})
    )
    assert res["ok"] is True
    assert appels_ask == []
    assert len(appels_cascade) == 1

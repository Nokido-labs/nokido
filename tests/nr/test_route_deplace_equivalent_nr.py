"""NR B90-1 lot 2 étape 2 : route() et _local() déplacés dans forge_llm_router.

Vérifie :
1. forge_task_router.route is forge_llm_router.route_taches et _local idem.
2. Équivalence de comportement sur la cascade, sans réseau (monkeypatch status et forge_agent_proxy.ask) :
   - provider forcé servi en premier ;
   - force_local ne garde que llamacpp/ollama/local ;
   - tâche critique (security_audit) + force_local -> {"ok": False} refus anti-Goodhart ;
   - tâche critique -> seuls gemini/claude tentés ;
   - payload sans prompt -> "payload.prompt requis" ;
   - cascade épuisée -> champs error, task_type, tried ;
   - succès -> selected_provider et task_type posés.
"""

from __future__ import annotations

import asyncio

import pytest

from nokido_agent.app import forge_agent_proxy
from nokido_agent.app import forge_llm_router as LR
from nokido_agent.app import forge_llm_router_dt as DT
from nokido_agent.app import forge_task_router as TR

_TOUS = {
    p: {"available": True}
    for p in ("groq", "ollama", "llamacpp", "gemini", "claude", "deepseek")
}


def _bancs(monkeypatch: pytest.MonkeyPatch, essais: list[str], *, succeed_on: set[str] | None = None):
    monkeypatch.setattr(LR, "status", lambda: _TOUS)
    monkeypatch.setattr(DT, "route_with_dt", lambda t, p, fallback_fn=None: ("", 0.0, "static"))

    async def faux_ask(provider_name, message, rag_context=False, max_tokens=500):
        essais.append(provider_name)
        if succeed_on and provider_name in succeed_on:
            return {"ok": True, "reply": f"ok:{provider_name}", "latency_ms": 12}
        return {"ok": False, "error": f"refus:{provider_name}"}

    monkeypatch.setattr(forge_agent_proxy, "ask", faux_ask)


def test_forge_task_router_reexporte_route_et_local() -> None:
    assert TR.route is LR.route_taches
    assert TR._local is LR._local


def test_payload_sans_prompt_retourne_erreur(monkeypatch: pytest.MonkeyPatch) -> None:
    essais: list[str] = []
    _bancs(monkeypatch, essais)
    res = asyncio.run(LR.route_taches("chat", {}))
    assert res == {"ok": False, "error": "payload.prompt requis"}
    assert essais == []


def test_provider_force_servi_en_premier(monkeypatch: pytest.MonkeyPatch) -> None:
    essais: list[str] = []
    _bancs(monkeypatch, essais, succeed_on={"ollama"})
    res = asyncio.run(LR.route_taches("chat", {"prompt": "bonjour", "provider": "ollama"}))
    assert res.get("ok") is True
    assert res.get("selected_provider") == "ollama"
    assert res.get("task_type") == "chat"
    assert essais == ["ollama"]


def test_force_local_ne_garde_que_locaux(monkeypatch: pytest.MonkeyPatch) -> None:
    essais: list[str] = []
    _bancs(monkeypatch, essais)
    res = asyncio.run(LR.route_taches("chat", {"prompt": "bonjour", "force_local": True}))
    assert res.get("ok") is False
    assert essais and set(essais) <= {"llamacpp", "ollama", "local"}, essais
    assert "groq" not in essais and "gemini" not in essais and "claude" not in essais


def test_tache_critique_force_local_refus_anti_goodhart(monkeypatch: pytest.MonkeyPatch) -> None:
    essais: list[str] = []
    _bancs(monkeypatch, essais)
    res = asyncio.run(LR.route_taches("security_audit", {"prompt": "audite", "force_local": True}))
    assert res.get("ok") is False
    assert "critique" in str(res.get("error", ""))
    assert essais == []


def test_tache_critique_seuls_gemini_claude_tentes(monkeypatch: pytest.MonkeyPatch) -> None:
    essais: list[str] = []
    _bancs(monkeypatch, essais)
    res = asyncio.run(LR.route_taches("security_audit", {"prompt": "audite", "provider": "groq"}))
    assert res.get("ok") is False
    assert essais and set(essais) <= {"gemini", "claude"}, essais


def test_cascade_epuisee_retourne_error_task_type_tried(monkeypatch: pytest.MonkeyPatch) -> None:
    essais: list[str] = []
    _bancs(monkeypatch, essais)
    res = asyncio.run(LR.route_taches("chat", {"prompt": "bonjour"}))
    assert res.get("ok") is False
    assert "error" in res and "cascade épuisée" in res["error"]
    assert res.get("task_type") == "chat"
    assert isinstance(res.get("tried"), list) and len(res["tried"]) > 0


def test_succes_pose_selected_provider_et_task_type(monkeypatch: pytest.MonkeyPatch) -> None:
    essais: list[str] = []
    _bancs(monkeypatch, essais, succeed_on={"groq"})
    res = asyncio.run(LR.route_taches("chat", {"prompt": "bonjour"}))
    assert res.get("ok") is True
    assert res.get("selected_provider") == "groq"
    assert res.get("task_type") == "chat"

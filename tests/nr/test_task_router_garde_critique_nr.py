"""B90-1 lot 2 etape 2 : la cascade de forge_task_router.route (appelee par l'outil route_task du hub, forge_mcp_registry
handle_route_task) ne sort jamais de l'allowlist critique. Avant : DT garde (276f78822), puis cascade ROUTING ->
llamacpp/ollama/groq -> une tache critique dont gemini et claude echouaient finissait sur un modele non qualifie ;
`provider` force et `force_local` passaient aussi."""
import asyncio

from nokido_agent.app import forge_agent_proxy, forge_llm_router as lr, forge_llm_router_dt, forge_task_router as tr

_TOUS = {p: {"available": True} for p in ("groq", "ollama", "llamacpp", "gemini", "claude", "deepseek")}


def _bancs(monkeypatch, essais):
    monkeypatch.setattr(lr, "status", lambda: _TOUS)
    monkeypatch.setattr(forge_llm_router_dt, "route_with_dt", lambda t, p, fallback_fn=None: ("groq", 0.9, "dt"))

    async def faux_ask(provider_name, message, rag_context=False, max_tokens=500):
        essais.append(provider_name)
        return {"ok": False, "error": "refus"}
    monkeypatch.setattr(forge_agent_proxy, "ask", faux_ask)


def test_cascade_critique_reste_dans_l_allowlist(monkeypatch):
    essais = []
    _bancs(monkeypatch, essais)
    asyncio.run(tr.route("critical_code", {"prompt": "corrige", "provider": "groq"}))
    assert essais and set(essais) <= {"gemini", "claude"}, essais


def test_force_local_refuse_pour_une_tache_critique(monkeypatch):
    essais = []
    _bancs(monkeypatch, essais)
    res = asyncio.run(tr.route("security_audit", {"prompt": "audite", "force_local": True}))
    assert res.get("ok") is False and "critique" in str(res.get("error")), res
    assert essais == []


def test_tache_non_critique_garde_sa_cascade(monkeypatch):
    essais = []
    _bancs(monkeypatch, essais)
    asyncio.run(tr.route("chat", {"prompt": "bonjour"}))
    assert "groq" in essais, essais

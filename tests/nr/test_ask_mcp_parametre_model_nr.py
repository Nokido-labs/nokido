from __future__ import annotations

import asyncio
import json
from pathlib import Path

from nokido_agent.app.forge_mcp_registry import ToolRegistry


def _racine_repo() -> Path:
    return Path(__file__).resolve().parents[2]


def test_ask_schema_contient_model():
    reg = ToolRegistry(_racine_repo())
    tools = reg.get_tool_list(ring=0, agent="test")
    ask_tool = next((t for t in tools if t.get("name") == "ask"), None)
    assert ask_tool is not None
    props = ask_tool["inputSchema"]["properties"]
    assert "model" in props
    assert props["model"]["type"] == "string"
    assert "model" not in ask_tool["inputSchema"].get("required", [])


def test_ask_handler_transmet_model(monkeypatch):
    import nokido_agent.app.forge_agent_proxy as proxy

    captured = []

    async def _fake_ask(provider, message, **kwargs):
        captured.append({"provider": provider, "message": message, "kwargs": kwargs})
        return {"ok": True, "model": kwargs.get("model", "default-model"), "response": "pong"}

    monkeypatch.setattr(proxy, "ask", _fake_ask)
    reg = ToolRegistry(_racine_repo())
    raw = asyncio.run(
        reg.handle_ask_agent(
            {"provider": "mammouth", "message": "ping", "model": "gpt-4o-mini"},
            agent="test",
            ring=0,
        )
    )
    res = json.loads(raw)
    assert res["ok"] is True
    assert res["model"] == "gpt-4o-mini"
    assert len(captured) == 1
    assert captured[0]["kwargs"].get("model") == "gpt-4o-mini"


def test_ask_handler_sans_model_utilise_defaut(monkeypatch):
    import nokido_agent.app.forge_agent_proxy as proxy

    captured = []

    async def _fake_ask(provider, message, **kwargs):
        captured.append({"provider": provider, "message": message, "kwargs": kwargs})
        return {"ok": True, "model": kwargs.get("model", "default-model"), "response": "pong"}

    monkeypatch.setattr(proxy, "ask", _fake_ask)
    reg = ToolRegistry(_racine_repo())
    raw = asyncio.run(
        reg.handle_ask_agent(
            {"provider": "mammouth", "message": "ping"},
            agent="test",
            ring=0,
        )
    )
    res = json.loads(raw)
    assert res["ok"] is True
    assert res["model"] == "default-model"
    assert len(captured) == 1
    assert "model" not in captured[0]["kwargs"]

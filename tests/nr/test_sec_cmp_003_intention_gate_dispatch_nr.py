"""NR SEC-CMP-003 : garde d'intention au dispatch (ToolRegistry.dispatch).

Les cas 2 (refus explicite) et 4 (fail-closed sur exception en mode error)
sont attendus ROUGES tant que `gate_tool_call` n'est pas cable dans
`ToolRegistry.dispatch`.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from nokido_agent.app import forge_intention_gate
from nokido_agent.app import forge_mcp_registry as reg_mod
from nokido_agent.app import forge_tool_scope


def _make_registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> reg_mod.ToolRegistry:
    monkeypatch.setattr(reg_mod, "evaluate_intent", lambda *_a, **_k: {"status": "safe"})
    monkeypatch.setattr(
        "nokido_agent.app.forge_corrigibility.corrigibility_gate",
        lambda *_a, **_k: (True, ""),
    )
    monkeypatch.setenv("NOKIDO_MOTIVATION_RESULTATS", str(tmp_path / "motivation.jsonl"))

    obj = reg_mod.ToolRegistry.__new__(reg_mod.ToolRegistry)
    obj.root = tmp_path
    obj.db_path = tmp_path / "tools.db"
    obj._unicode_meta_clean = set()
    return obj


@pytest.fixture
def dummy_handler_mock(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock_handler = AsyncMock(return_value="ok_dummy")
    # dispatch resout `handle_<nom>` (app/forge_mcp_registry.py:2366) : `_tool_introspect` n'etait jamais appele.
    monkeypatch.setattr(reg_mod.ToolRegistry, "handle_introspect", mock_handler, raising=False)
    if hasattr(reg_mod, "_TOOL_HANDLERS") and isinstance(reg_mod._TOOL_HANDLERS, dict):
        monkeypatch.setitem(reg_mod._TOOL_HANDLERS, "introspect", mock_handler)
    return mock_handler


def test_sec_cmp_003_negatif_in_scope_appelle_handler(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dummy_handler_mock: AsyncMock,
) -> None:
    r = _make_registry(tmp_path, monkeypatch)
    monkeypatch.setattr(
        forge_intention_gate,
        "gate_tool_call",
        lambda *_a, **_k: (True, "in_scope"),
    )

    res = asyncio.run(r.dispatch("introspect", {"action": "status"}, agent="CLAUDE", ring=1))

    assert dummy_handler_mock.await_count >= 1
    assert not str(res).startswith("SECURITY:")


def test_sec_cmp_003_positif_hors_scope_refuse_sans_appeler_handler(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dummy_handler_mock: AsyncMock,
) -> None:
    r = _make_registry(tmp_path, monkeypatch)
    monkeypatch.setattr(
        forge_intention_gate,
        "gate_tool_call",
        lambda *_a, **_k: (False, "hors scope"),
    )

    res = asyncio.run(r.dispatch("introspect", {"action": "status"}, agent="CLAUDE", ring=1))

    # Revue 18/12 : le garde est DEJA cable (app/forge_mcp_registry.py:2186-2191) ; refus = dict intention_drift.
    assert isinstance(res, dict) and res.get("error") == "intention_drift"
    assert dummy_handler_mock.await_count == 0


def test_sec_cmp_003_mode_warn_reel_ne_bloque_pas(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dummy_handler_mock: AsyncMock,
) -> None:
    r = _make_registry(tmp_path, monkeypatch)
    monkeypatch.setenv("LAFORGE_INTENTION_GATE_MODE", "warn")
    monkeypatch.setattr(forge_tool_scope, "active_tools_for", lambda *_a, **_k: {"autre"})
    # check_scope_drift deballe (active_tools, source) : un set nu levait et masquait le cas en fail-open.
    monkeypatch.setattr(forge_tool_scope, "expected_scope_for", lambda *_a, **_k: ({"autre"}, "declared"))

    res = asyncio.run(r.dispatch("introspect", {"action": "status"}, agent="CLAUDE", ring=1))

    assert dummy_handler_mock.await_count >= 1
    assert not str(res).startswith("SECURITY:")


def test_sec_cmp_003_mode_error_exception_garde_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dummy_handler_mock: AsyncMock,
) -> None:
    r = _make_registry(tmp_path, monkeypatch)
    monkeypatch.setenv("LAFORGE_INTENTION_GATE_MODE", "error")

    def _boom(*_a, **_k):
        raise RuntimeError("boom intention gate")

    monkeypatch.setattr(forge_intention_gate, "gate_tool_call", _boom)

    res = asyncio.run(r.dispatch("introspect", {"action": "status"}, agent="CLAUDE", ring=1))

    assert isinstance(res, dict) and res.get("error") == "intention_gate_indisponible"
    assert dummy_handler_mock.await_count == 0

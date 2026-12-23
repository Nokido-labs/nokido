"""NR B90-1 lot 3 : migration des 5 appelants de forge_frugal_cascade vers forge_llm_router.router_call."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))


APPELANTS = [
    ROOT / "app" / "forge_edge_fleet.py",
    ROOT / "app" / "forge_lats_general.py",
    ROOT / "app" / "forge_swe_ast_whole_func.py",
    ROOT / "app" / "forge_watch_agent.py",
    ROOT / "app" / "web_hub" / "ui_generate.py",
]


def _imports_frugal_cascade(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if "forge_frugal_cascade" in alias.name:
                    return True
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if "forge_frugal_cascade" in mod:
                return True
    return False


@pytest.mark.parametrize("path", APPELANTS, ids=lambda p: p.name)
def test_appelant_n_importe_plus_frugal_cascade(path: Path) -> None:
    assert not _imports_frugal_cascade(path), f"{path.name} importe encore forge_frugal_cascade"


def test_edge_fleet_dispatch_request_router_call(monkeypatch: pytest.MonkeyPatch) -> None:
    from nokido_agent.app import forge_edge_fleet, forge_llm_router

    monkeypatch.setattr(forge_edge_fleet, "pick_best_edge", lambda uc: None)
    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="general", max_tokens=600, **kw: {
            "ok": True,
            "text": "edge-ok",
            "provider": "p",
            "attempts": [],
        },
    )
    res = forge_edge_fleet.dispatch_request("hello", use_case="general", max_tokens=100)
    assert res.get("response") == "edge-ok"

    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="general", max_tokens=600, **kw: {
            "ok": False,
            "text": "",
            "attempts": [("s", "e")],
        },
    )
    res_fail = forge_edge_fleet.dispatch_request("hello", use_case="general", max_tokens=100)
    assert (res_fail.get("response") or "") == ""


def test_lats_general_router_call(monkeypatch: pytest.MonkeyPatch) -> None:
    from nokido_agent.app import forge_lats_general, forge_llm_router

    # _llm_rollout
    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="reasoning", max_tokens=800, **kw: {
            "ok": True,
            "text": '{"candidates": [{"action": "a1", "rationale": "r1"}]}',
            "provider": "p",
            "attempts": [],
        },
    )
    assert forge_lats_general._llm_rollout("prob", []) == [{"action": "a1", "rationale": "r1"}]

    # _llm_evaluate
    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="reasoning", max_tokens=300, **kw: {
            "ok": True,
            "text": '{"score": 0.9, "rationale": "good", "terminal": true}',
            "provider": "p",
            "attempts": [],
        },
    )
    assert forge_lats_general._llm_evaluate("prob", ["step1"]) == (0.9, "good", True)

    # _reflect_and_backtrack
    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="reasoning", max_tokens=400, **kw: {
            "ok": True,
            "text": "try B",
            "provider": "p",
            "attempts": [],
        },
    )
    assert forge_lats_general._reflect_and_backtrack("prob", [["a"]]) == "try B"

    # Echec
    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="reasoning", max_tokens=400, **kw: {
            "ok": False,
            "text": "",
            "attempts": [("s", "e")],
        },
    )
    assert forge_lats_general._llm_rollout("prob", []) == []
    assert forge_lats_general._llm_evaluate("prob", ["step1"]) == (0.5, "parse fail", False)
    assert forge_lats_general._reflect_and_backtrack("prob", [["a"]]) == ""


def test_swe_ast_whole_func_router_call(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from nokido_agent.app import forge_llm_router, forge_swe_ast_whole_func

    target = tmp_path / "sample.py"
    target.write_text("def foo():\n    return 0\n", encoding="utf-8")

    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="code", max_tokens=2000, **kw: {
            "ok": True,
            "text": "```python\ndef foo():\n    return 1\n```",
            "provider": "p",
            "attempts": [],
        },
    )
    res = forge_swe_ast_whole_func.generate_function_replacement(target, "foo", "fix")
    assert res["ast_valid"] is True
    assert res["new_source"] == "def foo():\n    return 1"

    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="code", max_tokens=2000, **kw: {
            "ok": False,
            "text": "",
            "attempts": [("s", "e")],
        },
    )
    res_fail = forge_swe_ast_whole_func.generate_function_replacement(target, "foo", "fix")
    assert res_fail["ast_valid"] is False
    assert res_fail["new_source"] == ""


def test_watch_agent_llm_local_router_call(monkeypatch: pytest.MonkeyPatch) -> None:
    from nokido_agent.app import forge_llm_router, forge_watch_agent

    monkeypatch.setenv("LAFORGE_USE_FRUGAL", "1")
    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="general", max_tokens=600, **kw: {
            "ok": True,
            "text": "watch-ok",
            "provider": "p",
            "attempts": [],
        },
    )
    assert forge_watch_agent._llm_local("hello") == "watch-ok"

    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="general", max_tokens=600, **kw: {
            "ok": False,
            "text": "",
            "attempts": [("s", "e")],
        },
    )
    # Fallback legacy chain sans reseau : on coupe urllib.request.urlopen et get_secret
    monkeypatch.setattr(forge_watch_agent.urllib.request, "urlopen", lambda *a, **kw: (_ for _ in ()).throw(OSError("offline")))
    assert forge_watch_agent._llm_local("hello") == "ERR:no_llm"


def test_ui_generate_router_call(monkeypatch: pytest.MonkeyPatch) -> None:
    from nokido_agent.app import forge_llm_router
    from nokido_agent.app.web_hub import ui_generate

    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="general", max_tokens=2000, **kw: {
            "ok": True,
            "text": "```html\n<div>ok</div>\n```",
            "provider": "p",
            "attempts": [],
        },
    )
    res = ui_generate.generate_ui("widget test")
    assert "<div>ok</div>" in res.get("html", "")

    monkeypatch.setattr(
        forge_llm_router,
        "router_call",
        lambda prompt, use_case="general", max_tokens=2000, **kw: {
            "ok": False,
            "text": "",
            "attempts": [("s", "e")],
        },
    )
    res_fail = ui_generate.generate_ui("widget test")
    assert res_fail.get("html") == ""
    assert res_fail.get("tiers_tried") == ["s"]
    assert res_fail.get("echecs") == {"s": "e"}
    assert "error" in res_fail

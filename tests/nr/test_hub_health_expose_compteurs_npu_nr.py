"""NR : `/health` du hub expose `npu_counters` (compteurs de demande NPU du PROCESSUS du hub).

Les compteurs vivent dans le processus du hub ; aucun autre processus ne peut les lire.
Le handler est extrait par AST et execute avec un `forge_health` factice : pas de hub demarre.
"""

from __future__ import annotations

import ast
import asyncio
import json
import sys
import textwrap
import types
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent.parent
HUB = RACINE / "tools" / "nokido_hub.py"


def _handler_health():
    src = HUB.read_text(encoding="utf-8", errors="replace")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.AsyncFunctionDef) and n.name == "health":
            code = textwrap.dedent(ast.get_source_segment(src, n))
            break
    else:
        raise AssertionError("handler health absent")

    class _Rep:
        def __init__(self, corps):
            self.corps = corps

    ns = {"JSONResponse": _Rep, "_dt": datetime, "time": __import__("time")}
    exec(code, ns)
    return ns["health"]


def _stub_forge_health(monkeypatch, fn):
    fh = types.ModuleType("nokido_agent.app.forge_health")
    fh._npu_counters = fn
    app = types.ModuleType("nokido_agent.app")
    app.forge_health = fh
    pkg = types.ModuleType("nokido_agent")
    pkg.app = app
    monkeypatch.setitem(sys.modules, "nokido_agent", pkg)
    monkeypatch.setitem(sys.modules, "nokido_agent.app", app)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_health", fh)


def test_health_rend_npu_counters_avec_process_started_at(monkeypatch):
    bloc = {"process_started_at": "2026-11-22T10:00:00", "embed": {}, "risk": {}, "rag": {}}
    _stub_forge_health(monkeypatch, lambda: bloc)
    corps = asyncio.run(_handler_health()(None)).corps
    assert corps["status"] == "ok"
    assert corps["npu_counters"]["process_started_at"] == "2026-11-22T10:00:00"
    json.dumps(corps)


def test_exception_dans_npu_counters_ne_casse_pas_health(monkeypatch):
    def boom():
        raise RuntimeError("compteur casse")

    _stub_forge_health(monkeypatch, boom)
    corps = asyncio.run(_handler_health()(None)).corps
    assert corps["status"] == "ok"
    assert corps["npu_counters"]["etat"] == "ILLISIBLE"
    assert "compteur casse" in corps["npu_counters"]["motif"]

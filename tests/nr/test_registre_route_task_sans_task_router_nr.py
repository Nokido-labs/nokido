"""NR B90-1 lot 2 etape 2 (16/12, derogation owner) : route_task du hub appelle forge_llm_router.route_taches.

`route()` a ete DEPLACEE dans forge_llm_router (98453857f, choix owner « deplacer route() ») ; forge_task_router ne
fait plus que re-exporter. Le registre (appelant prod principal) ne doit plus dependre du module deprecie.
"""
from __future__ import annotations

import ast
from pathlib import Path

_REGISTRE = Path(__file__).resolve().parents[2] / "app" / "forge_mcp_registry.py"


def _handle_route_task() -> ast.AST:
    arbre = ast.parse(_REGISTRE.read_text(encoding="utf-8"))
    for n in ast.walk(arbre):
        if isinstance(n, ast.AsyncFunctionDef) and n.name == "handle_route_task":
            return n
    raise AssertionError("handle_route_task introuvable")


def _imports(fn):
    return [(n.module, a.name, a.asname) for n in ast.walk(fn) if isinstance(n, ast.ImportFrom) for a in n.names]


def test_handle_route_task_ne_depend_plus_de_forge_task_router():
    assert not [i for i in _imports(_handle_route_task()) if i[0] and i[0].endswith("forge_task_router")]


def test_handle_route_task_importe_route_taches_de_forge_llm_router():
    assert ("nokido_agent.app.forge_llm_router", "route_taches", "route") in _imports(_handle_route_task())

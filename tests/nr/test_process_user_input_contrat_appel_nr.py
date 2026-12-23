"""NR 19/12 : contrat d'appel Orchestrator.process_user_input -> forge_handlers.process_user_input.

Trouve par ruff F821 en mode isole (warnings_strict) : forge_handlers lisait `agents`, `_push_context`,
`_execute_routing_plan`, `_enrich_rag` comme des GLOBAUX inexistants, tandis que forge_core_models les passait en
arguments nommes que la signature ne declarait pas, et oubliait `user_input` / `raw_input`. Chaque appel levait
TypeError (puis NameError).
"""
from __future__ import annotations

import ast
import inspect
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _appel_delegue():
    arbre = ast.parse((RACINE / "app" / "forge_core_models.py").read_text(encoding="utf-8"))
    for fn in ast.walk(arbre):
        if isinstance(fn, ast.AsyncFunctionDef) and fn.name == "process_user_input":
            for n in ast.walk(fn):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_fh":
                    return n
    raise AssertionError("delegation _fh introuvable dans forge_core_models.process_user_input")


def test_l_appel_se_lie_a_la_signature_reelle():
    from nokido_agent.app import forge_handlers

    appel = _appel_delegue()
    positionnels = [object() for _ in appel.args]
    nommes = {k.arg: object() for k in appel.keywords if k.arg}
    lie = inspect.signature(forge_handlers.process_user_input).bind(*positionnels, **nommes)
    assert "user_input" in lie.arguments, "user_input n'est pas transmis"
    assert {"agents", "_push_context", "_execute_routing_plan", "_enrich_rag"} <= set(lie.arguments)


def test_raw_input_transmis():
    noms = {k.arg for k in _appel_delegue().keywords}
    assert "raw_input" in noms or len(_appel_delegue().args) >= 3

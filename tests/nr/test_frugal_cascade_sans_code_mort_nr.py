"""NR : app/forge_frugal_cascade.py ne contient plus de code mort apres le fail-closed.

Verifie par AST :
1. `cascade` ne contient plus de boucle `for` apres le bloc `try/except`.
2. Les symboles morts `_call_llm`, `_ask_self_confidence`, `CASCADE_BY_USE_CASE` ne sont plus definis.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "app" / "forge_frugal_cascade.py"


def _parse_target() -> ast.Module:
    return ast.parse(TARGET.read_text(encoding="utf-8"), filename=str(TARGET))


def test_cascade_sans_boucle_for_apres_try_except() -> None:
    tree = _parse_target()
    cascade_fn = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "cascade"
        ),
        None,
    )
    assert cascade_fn is not None, "Fonction `cascade` introuvable"

    try_indices = [
        idx for idx, stmt in enumerate(cascade_fn.body) if isinstance(stmt, ast.Try)
    ]
    assert try_indices, "Aucun bloc try/except trouve dans `cascade`"
    last_try_idx = max(try_indices)

    for_after_try = [
        stmt
        for stmt in cascade_fn.body[last_try_idx + 1 :]
        if isinstance(stmt, ast.For)
    ]
    assert not for_after_try, (
        "Boucle `for` morte toujours presente apres le bloc try/except dans `cascade`"
    )


def test_symboles_morts_supprimes() -> None:
    tree = _parse_target()
    defined_funcs = {
        node.name for node in tree.body if isinstance(node, ast.FunctionDef)
    }
    defined_assigns = {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }

    for dead_fn in ("_call_llm", "_ask_self_confidence"):
        assert dead_fn not in defined_funcs, f"Fonction morte `{dead_fn}` encore definie"

    assert "CASCADE_BY_USE_CASE" not in defined_assigns, (
        "Constante morte `CASCADE_BY_USE_CASE` encore definie"
    )

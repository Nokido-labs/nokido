"""NR B90-1 lot 2 etape 3 (16/12) : forge_task_router deprecie, plus aucun appelant de production.

Etapes 1-2 (197701726, e7c623395, 98453857f, cbe42dee0) : tout le routage vit dans forge_llm_router ;
forge_task_router ne fait que re-exporter pour les tests d'appui. Un nouvel import prod rouvrirait le doublon.
"""
from __future__ import annotations

import ast
from pathlib import Path

_RACINE = Path(__file__).resolve().parents[2]


import pytest  # noqa: E402

# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _importe_task_router(chemin: Path) -> bool:
    try:
        arbre = ast.parse(chemin.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return False
    for n in ast.walk(arbre):
        if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[-1] == "forge_task_router":
            return True
        if isinstance(n, ast.ImportFrom) and any(a.name == "forge_task_router" for a in n.names):
            return True
        if isinstance(n, ast.Import) and any(a.name.split(".")[-1] == "forge_task_router" for a in n.names):
            return True
    return False


def test_aucun_module_de_production_n_importe_forge_task_router():
    fautifs = [str(p.relative_to(_RACINE)) for d in ("app", "tools") for p in (_RACINE / d).rglob("*.py")
               if p.name != "forge_task_router.py" and _importe_task_router(p)]
    assert fautifs == []


def test_module_se_declare_deprecie():
    from nokido_agent.app import forge_task_router

    assert getattr(forge_task_router, "__deprecated__", "").startswith("forge_llm_router")

"""Budget interne d'un test : le plus grand `timeout=N` litteral de son corps (AST).

Pre-vol job_78cd46c44b2d : un test qui accorde 120 s a son sous-processus, sous --timeout=30 global,
a fait tuer TOUTE la session pytest (pytest-timeout, methode thread, Windows). Le budget declare par
l'auteur du test fait loi : la conftest NR ajoute timeout(budget + marge) quand aucun marqueur ne couvre.
Famille mesuree le 14/11 : 26 tests (job_2a2b1fac6fbf). Source illisible -> None (jamais un faux budget).
"""
from __future__ import annotations

import ast
import inspect
import textwrap

TIMEOUT_GLOBAL_S = 30
MARGE_S = 30


def budget_interne(fonction) -> float | None:
    """Plus grand `timeout=` litteral (int/float) des appels du corps ; None si illisible ou absent."""
    try:
        arbre = ast.parse(textwrap.dedent(inspect.getsource(fonction)))
    except (OSError, TypeError, SyntaxError, IndentationError):
        return None
    return budget_du_noeud(arbre)


def budget_du_noeud(arbre) -> float | None:
    """Meme regle que budget_interne, sur un noeud AST deja lu (le cliquet des sous-processus la partage)."""
    valeurs = [kw.value.value for noeud in ast.walk(arbre) if isinstance(noeud, ast.Call)
               for kw in noeud.keywords
               if kw.arg == "timeout" and isinstance(kw.value, ast.Constant)
               and isinstance(kw.value.value, (int, float)) and not isinstance(kw.value.value, bool)]
    return max(valeurs) if valeurs else None


def timeout_requis(fonction, global_s: float = TIMEOUT_GLOBAL_S, marge_s: float = MARGE_S) -> int | None:
    """Timeout pytest a poser si le budget interne depasse le global ; None sinon."""
    budget = budget_interne(fonction)
    if budget is None or budget <= global_s:
        return None
    return int(budget + marge_s)

"""NR B90-1 etape 2 (16/12) : fournisseur prefere dans LLMRouter.call_cascade.

Reprise de la livraison AGY b22520aac (code juste, NR rejete : il simulait `router.is_dead_end` et `_call_slot`,
qui n'existent pas -- call_cascade appelle litellm directement). Le forcage vit dans un helper PUR
`_appliquer_force`, teste directement ; l'ordre d'application (APRES le filtrage critique) est verifie sur
l'AST de call_cascade : l'invariant critique prime toujours sur le forcage.
"""
from __future__ import annotations

import ast
import inspect
import textwrap

from nokido_agent.app import forge_llm_router as lr


def test_slot_force_passe_en_tete():
    assert lr._appliquer_force(["a", "b", "c"], "b") == ["b", "a", "c"]


def test_sans_forcage_ordre_inchange():
    assert lr._appliquer_force(["a", "b", "c"], "") == ["a", "b", "c"]


def test_slot_absent_de_la_chaine_ignore():
    # un slot exclu (par le filtrage critique, le quota...) ne rentre jamais par le forcage
    assert lr._appliquer_force(["gemini_pro"], "slot_non_critique") == ["gemini_pro"]


def _appels(fonction):
    arbre = ast.parse(textwrap.dedent(inspect.getsource(fonction)))
    return [(n.lineno, n.func.id) for n in ast.walk(arbre)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]


def test_call_cascade_force_apres_le_filtrage_critique():
    appels = _appels(lr.LLMRouter.call_cascade)
    critique = [l for l, nom in appels if nom == "_chaine_critique"]
    force = [l for l, nom in appels if nom == "_appliquer_force"]
    assert critique and force, "call_cascade doit appeler _chaine_critique puis _appliquer_force"
    assert min(force) > max(critique)


def test_call_cascade_accepte_forced_provider_par_defaut_vide():
    p = inspect.signature(lr.LLMRouter.call_cascade).parameters["forced_provider"]
    assert p.default == ""

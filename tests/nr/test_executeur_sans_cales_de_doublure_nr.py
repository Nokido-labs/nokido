"""NR 28/11 : le code de production de l'executeur ne s'adapte JAMAIS aux doublures de test.

Le correctif refile c06833805 (quota AGY par modele) etait arrive avec deux cales : `_modele_cible_agy_table` reecrivait
`globals()["surface_est_indisponible"]` quand une doublure a 1 argument etait posee, et `_est_candidat_eligible` lisait
la signature de `_candidat_eligible` par `inspect` pour choisir l'appel. Retirees par 30bf0e44f (doublures des NR
adaptees). Ce NR echoue si l'une revient : ce sont les tests qui suivent la signature de production, pas l'inverse.
"""
from __future__ import annotations

import ast
from pathlib import Path

EXECUTEUR = Path(__file__).resolve().parents[2] / "tools" / "forge_task_executor.py"


def _arbre():
    return ast.parse(EXECUTEUR.read_text(encoding="utf-8"))


def _reecritures_globals(arbre) -> list:
    """`globals()[...] = ...` DANS une fonction (reecriture a l'execution). Les alias poses une fois au chargement du
    module (boucle de niveau module, l.~2314 : `_reveiller_enfants_*`) ne s'adaptent a aucune doublure : hors champ."""
    fautes = []
    for f in ast.walk(arbre):
        if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for n in ast.walk(f):
            if isinstance(n, ast.Assign):
                for cible in n.targets:
                    if (isinstance(cible, ast.Subscript) and isinstance(cible.value, ast.Call)
                            and getattr(cible.value.func, "id", "") == "globals"):
                        fautes.append(n.lineno)
    return sorted(set(fautes))


def test_aucune_reecriture_de_globals_dans_l_executeur():
    """`globals()[...] = ...` : une fonction du module remplacee a l'execution (cale de doublure)."""
    fautes = _reecritures_globals(_arbre())
    assert not fautes, "reecriture de globals() dans forge_task_executor.py, lignes %s" % fautes


def test_aucune_introspection_de_signature_pour_choisir_l_appel():
    """`inspect.signature(...)` sur une fonction du module pour s'adapter a une doublure."""
    fautes = []
    for n in ast.walk(_arbre()):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "signature"
                and getattr(n.func.value, "id", "") == "inspect"):
            nom = getattr(n.args[0], "id", "") if n.args else ""
            if nom in ("_candidat_eligible", "surface_est_indisponible", "fn_indispo"):
                fautes.append((n.lineno, nom))
    assert not fautes, "inspect.signature sur une fonction de l'executeur : %s" % fautes


def test_controle_negatif_le_detecteur_voit_une_cale():
    """Le detecteur n'est pas aveugle : une cale ecrite en clair est trouvee."""
    src = ('def cale(fn):\n    globals()["surface_est_indisponible"] = fn\n'
           'for _a in ("x",):\n    globals()[_a] = cale\n')
    assert _reecritures_globals(ast.parse(src)) == [2]   # la cale en fonction est vue ; l'alias de module ne l'est pas

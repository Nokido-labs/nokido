"""NR famille « execution planifiee hors bac » (Semgrep nokido-subprocess-shell-true, 19/12 ; suite d'EXG-C15).

forge_trajectory.dispatch_intent n'a ni ring ni identite d'appelant, et execute_plan sans dispatch_fn y mene (code
PLANIFIE PAR UN MODELE). Les dispatchers d'execution de app/forge_dispatchers.py doivent donc tourner dans le bac :
  - aucun asyncio.create_subprocess_shell, aucun subprocess(..., shell=True) dans le module ;
  - _run_python ET _run_shell appellent spawn_as_sandbox(online=False, user=compte_code_non_fiable(...)).
Positif : le code vivant. Negatif : l'ancienne forme de _run_shell (create_subprocess_shell) est detectee.
"""
from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CIBLE = REPO / "tools" / ".." / "app" / "forge_dispatchers.py"
EXECUTEURS = ("_run_python", "_run_shell")


def _fonctions(arbre):
    return {n.name: n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def execs_shell(arbre) -> list[str]:
    v = []
    for n in ast.walk(arbre):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        nom = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        if nom == "create_subprocess_shell":
            v.append("create_subprocess_shell l.%d" % n.lineno)
        for kw in n.keywords:
            if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                v.append("shell=True l.%d" % n.lineno)
    return v


def passe_par_le_bac(fn) -> bool:
    for n in ast.walk(fn):
        if not isinstance(n, ast.Call):
            continue
        # asyncio.to_thread(spawn_as_sandbox, ..., online=False, user=compte_code_non_fiable(...))
        args = [a for a in n.args if isinstance(a, ast.Name)]
        if not any(a.id == "spawn_as_sandbox" for a in args):
            continue
        kws = {k.arg: k.value for k in n.keywords}
        online_faux = isinstance(kws.get("online"), ast.Constant) and kws["online"].value is False
        u = kws.get("user")
        compte = isinstance(u, ast.Call) and getattr(u.func, "id", "") == "compte_code_non_fiable"
        if online_faux and compte:
            return True
    return False


def test_aucune_execution_shell_hors_bac_dans_les_dispatchers():
    arbre = ast.parse(CIBLE.resolve().read_text(encoding="utf-8"))
    assert execs_shell(arbre) == [], execs_shell(arbre)


def test_executeurs_passent_par_le_bac_hors_ligne():
    fns = _fonctions(ast.parse(CIBLE.resolve().read_text(encoding="utf-8")))
    for nom in EXECUTEURS:
        assert nom in fns, "dispatcher %s introuvable : le cliquet doit suivre son nouveau nom" % nom
        assert passe_par_le_bac(fns[nom]), "%s n'appelle plus spawn_as_sandbox(online=False, compte non fiable)" % nom


def test_detecteur_mord_sur_l_ancienne_forme():
    ancien = '''
import asyncio
async def _run_shell(params):
    code = params.get("code", "")
    proc = await asyncio.create_subprocess_shell(code, stdout=asyncio.subprocess.PIPE)
    return await proc.communicate()
'''
    arbre = ast.parse(ancien)
    assert execs_shell(arbre) and not passe_par_le_bac(_fonctions(arbre)["_run_shell"])

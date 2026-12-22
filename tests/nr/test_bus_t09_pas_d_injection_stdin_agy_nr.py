"""NR BUS-T09 (MATRICE_BUS_CORPS_2026-12-16, MUST NOT) : jamais d'injection dans le stdin d'un CLI tiers en cours
de generation. Les enrichissements (NEED_GROUND, LEDGER_ENRICH) partent au TOUR SUIVANT, dans une nouvelle consigne.

Contrat verifie sur le code vivant (`tools/forge_task_executor.py::_executer_agy_flux`) :
  - aucun appel de lancement (Popen/run) ne passe `stdin=PIPE` (seule voie qui ouvre un canal d'ecriture) ;
  - aucun usage de l'attribut `.stdin` (write, flush, communicate(input=...)) ni de `communicate`.
Positif : la fonction reelle ne viole rien. Negatif : une variante qui pipe stdin et y ecrit est detectee.
"""
from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CIBLE = REPO / "tools" / "forge_task_executor.py"
FONCTION = "_executer_agy_flux"


def _fonction(source: str, nom: str) -> ast.FunctionDef:
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.FunctionDef) and n.name == nom:
            return n
    raise AssertionError("fonction %s introuvable : le cliquet BUS-T09 doit suivre son nouveau nom" % nom)


def violations_stdin(fn: ast.FunctionDef) -> list[str]:
    """Liste des chemins d'injection stdin trouves dans le corps de `fn` (vide = contrat tenu)."""
    v: list[str] = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            for kw in n.keywords:
                if kw.arg == "stdin":
                    val = kw.value
                    nom = val.attr if isinstance(val, ast.Attribute) else getattr(val, "id", "")
                    if nom == "PIPE":
                        v.append("stdin=PIPE l.%d" % n.lineno)
                if kw.arg == "input":
                    v.append("input= l.%d" % n.lineno)
            f = n.func
            if isinstance(f, ast.Attribute) and f.attr == "communicate":
                v.append("communicate() l.%d" % n.lineno)
        if isinstance(n, ast.Attribute) and n.attr == "stdin":
            v.append(".stdin l.%d" % n.lineno)
    return v


def test_executeur_agy_n_injecte_rien_dans_stdin():
    fn = _fonction(CIBLE.read_text(encoding="utf-8"), FONCTION)
    assert violations_stdin(fn) == [], "BUS-T09 viole : %s" % violations_stdin(fn)


def test_detecteur_mord_sur_une_injection_pendant_generation():
    fautif = '''
def _executer_agy_flux(cmd):
    import subprocess as _sub
    proc = _sub.Popen(cmd, stdin=_sub.PIPE, stdout=_sub.PIPE, text=True)
    for ligne in proc.stdout:
        proc.stdin.write("NEED_GROUND\\n")
    proc.communicate(input="x")
'''
    v = violations_stdin(_fonction(fautif, FONCTION))
    assert any(x.startswith("stdin=PIPE") for x in v)
    assert any(x.startswith(".stdin") for x in v)
    assert any(x.startswith("communicate") for x in v)

# -*- coding: utf-8 -*-
"""NR cliquet : aucune JSONResponse/HTMLResponse en statut < 400 ne porte le message d'une exception.

CodeQL py/stack-trace-exposure (public, 19/12). Les reponses >= 400 JSON du portail passent par RedactionMiddleware
(99222b5b7) ; une reponse 200 ou HTML n'y passe pas : le message (chemins, requetes, details) partait tel quel, et
dans un fragment HTML il ouvrait en plus une injection. EN_ATTENTE = sites des CRITICAL_FILE, a corriger sur
derogation owner ; la liste ne peut que decroitre.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOMS_EXC = {"e", "exc", "err", "ex", "error", "_e", "_exc"}
EN_ATTENTE: dict[str, int] = {}  # app.py et nokido_hub.py corriges sur derogation owner du 19/12 07 h 05


def _porte_exception(n: ast.AST) -> bool:
    for x in ast.walk(n):
        if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id in ("str", "repr") and x.args \
                and isinstance(x.args[0], ast.Name) and x.args[0].id in NOMS_EXC:
            return True
        if isinstance(x, ast.FormattedValue) and isinstance(x.value, ast.Name) and x.value.id in NOMS_EXC:
            return True
    return False


def _sites(src: str) -> list[int]:
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("JSONResponse", "HTMLResponse") \
                and n.args and _porte_exception(n.args[0]):
            code = next((k.value for k in n.keywords if k.arg == "status_code"), None)
            if code is None or (isinstance(code, ast.Constant) and isinstance(code.value, int) and code.value < 400):
                out.append(n.lineno)
    return out


def test_detecteur():
    assert _sites("def f():\n    try:\n        pass\n    except Exception as e:\n        return JSONResponse({'error': str(e)})\n")
    assert _sites("def f(e):\n    return HTMLResponse(f'<div>{e}</div>')\n")
    assert not _sites("def f(e):\n    return JSONResponse({'error': str(e)}, status_code=500)\n")
    assert not _sites("def f(e):\n    return JSONResponse({'error': type(e).__name__})\n")


def test_aucune_reponse_ok_ne_porte_le_message_d_exception():
    trouve: dict[str, int] = {}
    for base in ("app", "tools"):
        for p in (ROOT / base).rglob("*.py"):
            try:
                src = p.read_text(encoding="utf-8", errors="replace")
                if "Response(" not in src:
                    continue
                n = len(_sites(src))
            except (SyntaxError, ValueError):
                continue
            if n:
                trouve[p.relative_to(ROOT).as_posix()] = n
    hors_liste = {f: n for f, n in trouve.items() if n > EN_ATTENTE.get(f, 0)}
    assert hors_liste == {}, hors_liste
    resorbes = {f: n for f, n in EN_ATTENTE.items() if trouve.get(f, 0) < n}
    assert resorbes == {}, "sites corriges : baisser EN_ATTENTE %r" % resorbes

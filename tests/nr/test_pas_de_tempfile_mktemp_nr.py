"""NR famille « fichier temporaire non sur » (CodeQL py/insecure-temporary-file, 19/12).

tempfile.mktemp() rend un NOM sans creer le fichier : entre le choix du nom et l'ouverture, un autre process peut
le creer (lien symbolique, fichier piege) -- course TOCTOU. Remplacer par mkstemp / NamedTemporaryFile(delete=False)
/ TemporaryDirectory. Exempt : tmp_path_factory.mktemp de pytest (cree un DOSSIER unique, sur).
Positif : aucun appel dans app/, tools/, tests/. Negatif : le detecteur mord sur les formes connues.
"""
from __future__ import annotations

import ast
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RACINES = ("app", "tools", "tests")
EXCLUS = {"__pycache__", "legacy_archive", "node_modules", ".venv"}


def appels_mktemp(arbre) -> list[int]:
    alias = {"tempfile"}
    directs = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            alias |= {a.asname or a.name for a in n.names if a.name == "tempfile"}
        elif isinstance(n, ast.ImportFrom) and n.module == "tempfile":
            directs |= {a.asname or a.name for a in n.names if a.name == "mktemp"}
    lignes = []
    for n in ast.walk(arbre):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if isinstance(f, ast.Attribute) and f.attr == "mktemp" and isinstance(f.value, ast.Name) and f.value.id in alias:
            lignes.append(n.lineno)
        elif isinstance(f, ast.Name) and f.id in directs:
            lignes.append(n.lineno)
    return lignes


def _fichiers():
    for r in RACINES:
        for racine, dossiers, noms in os.walk(REPO / r):
            dossiers[:] = [d for d in dossiers if d not in EXCLUS and not d.startswith(".")]
            for nom in noms:
                if nom.endswith(".py"):
                    yield Path(racine) / nom


def test_aucun_tempfile_mktemp():
    violations = []
    for p in _fichiers():
        texte = p.read_text(encoding="utf-8", errors="replace")
        # 20/12 (garde-pure : timeout 120 s sous charge, 38 s seul) : un appel mktemp exige le mot dans le texte ;
        # l'AST n'est construit que pour ces fichiers. Meme verdict, sans parser tout le depot.
        if "mktemp" not in texte:
            continue
        try:
            arbre = ast.parse(texte)
        except SyntaxError:
            continue
        violations += ["%s:%d" % (p.relative_to(REPO).as_posix(), l) for l in appels_mktemp(arbre)]
    assert violations == [], violations


def test_detecteur_mord_et_epargne_pytest():
    assert appels_mktemp(ast.parse("import tempfile\nx = tempfile.mktemp()\n")) == [2]
    assert appels_mktemp(ast.parse("import tempfile as _tmp\nx = _tmp.mktemp(suffix='.py')\n")) == [2]
    assert appels_mktemp(ast.parse("from tempfile import mktemp\nx = mktemp()\n")) == [2]
    assert appels_mktemp(ast.parse("def t(tmp_path_factory):\n    return tmp_path_factory.mktemp('d')\n")) == []
    assert appels_mktemp(ast.parse("import tempfile\nfd, p = tempfile.mkstemp()\n")) == []

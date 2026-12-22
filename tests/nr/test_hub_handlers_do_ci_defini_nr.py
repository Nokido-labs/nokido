"""NR 19/12 : `ci run` de forge_hub_handlers appelait `do_ci()` sans la definir (NameError a chaque appel).

Trouve par ruff F821 en mode isole (warnings_strict, OpenSSF) : le fichier est dans les exclusions de `ruff.toml`, donc
le lint du depot ne le voyait pas. La fermeture vit dans forge_handler_ci.py ; la copie d'ici n'avait qu'un commentaire.
"""
from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "app" / "forge_hub_handlers.py"


def _fonctions_qui_lancent_do_ci(arbre):
    for f in ast.walk(arbre):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            appels = [n for n in ast.walk(f) if isinstance(n, ast.Call)
                      and isinstance(n.func, ast.Name) and n.func.id == "do_ci"]
            if appels and f.name != "do_ci":
                yield f


def test_chaque_appel_de_do_ci_a_sa_definition_dans_la_meme_fonction():
    arbre = ast.parse(SRC.read_text(encoding="utf-8"))
    lanceurs = list(_fonctions_qui_lancent_do_ci(arbre))
    assert lanceurs, "plus aucun appel de do_ci : adapter le test"
    for f in lanceurs:
        definis = {n.name for n in ast.walk(f) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        assert "do_ci" in definis, f"{f.name} appelle do_ci() sans la definir (NameError)"

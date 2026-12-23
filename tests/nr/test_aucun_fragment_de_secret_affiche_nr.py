# -*- coding: utf-8 -*-
"""NR cliquet : aucun print/log n'affiche un MORCEAU de secret (tranche [:N] / [-N:] d'un nom de secret).

Owner 16/10 : « booleens seulement, pas meme une empreinte ». CodeQL py/clear-text-logging-sensitive-data (public,
19/12) : forge_env_crypt affichait val[:4]...val[-4:] de chaque secret, forge_provider_catalogue._suffixe les 4
derniers caracteres de chaque cle. La sortie atterrit en terminal, historique du shell et transcript d'agent.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOM_SECRET = re.compile(r"^(val|valeur|value|secret|secrets?_\w*|token|jeton|cle|api_?key|password|mot_de_passe|"
                        r"bearer|cred\w*|\w*_(token|secret|key|cle|jeton))$", re.I)
APPELS = {"print", "debug", "info", "warning", "error", "critical", "exception", "write"}


import pytest  # noqa: E402

# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _tranches_de_secret(noeud: ast.AST) -> list[str]:
    out = []
    for x in ast.walk(noeud):
        if (isinstance(x, ast.Subscript) and isinstance(x.slice, ast.Slice) and isinstance(x.value, ast.Name)
                and NOM_SECRET.match(x.value.id)):
            out.append(ast.unparse(x))
    return out


def fautes_dans(source: str) -> list[tuple[int, str]]:
    """Exception NOMINATIVE : `# fragment-ok: <raison>` sur la ligne (raison obligatoire)."""
    lignes = source.splitlines()

    def _excuse(n: int) -> bool:
        return 0 < n <= len(lignes) and re.search(r"#\s*fragment-ok:\s*\S", lignes[n - 1]) is not None

    return [f for f in _fautes_brutes(source) if not _excuse(f[0])]


def _fautes_brutes(source: str) -> list[tuple[int, str]]:
    fautes = []
    arbre = ast.parse(source)
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call):
            f = n.func
            nom = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if nom in APPELS:
                for a in list(n.args) + [k.value for k in n.keywords]:
                    fautes += [(n.lineno, t) for t in _tranches_de_secret(a)]
        if isinstance(n, ast.FunctionDef) and n.name in ("_suffixe", "_masque_secret_affiche"):
            for r in ast.walk(n):
                if isinstance(r, ast.Return) and r.value is not None:
                    fautes += [(r.lineno, t) for t in _tranches_de_secret(r.value)]
    return fautes


def test_detecteur_voit_le_trou_et_le_correctif():
    assert fautes_dans('print(f"{key} = {val[:4]}...{val[-4:]}")\n')
    assert fautes_dans('def _suffixe(cle):\n    return f"...{cle[-4:]}"\n')
    assert not fautes_dans('print(f"{key} = present" if val else "vide")\nprint(task_id[:24])\n')
    assert not fautes_dans('print(val[:4])  # fragment-ok: liste de noms\n')
    assert fautes_dans('print(val[:4])  # fragment-ok:\n'), "une exception sans raison ne vaut rien"


def test_aucun_fragment_de_secret_dans_app_et_tools():
    toutes = []
    for base in ("app", "tools"):
        for p in (ROOT / base).rglob("*.py"):
            try:
                src = p.read_text(encoding="utf-8", errors="replace")
                toutes += ["%s:%d %s" % (p.relative_to(ROOT).as_posix(), l, t) for l, t in fautes_dans(src)]
            except (OSError, SyntaxError, ValueError):
                continue
    assert toutes == [], toutes

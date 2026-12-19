# -*- coding: utf-8 -*-
r"""NR : les deux regex signalees py/redos par CodeQL (public, 19/12) ne reculent plus exponentiellement.

forge_watch_agent : chaines JS `(['"`])(?:\\.|(?!\1).)*\1` (antislash pris par les deux branches) sur des lignes
crawlees, donc hostiles. forge_git_gate._est_git_commit : `-C\s+(...|\S+)` (\S+ recouvrait les formes citees).
Chaque motif est relu dans le SOURCE (pas recopie ici) et lance dans un sous-processus borne : un retour
exponentiel = delai depasse = echec, sans bloquer la suite.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _motifs_apres_marqueur(rel: str) -> list[str]:
    lignes = (ROOT / rel).read_text(encoding="utf-8").splitlines()
    i = next(k for k, l in enumerate(lignes) if "ReDoS (CodeQL py/redos" in l)
    j = next(k for k in range(i + 1, len(lignes)) if not lignes[k].lstrip().startswith("#"))
    noeud = ast.parse(lignes[j].strip())
    return [n.value for n in ast.walk(noeud) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and "(?:" in n.value]


def _borne(motif: str, texte: str, delai: float = 5.0) -> bool:
    code = "import re,sys; re.search(sys.argv[1], sys.argv[2])"
    try:
        subprocess.run([sys.executable, "-c", code, motif, texte], timeout=delai, check=True)
        return True
    except subprocess.TimeoutExpired:
        return False


def test_chaines_js_lineaires_et_justes():
    (motif,) = _motifs_apres_marqueur("app/forge_watch_agent.py")
    assert _borne(motif, "'" + "\\" * 60 + "x")
    import re
    assert re.sub(motif, "''", "a = 'x\\'y' + \"b\" // c") == "a = '' + '' // c"


def test_git_commit_lineaire_et_juste():
    (motif,) = _motifs_apres_marqueur("tools/forge_git_gate.py")
    assert _borne(motif, "git" + ' -C "a"' * 40 + " x")
    sys.path.insert(0, str(ROOT / "tools"))
    import forge_git_gate as gg
    assert gg._est_git_commit('git -c safe.directory=* -C "C:/a b" commit -m x')
    assert gg._est_git_commit("git -C repo commit")
    assert not gg._est_git_commit('git -C "a b" status && echo commit')

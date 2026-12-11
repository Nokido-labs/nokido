"""NR 23/11 (owner : « je veux que tu les répares ») — boutons du Graph Explorer, causes PROUVÉES au banc :
1. Embedding / Classify / Link prediction : 500 « No module named 'app.forge_gnn' » — le module vit désormais dans
   tools/research/forge_gnn.py ; les imports de forge_graph_studio.py pointaient l'ancien emplacement.
2. Spectral : np.linalg.eigvalsh fait TOMBER le processus (Windows fatal exception 0xc06d007f, chargement différé
   de la DLL BLAS sous le compte du service, logs/supervisor/NokidoGraphExplorer.log) ; le graphe chargé est perdu.
   Les valeurs propres se calculent sans LAPACK (Jacobi, opérations élément par élément)."""
import ast
import sys
from pathlib import Path

import numpy as np

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE), str(RACINE / "app"), str(RACINE / "tools")]

SOURCE = (RACINE / "app" / "forge_graph_studio.py").read_text(encoding="utf-8")


def _fonction(nom):
    arbre = ast.parse(SOURCE)
    return next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == nom)


def test_plus_aucun_import_de_l_ancien_emplacement():
    imports = [ast.unparse(n) for n in ast.walk(ast.parse(SOURCE))
               if isinstance(n, ast.ImportFrom) and (n.module or "") == "app.forge_gnn"]
    assert not imports, imports


def test_le_module_gnn_est_resolu_a_son_emplacement_reel():
    assert (RACINE / "tools" / "research" / "forge_gnn.py").is_file()
    assert "tools.research.forge_gnn" in SOURCE


def test_spectral_n_appelle_plus_lapack():
    # Les APPELS, jamais le texte : la docstring cite eigvalsh pour expliquer pourquoi il est retire.
    appels = [ast.unparse(n.func) for n in ast.walk(_fonction("spectral")) if isinstance(n, ast.Call)]
    assert not [a for a in appels if "linalg" in a or "eigvalsh" in a or "laplacian_matrix" in a], appels


def test_valeurs_propres_sans_lapack_justes():
    import importlib
    gs = importlib.import_module("forge_graph_studio")
    # Laplacien du chemin a 4 noeuds : valeurs propres connues 2 - 2 cos(k pi / 4), k = 0..3
    L = np.array([[1, -1, 0, 0], [-1, 2, -1, 0], [0, -1, 2, -1], [0, 0, -1, 1]], dtype=np.float64)
    attendu = sorted(2 - 2 * np.cos(k * np.pi / 4) for k in range(4))
    obtenu = sorted(gs._valeurs_propres_symetriques(L))
    assert np.allclose(obtenu, attendu, atol=1e-8)

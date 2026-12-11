"""NR -- `graph_ppr` rend de VRAIS voisins pour un nom de module, et DIT pourquoi quand il n'en rend pas.

Mesure 2026-11-19 (12 appels a l'outil MCP, dont l'echantillon etale du banc) : pour un nom de module -- l'entree que sa
description promet, « Module de depart » -- l'outil ne rendait que le germe lui-meme, score 1.0. Son handler cherchait le
nom dans `rag_graph_edges.src`, qui porte des ids de FRAGMENTS, et `GraphLinker.get_neighbors` avalait toute erreur en
`[]`. Le graphe d'imports par AST et le PageRank existaient pourtant, relies dans `forge_introspect._voisinage` ; le handler
MCP ne l'avait jamais ete.

Banc `tools/bancs/banc_voisinage_modules.py` (verite terrain : co-modifications git, moitie recente tenue a part, 132
germes) : existant 0 %, graphe d'imports 52,3 % de rappel@5, imports + aretes du coffre Obsidian 53,0 % -- le coffre n'est
donc PAS cable (+0,8 point, sous le seuil de 5).
"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))

from nokido_agent.app import forge_graph_ppr as G  # noqa: E402


def test_un_module_connu_a_de_vrais_voisins():
    r = G.voisinage_module("forge_rag_engine", k=10)
    noms = [n["node"] for n in r["top_nodes"]]
    assert noms, r
    assert "forge_rag_engine" not in noms
    # « indirect » depuis le 19/11 : la marche unique atteint aussi les modules freres (NR test_graph_ppr_marche_unique_nr)
    assert all(n["score"] > 0 and n["sens"] in ("amont", "aval", "amont+aval", "indirect") for n in r["top_nodes"])
    assert r["source"] == "graphe_imports" and r["graphe"]["noeuds"] > 100


def test_le_classement_est_decroissant():
    scores = [n["score"] for n in G.voisinage_module("forge_rag_engine", k=10)["top_nodes"]]
    assert scores == sorted(scores, reverse=True)


def test_un_germe_inconnu_se_dit_au_lieu_de_se_taire():
    r = G.voisinage_module("module_qui_n_existe_pas_19_11", k=10)
    assert r["top_nodes"] == []
    assert isinstance(r.get("motif"), str) and r["motif"].strip()


def test_un_germe_vide_se_dit_aussi():
    r = G.voisinage_module("", k=10)
    assert r["top_nodes"] == [] and r.get("motif")


def test_le_handler_mcp_passe_par_le_graphe_d_imports():
    """Cablage : le handler doit appeler voisinage_module, hors de la boucle d'evenements (le scan AST prend ~2 s)."""
    src = (ROOT / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8")
    corps = next(ast.get_source_segment(src, n) for n in ast.walk(ast.parse(src))
                 if isinstance(n, ast.AsyncFunctionDef) and n.name == "handle_graph_ppr")
    assert "voisinage_module" in corps
    assert "to_thread" in corps
    assert '"motif"' in corps

"""NR : les deux autres PPR du depot deleguent au moteur canonique (app/forge_graph_ppr.ppr_multi).

Audit du 2026-11-19, verifie dans le code :
- `GraphRAG.personalized_pagerank` lisait `src_id, dst_id` dans une table que sa propre classe cree avec `src, dst` :
  toute base neuve levait « no such column » ; et il lisait la table d'aretes ENTIERE.
- `forge_graph_lru_expand.personalized_pagerank` laissait fuir la masse des noeuds pendants a chaque iteration.
Decision owner 19/11 : un seul PPR fiable, les autres moteurs deviennent des sources.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from nokido_agent.app.forge_graph_rag import GraphRAG  # noqa: E402

import forge_graph_lru_expand as lru  # noqa: E402


def _graphe(tmp_path, aretes) -> GraphRAG:
    g = GraphRAG(tmp_path / "g.db")
    con = sqlite3.connect(tmp_path / "g.db")
    con.executemany("INSERT INTO rag_graph_edges(src, dst, rel_type, weight) VALUES (?,?,?,?)",
                    [(s, d, "test", w) for s, d, w in aretes])
    con.commit()
    con.close()
    return g


def test_graphrag_lit_son_propre_schema(tmp_path):
    g = _graphe(tmp_path, [("a", "b", 1.0), ("a", "c", 3.0), ("b", "d", 1.0)])
    s = g.personalized_pagerank(["a"])
    assert abs(sum(s.values()) - 1.0) < 1e-4
    assert s["c"] > s["b"] > 0.0, "le poids des aretes pese"
    assert s.get("d", 0.0) > 0.0, "le second saut est atteint"


def test_graphrag_nomme_son_parametre(tmp_path):
    g = _graphe(tmp_path, [("a", "b", 1.0), ("b", "a", 1.0)])
    pres = g.personalized_pagerank(["a"], restart_probability=0.9)["a"]
    loin = g.personalized_pagerank(["a"], restart_probability=0.1)["a"]
    assert pres > loin
    # `alpha` garde ici son sens historique = part qui REVIENT aux graines
    assert abs(g.personalized_pagerank(["a"], alpha=0.9)["a"] - pres) < 1e-9


def test_graphrag_ne_lit_que_le_voisinage_des_graines(tmp_path):
    aretes = [("a", "b", 1.0)] + [("loin%d" % i, "loin%d" % (i + 1), 1.0) for i in range(50)]
    g = _graphe(tmp_path, aretes)
    vu = []
    vrai = g._conn

    def espion():
        c = vrai()
        c.set_trace_callback(vu.append)
        return c

    g._conn = espion
    s = g.personalized_pagerank(["a"])
    assert set(s) == {"a", "b"}, "une composante sans lien avec la graine n'a pas a etre lue"
    lectures = [q for q in vu if "rag_graph_edges" in q and q.lstrip().upper().startswith("SELECT")]
    assert lectures and all("WHERE" in q.upper() for q in lectures), "lecture de la table d'aretes sans borne"


def test_graphrag_sans_graine_ni_arete(tmp_path):
    g = _graphe(tmp_path, [])
    assert g.personalized_pagerank([]) == {}
    assert g.personalized_pagerank(["seule"]) == {"seule": 1.0}


def test_lru_conserve_la_masse_des_noeuds_pendants():
    graphe = {"a": {"b": 1.0}, "b": {}}
    s = lru.personalized_pagerank(graphe, ["a"])
    assert abs(sum(s.values()) - 1.0) < 1e-6, "la masse du noeud pendant fuyait a chaque iteration"
    assert s["b"] > 0.0


def test_lru_garde_sa_convention_et_ses_graines_absentes():
    graphe = {"a": {"b": 2.0, "c": 1.0}, "b": {}, "c": {}}
    s = lru.personalized_pagerank(graphe, ["a"], alpha=0.85)
    assert s["b"] > s["c"]
    assert lru.personalized_pagerank(graphe, ["absente"]) == {}
    assert [n for n, _ in lru.top_k_by_ppr(graphe, ["a"], k=2)][0] == "a"

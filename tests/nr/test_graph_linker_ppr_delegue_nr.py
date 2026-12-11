"""NR : le PPR de GraphLinker delegue au moteur canonique, et une lecture ratee ne passe plus pour « aucun voisin ».

Audit du 2026-11-19, verifie dans le code : `get_neighbors` avalait toute exception en `[]`, SOUS `lru_cache` -- une
erreur SQLite devenait « noeud sans voisin » et le restait pour la vie du processus ; `personalized_pagerank` avait sa
propre iteration (renormalisation a chaque tour, frontiere non bornee). UNKNOWN n'est pas NO.
Decision owner 19/11 : un seul PPR fiable, les autres moteurs deviennent des sources.
"""
from __future__ import annotations

import sqlite3

from nokido_agent.app.forge_graph_linker import GraphLinker


def _base(tmp_path, aretes, table=True):
    db = tmp_path / "g.db"
    con = sqlite3.connect(db)
    if table:
        con.execute("CREATE TABLE rag_graph_edges (src TEXT, dst TEXT, rel_type TEXT, weight REAL DEFAULT 1.0)")
        con.executemany("INSERT INTO rag_graph_edges VALUES (?,?,?,?)", [(s, d, "test", w) for s, d, w in aretes])
    con.commit()
    con.close()
    return GraphLinker(str(db), tmp_path)


def test_la_masse_est_conservee_et_les_poids_pesent(tmp_path):
    g = _base(tmp_path, [("a", "b", 1.0), ("a", "c", 3.0), ("b", "d", 1.0)])
    s = g.personalized_pagerank(["a"])
    assert abs(sum(s.values()) - 1.0) < 1e-6
    assert s["c"] > s["b"] > 0.0 and s["d"] > 0.0
    assert g.dernier_etat_ppr["etat"] == "OK"


def test_alpha_garde_son_sens_propagation(tmp_path):
    g = _base(tmp_path, [("a", "b", 1.0), ("b", "a", 1.0)])
    loin = g.personalized_pagerank(["a"], alpha=0.9)["a"]
    pres = g.personalized_pagerank(["a"], alpha=0.1)["a"]
    assert pres > loin


def test_un_noeud_sans_voisin_est_ok_pas_illisible(tmp_path):
    g = _base(tmp_path, [("x", "y", 1.0)])
    assert g.get_neighbors("seul") == []
    assert g.personalized_pagerank(["seul"]) == {"seul": 1.0}
    assert g.dernier_etat_ppr["etat"] == "OK"
    assert g.erreurs_lecture == 0


def test_une_lecture_ratee_se_dit_et_ne_reste_pas_en_cache(tmp_path):
    g = _base(tmp_path, [], table=False)          # la table n'existe pas : toute lecture leve
    assert g.get_neighbors("a") == []             # signature conservee pour les appelants
    assert g.erreurs_lecture == 1
    assert g.personalized_pagerank(["a"]) == {}
    assert g.dernier_etat_ppr["etat"] == "ILLISIBLE"
    assert "rag_graph_edges" in g.dernier_etat_ppr["motif"]
    # la table apparait : l'erreur d'avant ne doit pas avoir ete mise en cache
    con = sqlite3.connect(g.db_path)
    con.execute("CREATE TABLE rag_graph_edges (src TEXT, dst TEXT, rel_type TEXT, weight REAL DEFAULT 1.0)")
    con.execute("INSERT INTO rag_graph_edges VALUES ('a','b','test',1.0)")
    con.commit()
    con.close()
    assert [v[0] for v in g.get_neighbors("a")] == ["b"]
    assert g.personalized_pagerank(["a"])["b"] > 0.0
    assert g.dernier_etat_ppr["etat"] == "OK"


def test_sans_graine(tmp_path):
    assert _base(tmp_path, [("a", "b", 1.0)]).personalized_pagerank([]) == {}

"""GRC-007 cablage : la livraison AGY (1257414a9) etait INERTE en production (db_path=None par defaut -> « base rag non
configuree » ; ni l'outil graph_ppr ni personne ne passait le chemin). Sans parametre, voisinage_module lit la base de
la source unique forge_db_path.db_path(). Base FACTICE en tmp_path, jamais la vraie."""
import sqlite3

from nokido_agent.app import forge_db_path, forge_graph_ppr


def _base(tmp_path):
    p = tmp_path / "fausse_rag.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT)")
    c.execute("CREATE TABLE rag_graph_edges (src TEXT, dst TEXT, rel_type TEXT, weight REAL)")
    c.executemany("INSERT INTO rag_chunks VALUES (?, ?)", [("f1", "app/forge_aaa.py"), ("f2", "app/forge_bbb.py")])
    c.execute("INSERT INTO rag_graph_edges VALUES ('f1', 'f2', 'cite', 1.0)")
    c.commit()
    c.close()
    return p


def test_sans_db_path_la_base_de_la_source_unique_est_lue(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_db_path, "db_path", lambda: str(_base(tmp_path)))
    rendu = forge_graph_ppr.voisinage_module("forge_aaa")
    assert [f["module"] for f in rendu.get("fragments_lies") or []] == ["forge_bbb"], rendu


def test_source_unique_illisible_se_dit(monkeypatch):
    def casse():
        raise OSError("refuse")
    monkeypatch.setattr(forge_db_path, "db_path", casse)
    rendu = forge_graph_ppr.voisinage_module("forge_aaa")
    assert rendu.get("fragments_lies") == []
    assert "illisible" in str(rendu.get("fragments_lies_motif")), rendu

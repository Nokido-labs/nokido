"""NR 16/12 : forge_rag_index_app n'indexe plus un fichier par BALAYAGE de rag_chunks.

EXPLAIN mesure job_e5d33edfc34e sur la base cible (lecture seule, plan seul) : les trois requetes
`WHERE source LIKE ?` de _index_file (test d'inchange, reprise des embeddings, DELETE) rendaient
`SCAN rag_chunks` -- un balayage complet PAR FICHIER indexe. La forme en plage `source >= ? AND source < ?`
passe par idx_rag_source. Regle owner : jamais de balayage massif du RAG. Base temporaire seule.
"""
from __future__ import annotations

from nokido_agent.app import forge_rag_index_app as ia


def test_index_file_n_execute_aucun_scan(tmp_path, monkeypatch):
    monkeypatch.setattr(ia, "_RAG_DB", tmp_path / "embeddings.db")
    monkeypatch.setattr(ia, "_ROOT", tmp_path)
    src = tmp_path / "app" / "mod_demo.py"
    src.parent.mkdir()
    src.write_text("def f():\n    return 1\n", encoding="utf-8")
    conn = ia._get_conn()
    requetes = []
    conn.set_trace_callback(requetes.append)
    fn = getattr(ia, "_index_file", None) or getattr(ia, "index_file")
    fn(conn, src, force=False)
    fn(conn, src, force=True)
    conn.set_trace_callback(None)
    lues = [q for q in requetes if "rag_chunks" in q and q.lstrip().upper().startswith(("SELECT", "DELETE", "UPDATE"))]
    assert lues, "aucune requete observee : le test ne mesure rien"
    scans = []
    for q in lues:
        plan = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + q)]
        if any(p.startswith("SCAN rag_chunks") for p in plan):
            scans.append((q[:90], plan))
    assert scans == []

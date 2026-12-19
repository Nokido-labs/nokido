"""NR GRC-007 : arete rag_graph_edges <-> module dans app/forge_graph_ppr.py."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from nokido_agent.app.forge_graph_ppr import voisinage_module


def _creer_base_factice(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT)")
        conn.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
        conn.execute(
            "CREATE TABLE rag_graph_edges (src TEXT, dst TEXT, rel_type TEXT, weight REAL)"
        )
        conn.execute("CREATE INDEX idx_gre_src ON rag_graph_edges(src, dst, rel_type, weight)")
        conn.execute("CREATE INDEX idx_gre_dst ON rag_graph_edges(dst)")
        conn.commit()
    finally:
        conn.close()


def test_rag_graph_edges_vers_module_nr(tmp_path: Path) -> None:
    db_path = tmp_path / "factice.db"
    _creer_base_factice(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("INSERT INTO rag_chunks (id, source) VALUES (?, ?)", ("frag_a1", "app/forge_a.py"))
        conn.execute("INSERT INTO rag_chunks (id, source) VALUES (?, ?)", ("frag_b1", "app/forge_b.py"))
        conn.execute(
            "INSERT INTO rag_graph_edges (src, dst, rel_type, weight) VALUES (?, ?, ?, ?)",
            ("frag_a1", "frag_b1", "similaire", 0.85),
        )
        conn.commit()
    finally:
        conn.close()

    res = voisinage_module("forge_a", db_path=str(db_path))
    modules_lies = [item["module"] for item in res.get("fragments_lies", [])]
    assert "forge_b" in modules_lies


def test_rag_graph_edges_orphelin_nr(tmp_path: Path) -> None:
    db_path = tmp_path / "factice_orphelin.db"
    _creer_base_factice(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("INSERT INTO rag_chunks (id, source) VALUES (?, ?)", ("frag_c1", "app/forge_c.py"))
        conn.execute("INSERT INTO rag_chunks (id, source) VALUES (?, ?)", ("frag_orp", "docs/notes_orphelines.md"))
        conn.execute(
            "INSERT INTO rag_graph_edges (src, dst, rel_type, weight) VALUES (?, ?, ?, ?)",
            ("frag_c1", "frag_orp", "mention", 0.5),
        )
        conn.commit()
    finally:
        conn.close()

    res = voisinage_module("forge_c", db_path=str(db_path))
    assert res.get("fragments_lies") == []
    assert res.get("fragments_lies_motif")

    res_absente = voisinage_module("forge_c", db_path=str(tmp_path / "absente.db"))
    assert res_absente.get("fragments_lies") == []
    assert res_absente.get("fragments_lies_motif")

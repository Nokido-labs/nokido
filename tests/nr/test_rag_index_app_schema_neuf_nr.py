"""NR B90-2 (16/12) : forge_rag_index_app cree un rag_chunks coherent avec ce qu'elle ECRIT.

Recensement 97a07cc49 : son `CREATE TABLE IF NOT EXISTS rag_chunks` declarait `source TEXT PRIMARY KEY` sans `id`
ni `embedding`, alors que ses ecritures inserent `(id, source, text, domain, hash, indexed_at, embedding)` avec
un id sha256 explicite (schema vivant). Sans effet sur la base existante (IF NOT EXISTS), mais une base NEUVE
naissait sans `id` et la premiere indexation levait. Base temporaire seule, jamais la base vivante.
"""
from __future__ import annotations

from nokido_agent.app import forge_rag_index_app as ia


def test_base_neuve_indexe_un_fichier(tmp_path, monkeypatch):
    monkeypatch.setattr(ia, "_RAG_DB", tmp_path / "embeddings.db")
    monkeypatch.setattr(ia, "_ROOT", tmp_path)
    src = tmp_path / "app" / "mod_demo.py"
    src.parent.mkdir()
    src.write_text("def f():\n    return 1\n", encoding="utf-8")
    conn = ia._get_conn()
    cols = {r[1]: r for r in conn.execute("PRAGMA table_info(rag_chunks)")}
    assert {"id", "source", "text", "domain", "hash", "indexed_at", "embedding"} <= set(cols)
    assert cols["id"][5] == 1, "id est la cle primaire (schema vivant)"
    fn = getattr(ia, "_index_file", None) or getattr(ia, "index_file")
    assert fn(conn, src, force=True) >= 1
    assert conn.execute("SELECT COUNT(*) FROM rag_chunks WHERE id IS NOT NULL").fetchone()[0] >= 1

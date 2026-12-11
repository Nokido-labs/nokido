"""NR : le garde d'EXPLAIN des bancs d'embedding refuse le SCAN ET le tri du backlog (TEMP B-TREE).

Mesure 17/11 (job_a080a7ab1ad3) : « ORDER BY epistemic_weight » passait un garde qui ne refusait que
SCAN ; plan reel = SEARCH idx_rag_chunks_active + USE TEMP B-TREE FOR ORDER BY, soit le tri de tous les
chunks actifs (1,5 Go lus). Meme motif que le curseur ORDER BY rowid de la nuit.
"""

import sqlite3

import pytest

from nokido_agent.tools.forge_embed_lot_commun import plan_borne


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, active INT, w REAL, embedding BLOB)")
    c.execute("CREATE INDEX idx_active ON rag_chunks(active)")
    c.execute("CREATE INDEX idx_null ON rag_chunks(id) WHERE embedding IS NULL")
    yield c
    c.close()


def test_tri_temp_btree_refuse(conn):
    with pytest.raises(RuntimeError, match="TEMP B-TREE"):
        plan_borne(conn, "SELECT id FROM rag_chunks WHERE active=1 ORDER BY w DESC LIMIT 5", ())


def test_scan_refuse(conn):
    with pytest.raises(RuntimeError, match="SCAN"):
        plan_borne(conn, "SELECT id FROM rag_chunks WHERE w > 0.5 LIMIT 5", ())


def test_recherche_indexee_acceptee(conn):
    plan = plan_borne(conn, "SELECT id FROM rag_chunks WHERE embedding IS NULL LIMIT 5", ())
    assert any("idx_null" in p for p in plan)


def test_fenetre_rowid_acceptee(conn):
    plan = plan_borne(conn, "SELECT id FROM rag_chunks WHERE rowid BETWEEN ? AND ?", (1, 10))
    assert any("PRIMARY KEY" in p for p in plan)

"""NR incident 04/12 : le cycle de curiosite et la pression semantique balayaient rag_chunks (~10 M lignes).

Regle du 24/10 : jamais de balayage massif de la base RAG. Chaque requete que ces cycles envoient a rag_chunks est
capturee sur une base factice au meme schema et aux memes index, puis passee a EXPLAIN QUERY PLAN : aucune ne doit
parcourir la table (SCAN rag_chunks), trier tout un ensemble (TEMP B-TREE FOR ORDER BY) ni utiliser RANDOM().
"""
import sqlite3

import pytest

from nokido_agent.app import forge_curiosity_driver as cur
from nokido_agent.app import forge_semantic_pressure as sp


def _base(chemin):
    c = sqlite3.connect(chemin)
    c.executescript("""
        CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, domain TEXT, active INTEGER, ingested_at TEXT,
                                 text TEXT, embedding BLOB, meta TEXT);
        CREATE INDEX idx_domain ON rag_chunks(domain);
        CREATE INDEX idx_rag_chunks_active ON rag_chunks(active);
        CREATE INDEX idx_rag_chunks_ingested_at ON rag_chunks(ingested_at);
        CREATE TABLE chunk_claims (id INTEGER PRIMARY KEY, chunk_id TEXT, predicates TEXT);
    """)
    for i in range(400):
        c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,?,?,?)",
                  ("c%d" % i, "s", "dom%d" % (i % 7), 1, "2026-%02d-01T00:00:00" % (1 + i % 12),
                   "texte assez long pour passer le filtre de longueur %d " % i * 3, None, "{}"))
        c.execute("INSERT INTO chunk_claims(chunk_id, predicates) VALUES (?, ?)", ("c%d" % i, '["p%d"]' % (i % 5)))
    c.commit()
    c.close()


@pytest.fixture
def requetes(tmp_path, monkeypatch):
    chemin = str(tmp_path / "embeddings.db")
    _base(chemin)
    vues = []
    vrai_connect = sqlite3.connect

    def connect(*a, **k):
        con = vrai_connect(chemin, timeout=5)
        con.set_trace_callback(vues.append)
        return con

    monkeypatch.setattr(cur, "DB", tmp_path / "embeddings.db")
    monkeypatch.setattr(sp, "DB", tmp_path / "embeddings.db")
    monkeypatch.setattr(cur.sqlite3, "connect", connect)
    monkeypatch.setattr(sp.sqlite3, "connect", connect)
    yield vues, chemin


def _fautes(vues, chemin):
    juge = sqlite3.connect(chemin)
    fautes = []
    for sql in vues:
        bas = sql.lower()
        if "rag_chunks" not in bas or not bas.lstrip().startswith(("select", "with")):
            continue
        if "random()" in bas:
            fautes.append(("RANDOM", sql))
            continue
        plan = " | ".join(r[3] for r in juge.execute("EXPLAIN QUERY PLAN " + sql))
        if "SCAN rag_chunks" in plan or "TEMP B-TREE FOR ORDER BY" in plan or "MULTI-INDEX OR" in plan:
            fautes.append((plan, sql))
    juge.close()
    return fautes


def test_distributions_et_recence_sans_balayage(requetes):
    vues, chemin = requetes
    cur.scan_domain_distribution()
    cur.scan_recency()
    cur.scan_predicate_distribution()
    assert vues, "aucune requete capturee : le test ne prouverait rien"
    assert _fautes(vues, chemin) == []


def test_compression_progress_sans_balayage(requetes):
    vues, chemin = requetes
    cur.compression_progress(domain=None, sample_size=20, baseline_days=14)
    assert _fautes(vues, chemin) == []


def test_centroides_pression_sans_balayage(requetes):
    vues, chemin = requetes
    sp.compute_cluster_centroids(max_chunks=50)
    assert _fautes(vues, chemin) == []


def test_lectures_bornees(requetes):
    """L'echantillon lit au plus graines x pas lignes, quel que soit le volume de la table."""
    vues, chemin = requetes
    d = cur.scan_domain_distribution()
    assert sum(d.values()) > 0
    assert all("limit" in s.lower() or "rowid >=" in s.lower() for s in vues if "from rag_chunks" in s.lower())

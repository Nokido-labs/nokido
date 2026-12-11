"""NR -- l'arriere de vectorisation ne compte que les fragments ACTIFS.

17/11 : ~299 000 fragments de docs et depots desactives (lier sans rapatrier) restaient « en attente de vecteur »
dans `compteurs()` (WHERE embedding IS NULL, sans `active`) : le pouls voyait un embed_backlog que personne ne
drainera jamais. Un fragment retire est RETIRED, compte a part, jamais PENDING. Chemin reel : compteurs(conn) sur
une base en memoire au schema minimal.
"""
from __future__ import annotations

import sqlite3

from nokido_agent.app import forge_memory_availability as ma


def _base(avec_active=True):
    c = sqlite3.connect(":memory:")
    col = ", active INTEGER DEFAULT 1" if avec_active else ""
    c.execute("CREATE TABLE rag_chunks (id TEXT, source TEXT, domain TEXT, embedding BLOB, quality_score REAL%s)" % col)
    c.execute("CREATE TABLE rag_chunks_fts_docsize (id INTEGER)")
    lignes = [("a", "claude_code_docs:x/a.md", "claude_code_docs", 1), ("b", "claude_code_docs:x/b.md", "claude_code_docs", 0),
              ("c", "qdrant_docs:y/c.md", "qdrant_docs", 1)]
    for cid, s, d, actif in lignes:
        if avec_active:
            c.execute("INSERT INTO rag_chunks (id, source, domain, active) VALUES (?, ?, ?, ?)", (cid, s, d, actif))
        else:
            c.execute("INSERT INTO rag_chunks (id, source, domain) VALUES (?, ?, ?)", (cid, s, d))
    return c


def test_un_fragment_desactive_n_est_pas_en_attente():
    v = ma.compteurs(_base())["vector"]
    assert v[ma.PENDING] == 1
    assert v[ma.REFUSED_BY_POLICY] == 1
    assert v.get("RETIRED") == 1


def test_base_sans_colonne_active_garde_le_comportement_anterieur():
    v = ma.compteurs(_base(avec_active=False))["vector"]
    assert v[ma.PENDING] == 2 and v[ma.REFUSED_BY_POLICY] == 1

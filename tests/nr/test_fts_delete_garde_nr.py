"""NR -- retirer un fragment ne corrompt jamais l'index plein texte, meme s'il n'y avait jamais ete indexe.

17/11 : un 'delete' FTS5 (external content) sur une ligne JAMAIS indexee rend l'index « database disk image is
malformed » (mesure : NR de l'index E:). La docstring de retirer_versions_anterieures affirmait l'inverse. Or la base
vivante porte un ecart lexical (ecart_source du snapshot : lignes non indexees), et ~299 k retraits ont eu lieu le
17/11. Garde : le 'delete' n'est emis que si l'entree existe (rag_chunks_fts_docsize, cle rowid = sans balayage).
Chemin reel : retirer_versions_anterieures sur une base en memoire au schema FTS5 externe.
"""
from __future__ import annotations

import sqlite3

from nokido_agent.app.forge_rag_truth import entree_fts_presente, retirer_versions_anterieures


def _base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, active INTEGER DEFAULT 1,"
              " superseded_by TEXT)")
    c.execute("CREATE VIRTUAL TABLE rag_chunks_fts USING fts5(text, source, domain, content='rag_chunks', content_rowid='rowid')")
    for cid, indexe in (("a", True), ("b", False), ("c", True)):
        c.execute("INSERT INTO rag_chunks (id, source, text, domain) VALUES (?, 'doc:x', ?, 'd')", (cid, "texte " + cid))
        if indexe:
            c.execute("INSERT INTO rag_chunks_fts (rowid, text, source, domain) SELECT rowid, text, source, domain "
                      "FROM rag_chunks WHERE id = ?", (cid,))
    return c


def test_presence_lue_par_cle():
    c = _base()
    assert entree_fts_presente(c, 1) and not entree_fts_presente(c, 2)


def test_retrait_d_une_ligne_non_indexee_ne_corrompt_pas():
    c = _base()
    n = retirer_versions_anterieures("doc:x", {"c"}, conn=c)
    assert n == 2
    assert dict(c.execute("SELECT id, active FROM rag_chunks")) == {"a": 0, "b": 0, "c": 1}
    c.execute("INSERT INTO rag_chunks_fts(rag_chunks_fts) VALUES ('integrity-check')")
    assert c.execute("SELECT count(*) FROM rag_chunks_fts WHERE rag_chunks_fts MATCH 'texte'").fetchone()[0] == 1

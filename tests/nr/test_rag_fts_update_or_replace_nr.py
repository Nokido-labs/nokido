# -*- coding: utf-8 -*-
"""NR 05/12 soir (job_b924882c2518, base factice au schema EXACT de V:) : `UPDATE OR REPLACE rag_chunks SET id=<id
existant>` supprime la ligne en conflit SANS aucun trigger -> ses postings restent -> rag_fts « malformed ». Meme famille
que l'INSERT OR IGNORE du 30/11 (test_rag_fts_or_ignore_ne_casse_pas_nr) : le 'delete' ne s'emet qu'en AFTER (l'UPDATE a
eu lieu), jamais en BEFORE (UPDATE OR IGNORE sauterait la ligne apres avoir retire ses postings)."""
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_rag_fts_migration as M  # noqa: E402


def _base():
    c = sqlite3.connect(":memory:", isolation_level=None)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT NOT NULL, source TEXT NOT NULL, "
              "domain TEXT DEFAULT 'general', active INTEGER DEFAULT 1)")
    assert M.migrer_base_factice(c)["ok"]
    for i, t in (("a", "alpha"), ("b", "beta"), ("c", "gamma")):
        c.execute("INSERT INTO rag_chunks(id, text, source) VALUES (?,?,'s')", (i, t))
    return c


def _sain(c):
    c.execute("INSERT INTO rag_fts(rag_fts, rank) VALUES('integrity-check', 1)")
    return True


def test_update_or_replace_id_en_conflit_reste_sain():
    c = _base()
    c.execute("UPDATE OR REPLACE rag_chunks SET id='a' WHERE id='b'")
    assert _sain(c)
    assert [r[0] for r in c.execute("SELECT chunk_id FROM rag_fts WHERE rag_fts MATCH 'beta'")] == ["a"]
    assert not list(c.execute("SELECT 1 FROM rag_fts WHERE rag_fts MATCH 'alpha'"))


def test_update_or_ignore_id_en_conflit_reste_sain():
    c = _base()
    c.execute("UPDATE OR IGNORE rag_chunks SET id='a' WHERE id='b'")
    assert _sain(c)
    assert len(list(c.execute("SELECT 1 FROM rag_fts WHERE rag_fts MATCH 'alpha OR beta'"))) == 2


def test_update_id_en_conflit_echoue_sans_toucher_l_index():
    c = _base()
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("UPDATE rag_chunks SET id='a' WHERE id='b'")
    assert _sain(c)


def test_basculer_sur_base_deja_migree_repose_triggers_et_reconstruit(tmp_path):
    """La voie STOP (drapeau rag_fts_migration.wanted -> --basculer) sur une base DEJA migree reposait rien
    (DEJA_MIGREE) : une base aux anciens triggers et a l'index casse restait cassee. Elle repose les triggers du
    module et reconstruit."""
    db = tmp_path / "e.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT NOT NULL, source TEXT NOT NULL, "
              "domain TEXT DEFAULT 'general', active INTEGER DEFAULT 1)")
    assert M.migrer_base_factice(c)["ok"]
    c.execute("DROP TRIGGER rag_fts_bu")  # base posee avant le 05/12
    for i, t in (("a", "alpha"), ("b", "beta")):
        c.execute("INSERT INTO rag_chunks(id, text, source) VALUES (?,?,'s')", (i, t))
    c.execute("UPDATE OR REPLACE rag_chunks SET id='a' WHERE id='b'")  # casse l'index
    with pytest.raises(sqlite3.DatabaseError):
        _sain(c)
    c.close()
    res = M.basculer(str(db), str(tmp_path / "secours.db"))
    assert res["ok"] and res["etat"] == "REPARE", res
    c = sqlite3.connect(str(db), isolation_level=None)
    assert c.execute("SELECT 1 FROM sqlite_master WHERE name='rag_fts_bu'").fetchone()
    assert _sain(c)


def test_update_ordinaires_restent_sains():
    c = _base()
    c.execute("UPDATE rag_chunks SET text='delta' WHERE id='c'")
    c.execute("UPDATE rag_chunks SET id='z' WHERE id='c'")
    c.execute("UPDATE OR REPLACE rag_chunks SET id='b' WHERE id='inexistant'")
    c.execute("INSERT OR IGNORE INTO rag_chunks(id, text, source) VALUES ('a','x','s')")
    c.execute("INSERT OR REPLACE INTO rag_chunks(id, text, source) VALUES ('a','omega','s')")
    assert _sain(c)

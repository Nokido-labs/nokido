"""NR audit R9 — les valeurs hostiles ne doivent modifier aucune table factice.

Couvre les sites A_CORRIGER (hors fichiers critiques) de l'audit R9 :
- forge_curiosity_driver.echantillon_borne
- forge_dist_storage.export_sanitized
- forge_encrypt.init_vault
- forge_encrypt.rotate_encryption_key
- forge_trace_spine.afferent_sqlite
- forge_vector_index.VectorIndex.load
"""

from __future__ import annotations

import sqlite3
import sys
import types

import numpy as np
import pytest

from nokido_agent.app import forge_curiosity_driver as curiosity
from nokido_agent.app import forge_dist_storage as dist_storage
from nokido_agent.app import forge_encrypt
from nokido_agent.app import forge_trace_spine as trace_spine
from nokido_agent.app.forge_vector_index import VectorIndex


_CLAUSE_DROP = "; DROP TABLE " + "temoin_intact; --"
HOSTILE_APOSTROPHE = "x'" + _CLAUSE_DROP
HOSTILE_GUILLEMET = 'x"' + _CLAUSE_DROP


def _init_temoin(con: sqlite3.Connection) -> None:
    con.execute("CREATE TABLE IF NOT EXISTS temoin_intact (id INTEGER PRIMARY KEY, val TEXT)")
    con.execute("INSERT OR REPLACE INTO temoin_intact (id, val) VALUES (1, 'intact')")
    con.commit()


def _assert_temoin_intact(con: sqlite3.Connection) -> None:
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "temoin_intact" in tables
    rows = con.execute("SELECT id, val FROM temoin_intact ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [(1, "intact")]  # row_factory=sqlite3.Row selon le test appelant


def test_curiosity_echantillon_borne_rejette_valeur_hostile():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute(
        "CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, domain TEXT, active INTEGER, ingested_at TEXT, embedding BLOB)"
    )
    con.execute("INSERT INTO rag_chunks VALUES ('c1', 'securite', 1, '2026-12-15', NULL)")
    _init_temoin(con)

    with pytest.raises(ValueError):
        curiosity.echantillon_borne(con, "domain", HOSTILE_APOSTROPHE)

    with pytest.raises(ValueError):
        curiosity.echantillon_borne(con, HOSTILE_APOSTROPHE, "")

    lignes, _ = curiosity.echantillon_borne(
        con, "domain", "AND domain IS NOT NULL AND (+active IS NULL OR +active = 1)"
    )
    # graines tirees au hasard : une ligne peut etre relue ; on prouve le CONTENU, pas la cardinalite
    assert lignes and {tuple(r)[0] for r in lignes} == {"securite"}
    _assert_temoin_intact(con)
    con.close()


def test_dist_storage_export_sanitized_valeur_hostile_liee(tmp_path, monkeypatch):
    db_path = tmp_path / "rag.db"
    con = sqlite3.connect(str(db_path))
    con.execute(
        "CREATE TABLE rag_chunks "
        "(id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, ingested_at TEXT, embedding_model TEXT)"
    )
    con.execute(
        "INSERT INTO rag_chunks VALUES ('c1', 'contenu public', 'docs/guide.md', 'autre', '2026-12-15', 'm1')"
    )
    _init_temoin(con)
    con.close()

    monkeypatch.setattr(dist_storage, "DB", db_path)
    out_file = tmp_path / "export.jsonl"
    res = dist_storage.export_sanitized(out_file, max_chunks=10, domain_filter=HOSTILE_APOSTROPHE)

    assert res["kept"] == 0
    assert res["total_chunks"] == 0

    verif = sqlite3.connect(str(db_path))
    try:
        _assert_temoin_intact(verif)
    finally:
        verif.close()


def test_encrypt_init_vault_passphrase_hostile(monkeypatch):
    real_con = sqlite3.connect(":memory:")
    _init_temoin(real_con)
    executed_sql: list[str] = []

    class _ProxyConn:
        def execute(self, sql, *args, **kwargs):
            executed_sql.append(sql)
            return real_con.execute(sql, *args, **kwargs)

        def executescript(self, script):
            return real_con.executescript(script)

        def commit(self):
            return real_con.commit()

        def close(self):
            return real_con.close()

    fake_pkg = types.ModuleType("sqlcipher3")
    fake_dbapi = types.ModuleType("sqlcipher3.dbapi2")
    fake_dbapi.connect = lambda _path: _ProxyConn()
    fake_pkg.dbapi2 = fake_dbapi
    monkeypatch.setitem(sys.modules, "sqlcipher3", fake_pkg)
    monkeypatch.setitem(sys.modules, "sqlcipher3.dbapi2", fake_dbapi)

    conn = forge_encrypt.init_vault(":memory:", vault_passphrase=HOSTILE_APOSTROPHE)
    pragma_calls = [s for s in executed_sql if s.startswith("PRAGMA key=")]
    assert pragma_calls
    assert "''" in pragma_calls[0]
    _assert_temoin_intact(real_con)
    conn.close()

    with pytest.raises(ValueError):
        forge_encrypt.init_vault(":memory:", vault_passphrase="abc\x00" + HOSTILE_APOSTROPHE)


def test_encrypt_rotate_key_rejette_tables_et_colonnes_hostiles(tmp_path):
    pytest.importorskip("cryptography")
    db_path = tmp_path / "rotate.db"
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT)")
    con.execute("INSERT INTO rag_chunks VALUES ('c1', 'clair')")
    _init_temoin(con)
    con.close()

    k1 = forge_encrypt.generate_new_key()
    k2 = forge_encrypt.generate_new_key()

    with pytest.raises(ValueError):
        forge_encrypt.rotate_encryption_key(str(db_path), k1, k2, tables={"rag_chunks": [HOSTILE_APOSTROPHE]})

    with pytest.raises(ValueError):
        forge_encrypt.rotate_encryption_key(str(db_path), k1, k2, tables={HOSTILE_GUILLEMET: ["text"]})

    verif = sqlite3.connect(str(db_path))
    try:
        _assert_temoin_intact(verif)
    finally:
        verif.close()


def test_trace_spine_afferent_sqlite_rejette_table_hostile(tmp_path, monkeypatch):
    rag_dir = tmp_path / "RAG"
    rag_dir.mkdir(parents=True)
    db_path = rag_dir / "embeddings.db"
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE network_log (id INTEGER PRIMARY KEY, ts REAL)")
    _init_temoin(con)
    con.close()

    monkeypatch.setattr(trace_spine, "_ROOT", tmp_path)

    with pytest.raises(ValueError):
        trace_spine.afferent_sqlite("network_log", HOSTILE_APOSTROPHE, {})

    verif = sqlite3.connect(str(db_path))
    try:
        _assert_temoin_intact(verif)
    finally:
        verif.close()


def test_vector_index_load_limit_et_domain_hostiles(tmp_path):
    db_path = tmp_path / "vec.db"
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, domain TEXT, embedding BLOB)")
    vec_blob = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32).tobytes()
    con.execute("INSERT INTO rag_chunks VALUES ('c1', 'tech', ?)", (vec_blob,))
    _init_temoin(con)
    con.close()

    idx = VectorIndex(db_path=db_path, dim=4, index_type="flat")
    assert idx.load(domains=[HOSTILE_APOSTROPHE], limit=2) == 0

    with pytest.raises(ValueError):
        idx.load(limit=HOSTILE_APOSTROPHE)

    assert idx.load(limit=1) == 1

    verif = sqlite3.connect(str(db_path))
    try:
        _assert_temoin_intact(verif)
    finally:
        verif.close()

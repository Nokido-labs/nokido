"""NR — correction des 13 cas SQL A_CORRIGER restants (audit 2026-12-16 §2.1).

Un test par fichier corrige, ROUGE avant le code et VERT apres :
- app/forge_graph_universal.py (RAGVectorSource.load LIMIT ?)
- app/forge_rag_truth.py (batch_promote_draft LIMIT ?)
- app/forge_watch_agent.py (_update_job liste blanche colonnes)
- app/forge_renal_clearance.py (filter_table liste blanche protect_where)
- app/forge_db_conn.py : tests SQLCipher dans test_sqlcipher_cle_passphrase_nr.py (la cle reste une PASSPHRASE)
- tools/forge_snapshot_janitor.py (run_janitor rn <= ? et LIMIT ?)
- tools/build_bge_m3_dml.py (fetch_chunks LIMIT ?)
- tools/build_bge_m3_embeddings.py (fetch_chunks LIMIT ?)
- tools/forge_db_encrypt_migrate.py : idem, test_sqlcipher_cle_passphrase_nr.py

16/12 (assemblage par Claude) : la premiere livraison (5091a780b) derivait une cle brute x'hex' -- rejetee, elle
rendait illisibles les bases chiffrees existantes ; la reprise b48ecdff5 valide la passphrase sans changer sa
semantique. Ses deux tests remplacent ceux d'ici, dans un fichier a part.
"""
from __future__ import annotations

import importlib
import json
import re
import sqlite3
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _spy_sqlite_connect(monkeypatch: pytest.MonkeyPatch, module) -> list[tuple[str, list]]:
    executed: list[tuple[str, list]] = []
    real_connect = sqlite3.connect

    class _SpyConn:
        def __init__(self, inner: sqlite3.Connection) -> None:
            self._inner = inner

        def cursor(self):
            return _SpyCursor(self._inner.cursor())

        def execute(self, sql: str, params=()):
            executed.append((sql, list(params) if not isinstance(params, list) else params))
            return self._inner.execute(sql, params)

        def commit(self) -> None:
            self._inner.commit()

        def rollback(self) -> None:
            self._inner.rollback()

        def close(self) -> None:
            self._inner.close()

        def __getattr__(self, name: str):
            return getattr(self._inner, name)

    class _SpyCursor:
        def __init__(self, inner: sqlite3.Cursor) -> None:
            self._inner = inner

        def execute(self, sql: str, params=()):
            executed.append((sql, list(params) if not isinstance(params, list) else params))
            return self._inner.execute(sql, params)

        def __getattr__(self, name: str):
            return getattr(self._inner, name)

    monkeypatch.setattr(module.sqlite3, "connect", lambda p, *_a, **_kw: _SpyConn(real_connect(p)))
    return executed


def test_forge_graph_universal_limit_parametre_et_rejet_hostile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import forge_graph_universal as fgu

    db = tmp_path / "graph.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE rag_chunks(id TEXT, text TEXT, source TEXT, domain TEXT, embedding BLOB)")
    vec_blob = json.dumps([1.0, 0.0, 0.0, 0.0]).encode("utf-8")
    for i in range(3):
        conn.execute(
            "INSERT INTO rag_chunks VALUES (?, ?, ?, ?, ?)",
            (f"c{i}", f"texte {i}", "src", "code", vec_blob),
        )
    conn.commit()
    conn.close()

    with pytest.raises(ValueError):
        fgu.RAGVectorSource(db, max_nodes="1; DROP TABLE rag_chunks", expected_dim=4).load()

    check = sqlite3.connect(str(db))
    assert check.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0] == 3
    check.close()

    executed = _spy_sqlite_connect(monkeypatch, fgu)
    nodes, _edges = fgu.RAGVectorSource(db, max_nodes=2, expected_dim=4).load()
    assert len(nodes) == 2

    selects = [(sql, params) for sql, params in executed if "SELECT id, text, source, domain, embedding FROM rag_chunks" in sql]
    assert len(selects) == 1
    assert "LIMIT ?" in selects[0][0]
    assert "LIMIT 2" not in selects[0][0]
    assert 2 in selects[0][1]


def test_forge_rag_truth_batch_promote_limit_parametre_et_rejet_hostile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import forge_rag_truth as frt

    db = tmp_path / "truth.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE rag_chunks(id TEXT, text TEXT, domain TEXT, meta TEXT)")
    draft_meta = json.dumps({"consensus_level": "draft"})
    for i in range(3):
        conn.execute("INSERT INTO rag_chunks VALUES (?, ?, ?, ?)", (f"id{i}", f"body {i}", "code", draft_meta))
    conn.commit()
    conn.close()

    with pytest.raises(ValueError):
        frt.batch_promote_draft(limit="1; DROP TABLE rag_chunks", db_path=db)

    check = sqlite3.connect(str(db))
    assert check.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0] == 3
    check.close()

    executed: list[tuple[str, object]] = []
    real_connect = sqlite3.connect

    class _SpyConn:
        def __init__(self, inner: sqlite3.Connection) -> None:
            self._inner = inner

        def execute(self, sql: str, params=()):
            executed.append((sql, list(params) if not isinstance(params, tuple) else params))
            return self._inner.execute(sql, params)

        def close(self) -> None:
            self._inner.close()

    monkeypatch.setattr(frt.sqlite3, "connect", lambda p, *_a, **_kw: _SpyConn(real_connect(p)))
    monkeypatch.setattr(frt, "triple_check", lambda **_kw: object())
    monkeypatch.setattr(frt, "promote_chunk", lambda *_a, **_kw: True)

    stats = frt.batch_promote_draft(limit=2, db_path=db)
    assert stats["promoted"] == 2
    selects = [(sql, params) for sql, params in executed if "SELECT id, text, domain, meta FROM rag_chunks" in sql]
    assert len(selects) == 1
    assert "LIMIT ?" in selects[0][0]
    assert "LIMIT 2" not in selects[0][0]
    assert 2 in selects[0][1]


def test_forge_watch_agent_update_job_whitelist_colonnes(tmp_path: Path) -> None:
    import forge_watch_agent as fwa

    db = tmp_path / "watch.db"
    conn = sqlite3.connect(str(db))
    conn.executescript(fwa.DDL_WATCH)
    conn.execute(
        "INSERT INTO watch_jobs (id, theme, step, status, created_at, updated_at) "
        "VALUES ('j1', 'sujet', 'keywords', 'pending', '2026-01-01', '2026-01-01')"
    )
    conn.commit()

    try:
        for col_hostile in ("status=1, x", "colonne_inconnue"):
            with pytest.raises(ValueError):
                fwa._update_job(conn, "j1", "search", "running", **{col_hostile: "pwn"})
            row = conn.execute("SELECT step, status FROM watch_jobs WHERE id='j1'").fetchone()
            assert row == ("keywords", "pending")

        fwa._update_job(
            conn,
            "j1",
            "store",
            "completed",
            n_stored=4,
            keywords_json=["k1", "k2"],
            error=None,
        )
        row2 = conn.execute("SELECT step, status, n_stored, keywords_json FROM watch_jobs WHERE id='j1'").fetchone()
        assert row2 == ("store", "completed", 4, '["k1", "k2"]')
    finally:
        conn.close()


def test_forge_renal_clearance_protect_where_liste_blanche() -> None:
    import forge_renal_clearance as frc

    def _mk_conn() -> sqlite3.Connection:
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE journal(id INTEGER PRIMARY KEY, ts TEXT, garde INTEGER)")
        c.execute("INSERT INTO journal VALUES (1, '2000-01-01', 0), (2, '2000-01-01', 1), (3, '2999-01-01', 0)")
        return c

    c_hostile = _mk_conn()
    try:
        for pred in ("garde=1) OR (1=1", "1=1", "garde=1); DROP TABLE journal; --", "garde=1 --", "garde=0"):
            with pytest.raises(ValueError):
                frc.filter_table(
                    c_hostile,
                    frc.FiltrationRule(table="journal", age_column="ts", max_age_days=1, protect_where=pred),
                    dry_run=False,
                )
        assert c_hostile.execute("SELECT COUNT(*) FROM journal").fetchone()[0] == 3
    finally:
        c_hostile.close()

    c_legit = _mk_conn()
    legit_sqls: list[tuple[str, tuple]] = []

    class _SpyLegit:
        def execute(self, sql: str, params=()):
            legit_sqls.append((sql, tuple(params)))
            return c_legit.execute(sql, params)

        def commit(self) -> None:
            c_legit.commit()

        def rollback(self) -> None:
            c_legit.rollback()

    try:
        res = frc.filter_table(
            _SpyLegit(),  # type: ignore[arg-type]
            frc.FiltrationRule(table="journal", age_column="ts", max_age_days=1, protect_where="garde=1"),
            dry_run=False,
        )
        assert res.deleted == 1
        assert [r[0] for r in c_legit.execute("SELECT id FROM journal ORDER BY id")] == [2, 3]
        assert len(legit_sqls) == 1
        assert "WHERE ts < ?" in legit_sqls[0][0]
        assert "AND NOT (garde=1)" in legit_sqls[0][0]
        assert len(legit_sqls[0][1]) == 1
    finally:
        c_legit.close()

    c_empty = _mk_conn()
    try:
        res2 = frc.filter_table(
            c_empty,
            frc.FiltrationRule(table="journal", age_column="ts", max_age_days=1, protect_where=""),
            dry_run=False,
        )
        assert res2.deleted == 2
        assert [r[0] for r in c_empty.execute("SELECT id FROM journal ORDER BY id")] == [3]
    finally:
        c_empty.close()

    assert isinstance(frc._PROTECT_WHERE_ALLOWED, frozenset)
    assert "garde=1" in frc._PROTECT_WHERE_ALLOWED


def test_forge_snapshot_janitor_parametres_lies_et_rejet_hostile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import forge_snapshot_janitor as fsj

    db = tmp_path / "snap.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY)")
    conn.execute("CREATE TABLE rag_snapshots(snap_id INTEGER PRIMARY KEY, chunk_id TEXT, op TEXT, timecode TEXT)")
    conn.execute("INSERT INTO rag_chunks VALUES ('c1')")
    for i in range(1, 6):
        conn.execute("INSERT INTO rag_snapshots VALUES (?, 'c1', 'update', '2099-01-01')", (i,))
    conn.execute("INSERT INTO rag_snapshots VALUES (6, 'c_absent', 'delete', '2099-01-01')")
    conn.execute("INSERT INTO rag_snapshots VALUES (7, 'c_absent', 'delete', '2099-01-01')")
    conn.execute("INSERT INTO rag_snapshots VALUES (8, 'c1', 'delete', '2099-01-01')")
    conn.commit()
    conn.close()

    with pytest.raises(ValueError):
        fsj.run_janitor(db_path=db, dry_run=True, max_update_per_chunk="rn) OR (1=1")
    with pytest.raises(ValueError):
        fsj.run_janitor(db_path=db, dry_run=False, max_update_per_chunk="rn) OR (1=1")
    with pytest.raises(ValueError):
        fsj.run_janitor(db_path=db, dry_run=True, batch_size="1; DROP TABLE rag_snapshots")

    executed = _spy_sqlite_connect(monkeypatch, fsj)
    dry = fsj.run_janitor(db_path=db, dry_run=True, max_update_per_chunk=2, batch_size=1)
    assert dry["r1_update_old"] == 3
    assert dry["r2_delete_orphan"] == 1

    real = fsj.run_janitor(db_path=db, dry_run=False, max_update_per_chunk=2, batch_size=2)
    assert real["r1_update_old"] == 3
    assert real["r2_delete_orphan"] == 2

    r1_sqls = [(sql, params) for sql, params in executed if "ROW_NUMBER()" in sql]
    assert len(r1_sqls) == 2
    assert all("WHERE rn <= ?" in sql and "WHERE rn <= 2" not in sql and params == [2] for sql, params in r1_sqls)

    r2_sqls = [(sql, params) for sql, params in executed if "WHERE s.op = 'delete'" in sql]
    assert len(r2_sqls) >= 2
    assert all("LIMIT ?" in sql and "LIMIT 1" not in sql and "LIMIT 2" not in sql for sql, _ in r2_sqls)
    assert any(params == [1] for _, params in r2_sqls)
    assert any(params == [2] for _, params in r2_sqls)

    check = sqlite3.connect(str(db))
    assert check.execute("SELECT COUNT(*) FROM rag_snapshots").fetchone()[0] == 3
    check.close()


def test_build_bge_m3_dml_fetch_chunks_limit_parametre_et_rejet_hostile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bmd = importlib.import_module("build_bge_m3_dml")

    db = tmp_path / "dml.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE rag_chunks(id TEXT, text TEXT, domain TEXT, embedding BLOB)")
    for i in range(4):
        conn.execute("INSERT INTO rag_chunks VALUES (?, ?, 'code', NULL)", (f"d{i}", f"txt {i}"))
    conn.commit()
    conn.close()

    monkeypatch.setattr(bmd, "RAG_DB", db)

    with pytest.raises(ValueError):
        bmd.fetch_chunks(["code"], limit="1; DROP TABLE rag_chunks", recode_old=False)

    executed = _spy_sqlite_connect(monkeypatch, bmd)
    rows = bmd.fetch_chunks(["code"], limit=2, recode_old=False)
    assert len(rows) == 2
    selects = [(sql, params) for sql, params in executed if "SELECT id, text FROM rag_chunks" in sql]
    assert len(selects) == 1
    assert "LIMIT ?" in selects[0][0]
    assert "LIMIT 2" not in selects[0][0]
    assert 2 in selects[0][1]


def test_build_bge_m3_embeddings_fetch_chunks_limit_parametre_et_rejet_hostile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bme = importlib.import_module("build_bge_m3_embeddings")

    db = tmp_path / "emb.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE rag_chunks(id TEXT, text TEXT, domain TEXT, embedding BLOB)")
    for i in range(4):
        conn.execute("INSERT INTO rag_chunks VALUES (?, ?, 'code', NULL)", (f"e{i}", f"txt {i}"))
    conn.commit()
    conn.close()

    monkeypatch.setattr(bme, "RAG_DB", db)

    with pytest.raises(ValueError):
        bme.fetch_chunks(["code"], limit="1; DROP TABLE rag_chunks", recode_old=False)

    executed = _spy_sqlite_connect(monkeypatch, bme)
    rows = bme.fetch_chunks(["code"], limit=2, recode_old=False)
    assert len(rows) == 2
    selects = [(sql, params) for sql, params in executed if "SELECT id, text FROM rag_chunks" in sql]
    assert len(selects) == 1
    assert "LIMIT ?" in selects[0][0]
    assert "LIMIT 2" not in selects[0][0]
    assert 2 in selects[0][1]

"""
NR tests for idempotence + retry durable in tasks.db (lot C1a).

- test_idempotency_key_conflict : création dupliquée via la même clé ne doit
  pas produire de tâche en double.
- test_retry_immediate_blocked_by_next_retry_at : claim immédiat sans attendre
  next_retry_at doit être rejeté par `_reclamer` et `_fetch_batch_brut` (tâche
  restée en pending).
- Les 4 autres tests valident la migration additive idempotente du schéma,
  `create_task` sans clé, et l'autorisation du claim après échéance.
"""
from __future__ import annotations

import sqlite3
import sys
import time as _time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import app.forge_task_bus as tb  # noqa: E402
import tools.forge_task_executor as et  # noqa: E402


def _make_tmp_db(tmp_path: Path) -> Path:
    """Créer une base SQLite isolée pour agent_tasks (sans toucher aux vraies bases)."""
    db = tmp_path / "tasks_nr_test.db"
    con = sqlite3.connect(str(db))
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("""
        CREATE TABLE IF NOT EXISTS agent_tasks (
            id           TEXT PRIMARY KEY,
            created_at   TEXT DEFAULT (datetime('now')),
            updated_at   TEXT DEFAULT (datetime('now')),
            orchestrator TEXT NOT NULL DEFAULT 'laforge',
            executor     TEXT NOT NULL DEFAULT 'any',
            title        TEXT NOT NULL,
            description  TEXT NOT NULL,
            task_type    TEXT DEFAULT 'generic',
            priority     INTEGER DEFAULT 5,
            plan         TEXT DEFAULT '[]',
            status       TEXT DEFAULT 'pending',
            results      TEXT DEFAULT '[]',
            forge_verdict TEXT DEFAULT '',
            forge_notes   TEXT DEFAULT '',
            rag_context  TEXT DEFAULT '',
            meta         TEXT DEFAULT '{}',
            sequence_id  TEXT,
            session_id   TEXT DEFAULT ''
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON agent_tasks(status)")
    con.commit()
    con.close()
    return db


def _make_tasks_db(tmp_path: Path) -> Path:
    """Créer la base tasks.db isolée de l'exécuteur (schéma historique migré ensuite)."""
    db = tmp_path / "tasks_executor_nr_test.db"
    con = sqlite3.connect(str(db))
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id               TEXT PRIMARY KEY,
            created_at       TEXT,
            updated_at       TEXT,
            agent            TEXT,
            executor         TEXT,
            job_id           TEXT,
            title            TEXT,
            description      TEXT,
            task_type        TEXT DEFAULT 'generic',
            priority         INTEGER DEFAULT 5,
            status           TEXT DEFAULT 'pending',
            result           TEXT DEFAULT '',
            results          TEXT DEFAULT '[]',
            idempotency_key  TEXT
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
    con.commit()
    con.close()
    return db


@pytest.fixture(autouse=True)
def isolate_dbs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isoler chaque test avec des bases temporaires sous tmp_path (jamais la vraie tasks.db)."""
    db_tb = _make_tmp_db(tmp_path)
    db_et = _make_tasks_db(tmp_path)

    monkeypatch.setattr(tb, "_DB_PATH", db_tb)
    monkeypatch.setattr(et, "TASKS_DB", db_et)
    monkeypatch.setattr(et, "_publier_tache", lambda *a, **k: None)
    monkeypatch.setattr(et, "_creation_processus", lambda pid: 1234.5)
    monkeypatch.setattr(
        et,
        "_verifier_admission_lourdeur",
        # 17/12 : `valider` (passe par _reclamer depuis le 28/11) faisait echouer ce faux (TypeError) -- signature alignee
        lambda conn, tid, ag, description=None, taille=None, **_k: (True, None, {"lourdeur": "legere", "est_lourde": False}),
    )

    # Migration additive réelle par les fonctions de production (idempotente)
    tb.ensure_schema()
    con_et = sqlite3.connect(str(db_et))
    try:
        et.ensure_lease_schema(con_et)
        et.ensure_lourdeur_schema(con_et)
        et.ensure_next_retry_schema(con_et)
    finally:
        con_et.close()

    yield


def test_idempotency_key_conflict(isolate_dbs, tmp_path):
    """Deux create_task avec la même idempotency_key ne doivent produire qu'une seule tâche."""
    from app.forge_task_bus import create_task

    key = "clé-test-idempotence"
    t1 = create_task(
        title="Tâche 1",
        description="Description de la tâche 1",
        idempotency_key=key,
    )
    assert t1["idempotency_key"] == key

    t2 = create_task(
        title="Tâche 2",
        description="Description de la tâche 2",
        idempotency_key=key,
    )
    # Même clé → même tâche, pas de doublon
    assert t1["id"] == t2["id"], "Même clé d'idempotence doit retourner la tâche existante"
    assert t1["title"] == t2["title"]

    # Vérifier en DB : une seule ligne avec cette clé
    con = sqlite3.connect(str(tb._DB_PATH))
    try:
        count = con.execute(
            "SELECT COUNT(*) FROM agent_tasks WHERE idempotency_key=? AND idempotency_key IS NOT NULL",
            (key,),
        ).fetchone()[0]
        assert count == 1, f"Expected 1 task with key {key}, found {count}"
    finally:
        con.close()


def test_retry_immediate_blocked_by_next_retry_at(isolate_dbs, tmp_path):
    """Un claim immédiat sans attendre next_retry_at doit être rejeté ; la tâche reste en pending."""
    from tools.forge_task_executor import _fetch_batch_brut, _reclamer

    conn = sqlite3.connect(str(et.TASKS_DB))
    conn.row_factory = sqlite3.Row
    try:
        # Insérer une tâche avec next_retry_at dans le futur
        futur_iso = _time.strftime("%Y-%m-%dT%H:%M:%S", _time.localtime(_time.time() + 30))
        task_id = "test_retry_task"
        conn.execute(
            "INSERT INTO tasks (id, agent, description, status, next_retry_at) VALUES (?, ?, ?, 'pending', ?)",
            (task_id, "ANTIGRAVITY", "tache en backoff", futur_iso),
        )
        conn.commit()

        row = conn.execute("SELECT next_retry_at FROM tasks WHERE id=?", (task_id,)).fetchone()
        assert row is not None, "Tâche insérée doit exister"
        next_retry_str = row[0]

        now_ts = _time.time()
        echeance = _time.mktime(_time.strptime(str(next_retry_str)[:19].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S"))
        assert now_ts < echeance, "next_retry_at doit être dans le futur"

        # Le batch brut ne sélectionne pas une tâche dont next_retry_at est futur
        batch_ids = [r[0] for r in _fetch_batch_brut(conn, "ANTIGRAVITY")]
        assert task_id not in batch_ids

        # Dans _reclamer, si next_retry_at est dans le futur, le claim doit retourner False
        claimed = _reclamer(conn, task_id, "ANTIGRAVITY", None, enforce=False)
        assert claimed is False, "_reclamer doit refuser une tâche avant next_retry_at"

        statut = conn.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
        assert statut == "pending", "La tâche doit rester pending avant next_retry_at"
    finally:
        conn.close()


def test_schema_has_idempotency_key(isolate_dbs, tmp_path):
    """Le schéma agent_tasks doit contenir la colonne idempotency_key (migration additive idempotente)."""
    # Ré-exécuter ensure_schema() vérifie l'idempotence de la migration additive
    tb.ensure_schema()
    con = sqlite3.connect(str(tb._DB_PATH))
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(agent_tasks)").fetchall()}
        assert "idempotency_key" in cols, "La colonne idempotency_key doit exister dans agent_tasks"
        idx_names = {r[1] for r in con.execute("PRAGMA index_list(agent_tasks)").fetchall()}
        assert "idx_agent_tasks_idempotency_key" in idx_names
    finally:
        con.close()


def test_schema_has_next_retry_at(isolate_dbs, tmp_path):
    """Le schéma tasks doit contenir la colonne next_retry_at (migration additive idempotente)."""
    con = sqlite3.connect(str(et.TASKS_DB))
    try:
        # Appel répété : idempotent, ne lève pas
        et.ensure_next_retry_schema(con)
        cols = {r[1] for r in con.execute("PRAGMA table_info(tasks)").fetchall()}
        assert "next_retry_at" in cols, "La colonne next_retry_at doit exister dans tasks"
    finally:
        con.close()


def test_create_task_without_key_works(isolate_dbs, tmp_path):
    """create_task sans idempotency_key doit toujours fonctionner normalement (plusieurs NULL autorisés)."""
    from app.forge_task_bus import create_task

    t = create_task(
        title="Tâche sans clé",
        description="Description normale",
    )
    assert t["id"] is not None
    assert t["title"] == "Tâche sans clé"
    assert t["status"] == "pending"
    assert t.get("idempotency_key") is None

    # Une seconde tâche sans clé doit être créée distinctement (NULL non conflictuel)
    t2 = create_task(
        title="Autre tâche sans clé",
        description="Description 2",
    )
    assert t2["id"] != t["id"]
    assert t2.get("idempotency_key") is None


def test_retry_after_deadline_allows_claim(isolate_dbs, tmp_path):
    """Après l'échéance next_retry_at, le claim doit être autorisé et `_mark_done(..., ok=False)` pose un recul borné."""
    from tools.forge_task_executor import _fetch_batch_brut, _mark_done, _reclamer

    conn = sqlite3.connect(str(et.TASKS_DB))
    conn.row_factory = sqlite3.Row
    try:
        # Insérer une tâche avec next_retry_at dans le passé (déjà écoulé)
        passe_iso = _time.strftime("%Y-%m-%dT%H:%M:%S", _time.localtime(_time.time() - 60))
        task_id = "test_retry_past"
        conn.execute(
            "INSERT INTO tasks (id, agent, description, status, next_retry_at) VALUES (?, ?, ?, 'pending', ?)",
            (task_id, "ANTIGRAVITY", "tache prete au reessai", passe_iso),
        )
        conn.commit()

        row = conn.execute("SELECT next_retry_at FROM tasks WHERE id=?", (task_id,)).fetchone()
        assert row is not None, "Tâche insérée doit exister"
        next_retry_str = row[0]

        now_ts = _time.time()
        echeance = _time.mktime(_time.strptime(str(next_retry_str)[:19].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S"))
        assert now_ts > echeance, "next_retry_at doit être dans le passé (déjà écoulé)"

        # Éligible dans le batch et réclamable via _reclamer
        batch_ids = [r[0] for r in _fetch_batch_brut(conn, "ANTIGRAVITY")]
        assert task_id in batch_ids

        claimed = _reclamer(conn, task_id, "ANTIGRAVITY", None, enforce=False)
        assert claimed is True, "_reclamer doit autoriser le claim après next_retry_at"

        row_after = conn.execute("SELECT status, next_retry_at FROM tasks WHERE id=?", (task_id,)).fetchone()
        assert row_after["status"] == "running"
        assert row_after["next_retry_at"] is None

        # Échec via _mark_done : pose un next_retry_at borné dans le futur
        _mark_done(conn, task_id, "erreur transitoire", ok=False)
        row_failed = conn.execute("SELECT status, next_retry_at FROM tasks WHERE id=?", (task_id,)).fetchone()
        assert row_failed["status"] == "failed"
        assert row_failed["next_retry_at"] is not None
        retry_ts = _time.mktime(
            _time.strptime(str(row_failed["next_retry_at"])[:19].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S")
        )
        assert _time.time() - 2 <= retry_ts <= _time.time() + et._RETRY_MAX_DELAY_S + 5
    finally:
        conn.close()

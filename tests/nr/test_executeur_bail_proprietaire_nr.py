"""NR du lot 1A : propriétaire prouvé, bail renouvelé et balayage unique."""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as E  # noqa: E402

T1 = "job_bail_1a"
NOW = time.mktime((2026, 11, 19, 12, 0, 0, 0, 0, -1))


@pytest.fixture
def banc(tmp_path, monkeypatch):
    db = tmp_path / "tasks.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, result TEXT, "
        "updated_at TEXT, created_at TEXT, lease_until TEXT, attempt INTEGER DEFAULT 0, "
        "checkpoint TEXT DEFAULT '{}', progress_at TEXT, garde INTEGER DEFAULT 0, "
        "exec_pid INTEGER, exec_cree REAL, cause_echec TEXT, depend_de TEXT)"
    )
    conn.execute(
        "INSERT INTO tasks (id,agent,status,result,updated_at,created_at,checkpoint) "
        "VALUES (?,?,?,?,?,?,?)",
        (T1, "ANTIGRAVITY", "pending", "", "2000-01-01T00:00:00", "2000-01-01T00:00:00", '{"step":2}'),
    )
    conn.commit()
    conn.close()

    def db_conn():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(E, "TASKS_DB", db)
    monkeypatch.setattr(E, "_db", db_conn)
    monkeypatch.setattr(E, "_publier_tache", lambda *a, **k: None)
    monkeypatch.setattr(E, "_autoriser_reclamation", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(E, "_creation_processus", lambda pid: 1234.5)
    monkeypatch.setattr(E.time, "time", lambda: NOW)
    monkeypatch.setattr(E, "_vivacite_processus", lambda pid, cree: False)
    return db, db_conn


def _row(db):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        return dict(c.execute("SELECT * FROM tasks WHERE id=?", (T1,)).fetchone())
    finally:
        c.close()


def _stale(db, *, status="running", lease="2000-01-01T00:00:00", pid=987654):
    c = sqlite3.connect(db)
    c.execute(
        "UPDATE tasks SET status=?, lease_until=?, progress_at='2000-01-01T00:00:00', "
        "exec_pid=?, exec_cree=1234.5, garde=1 WHERE id=?",
        (status, lease, pid, T1),
    )
    c.commit()
    c.close()


def test_f1_tache_differee_n_est_jamais_touchee_par_le_balayeur(banc):
    """`pending` + lease_until = tache DIFFEREE (`_differer_tache` : « pas avant »), pas une reclamation orpheline
    (une reclamation passe directement `running`). Revue du 19/11 : la premisse F1 de la consigne etait fausse,
    le balayeur comptait une tentative a chaque differe echu puis envoyait la tache en file morte."""
    db, _ = banc
    _stale(db, status="pending", lease="2026-11-19T12:30:00")
    avant = dict(_row(db))

    out = E.reclaim_expired()
    row = _row(db)

    assert out["reprises"] == 0 and out["abandonnees"] == 0
    assert row["status"] == "pending"
    assert row["lease_until"] == "2026-11-19T12:30:00"
    assert row["attempt"] == avant["attempt"]
    assert (row["result"] or "") == (avant["result"] or "")
    assert row["checkpoint"] == '{"step":2}'


def test_f2_balaye_toutes_les_taches_independamment_de_l_agent_du_processus(banc):
    db, _ = banc
    _stale(db, status="running")

    # Le balayeur partagé ne reçoit pas le filtre ANTIGRAVITY/CODEX de l’exécuteur appelant.
    out = E.reclaim_expired()

    assert out["reprises"] == 1
    assert _row(db)["status"] == "pending"


def test_a_claim_pose_proprietaire_et_bail_dans_la_transaction_de_reclamation(banc, monkeypatch):
    db, db_conn = banc
    c = db_conn()
    commits = []
    c.set_trace_callback(lambda sql: commits.append(sql) if sql.strip().upper() == "COMMIT" else None)
    try:
        assert E._reclamer(c, T1, "ANTIGRAVITY", None, enforce=False)
    finally:
        c.close()

    row = _row(db)
    assert row["status"] == "running"
    assert row["exec_pid"] == os.getpid() and row["exec_cree"] == 1234.5
    assert row["lease_until"] is not None
    # Une seule validation couvre status, bail, propriétaire et lease_until.
    assert len(commits) == 1


def test_b_battement_renouvelle_un_bail_court_et_configurable(banc, monkeypatch):
    db, _ = banc
    assert E._LEASE_DURATION_S < E._LEASE_TIMEOUT_S
    # Le premier battement de delegation est synchrone, avant que le worker rende la main.
    import types

    hb = types.ModuleType("nokido_agent.app.forge_heartbeat")
    hb.beat_daemon = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_heartbeat", hb)
    monkeypatch.setattr(E, "_mon_service_superviseur", lambda: None)
    monkeypatch.setattr(E, "_PALIER_TOUTES_S", 1000)
    with E._battement_delegation("ANTIGRAVITY", T1):
        row = _row(db)
        assert row["lease_until"] == time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(NOW + E._LEASE_DURATION_S))


def test_c1_proprietaire_prouve_mort_ne_consomme_pas_attempt(banc):
    db, _ = banc
    _stale(db)

    E.reclaim_expired()
    row = _row(db)

    assert row["status"] == "pending" and row["attempt"] == 0
    assert row["lease_until"] is None and row["exec_pid"] is None
    assert row["checkpoint"] == '{"step":2}'
    assert "INTERROMPUE" in row["result"] and "2026-11-19" in row["result"]


def test_c2_bail_expire_et_progres_perime_incremente_attempt(banc, monkeypatch):
    db, _ = banc
    _stale(db)
    monkeypatch.setattr(E, "_vivacite_processus", lambda pid, cree: True)

    E.reclaim_expired()

    assert _row(db)["status"] == "pending"
    assert _row(db)["attempt"] == 1


def test_c3_progres_frais_protege_les_anciens_executeurs_et_vivacite_inconnue(banc, monkeypatch):
    db, _ = banc
    c = sqlite3.connect(db)
    c.execute("UPDATE tasks SET status='running', lease_until='2000-01-01T00:00:00', progress_at='2099-01-01T00:00:00', exec_pid=99 WHERE id=?", (T1,))
    c.commit()
    c.close()
    E.reclaim_expired()
    assert _row(db)["status"] == "running"

    c = sqlite3.connect(db)
    c.execute("UPDATE tasks SET lease_until='2099-01-01T00:00:00', progress_at='2000-01-01T00:00:00' WHERE id=?", (T1,))
    c.commit()
    c.close()
    monkeypatch.setattr(E, "_vivacite_processus", lambda pid, cree: None)
    E.reclaim_expired()
    assert _row(db)["status"] == "running"


@pytest.mark.parametrize(
    ("attempt", "garde", "cause"),
    [(E._LEASE_MAX_ATTEMPTS, 1, "lease_attempts_exhausted"), (0, getattr(E, "_LEASE_MAX_CLAIMS", 8), "lease_claims_exhausted")],
)
def test_d_plafond_attempts_ou_garde_envoie_en_file_morte(banc, attempt, garde, cause, monkeypatch):
    db, _ = banc
    c = sqlite3.connect(db)
    c.execute(
        "UPDATE tasks SET status='running', lease_until='2000-01-01T00:00:00', progress_at='2000-01-01T00:00:00', "
        "exec_pid=99, attempt=?, garde=? WHERE id=?",
        (attempt, garde, T1),
    )
    c.commit()
    c.close()
    monkeypatch.setattr(E, "_vivacite_processus", lambda pid, cree: True)

    E.reclaim_expired()
    row = _row(db)
    assert row["status"] == "failed" and row["cause_echec"] == cause
    assert cause in row["result"]


def test_e_requeuter_tache_reste_le_chemin_manuel_des_taches_terminales(banc):
    db, _ = banc
    c = sqlite3.connect(db)
    c.execute("UPDATE tasks SET status='failed', cause_echec='provider_error', lease_until='2099-01-01T00:00:00', "
              "exec_pid=99, exec_cree=12 WHERE id=?", (T1,))
    c.commit()
    c.close()

    out = E.requeuter_tache(T1, "reprise manuelle")

    assert out["ok"] is True
    row = _row(db)
    assert row["status"] == "pending" and row["attempt"] == 1
    assert row["cause_echec"] == "provider_error"
    assert row["lease_until"] is None and row["exec_pid"] is None and row["exec_cree"] is None

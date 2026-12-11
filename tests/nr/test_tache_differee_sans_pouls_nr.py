"""NR 21/11 : une tache DIFFEREE (aucun modele servable, `_differer_tache`) ne doit pas sembler tenue ni vivante.

Mesure : la moisson job_5a2577ad est restee `pending` 70 min (09 h 58 -> 11 h 05, aucun modele AGY servable) avec un
`exec_pid` pose et un `progress_at` rafraichi a chaque cycle (claim puis report) : lue comme « AGY travaille ».
Constitution : SIGNAL != PREUVE DE VIE. Contrat : apres le report, la tache est `pending`, sans processus ni pouls
(exec_pid, exec_cree, progress_at a NULL), son delai pose (lease_until) et son historique (created_at) intact.
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "tools", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_task_executor as fte  # noqa: E402


def _base():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT, created_at TEXT, lease_until TEXT, "
                 "exec_pid INTEGER, exec_cree REAL, progress_at TEXT)")
    conn.execute("INSERT INTO tasks VALUES ('t1', 'running', '2026-11-21T09:58:15', NULL, 25736, 1795251500.0, "
                 "'2026-11-21T10:24:00')")
    conn.commit()
    return conn


def test_tache_differee_rendue_sans_processus_ni_pouls():
    conn = _base()
    fte._differer_tache(conn, "t1", delai_s=120)
    st, cree, bail, pid, pid_cree, pouls = conn.execute(
        "SELECT status, created_at, lease_until, exec_pid, exec_cree, progress_at FROM tasks WHERE id='t1'").fetchone()
    assert st == "pending"
    assert cree == "2026-11-21T09:58:15", "l'historique ne doit jamais etre reecrit"
    assert bail, "le delai de report doit etre pose"
    assert pid is None and pid_cree is None, "une tache differee n'est tenue par aucun processus"
    assert pouls is None, "une tache differee ne doit pas porter un pouls frais (signal != preuve de vie)"


def test_schema_sans_colonnes_de_pouls_reste_supporte():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT, created_at TEXT, lease_until TEXT)")
    conn.execute("INSERT INTO tasks VALUES ('t2', 'pending', '2026-11-21T09:00:00', NULL)")
    fte._differer_tache(conn, "t2", delai_s=60)
    assert conn.execute("SELECT status FROM tasks WHERE id='t2'").fetchone()[0] == "pending"

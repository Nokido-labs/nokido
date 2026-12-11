"""NR 23/11 -- une tache CANCELLED (ou FAILED/ERR_*) ne sort jamais `done`.

Constitution semantique : REQUESTED != ACHIEVED. Une annulation ou un echec
applicatif ne doit pas etre lu comme un succes de transport.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import types
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_jobid as J  # noqa: E402
import nokido_agent.app.forge_separation as S  # noqa: E402
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402

TID = "job_test_cancelled_pas_done"


def _soi(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, status TEXT, result TEXT, job_id TEXT, "
              "from_agent TEXT, updated_at TEXT)")
    c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?)", (TID, "d", "ANTIGRAVITY", "running", "", TID, "", ""))
    c.commit()
    c.close()
    return types.SimpleNamespace(_task_db=lambda: sqlite3.connect(db), root=tmp_path), db


def _rendre(tmp_path, monkeypatch, resultat, status_initial="running"):
    monkeypatch.setattr(J, "load_job", lambda jid: None)
    monkeypatch.setattr(S, "enforce_separation", lambda *a, **k: (True, ""))
    soi, db = _soi(tmp_path)
    # remet le statut initial si besoin
    c = sqlite3.connect(db)
    c.execute("UPDATE tasks SET status=? WHERE id=?", (status_initial, TID))
    c.commit()
    c.close()
    rep = json.loads(asyncio.run(ToolRegistry.handle_task_result(soi, {"task_id": TID, "result": resultat},
                                                                  "CLAUDE", 1)))
    c = sqlite3.connect(db)
    en_base = c.execute("SELECT status FROM tasks WHERE id=?", (TID,)).fetchone()[0]
    c.close()
    return rep, en_base


def test_cancelled_n_est_pas_done(tmp_path, monkeypatch):
    env = json.dumps({"intent": "OK_DONE", "status_code": "CANCELLED", "pointer_ref": "log@x"})
    rep, en_base = _rendre(tmp_path, monkeypatch, env)
    assert en_base == "cancelled", en_base
    assert rep["status"] == en_base, rep
    assert rep["status"] != "done"


def test_failed_n_est_pas_done(tmp_path, monkeypatch):
    env = json.dumps({"intent": "ERR_INTERNAL", "status_code": "FAILURE", "pointer_ref": "log@x"})
    rep, en_base = _rendre(tmp_path, monkeypatch, env)
    assert en_base == "failed", en_base
    assert rep["status"] == en_base, rep
    assert rep["status"] != "done"


def test_status_code_cancelled_minuscule(tmp_path, monkeypatch):
    env = json.dumps({"status_code": "cancelled"})
    rep, en_base = _rendre(tmp_path, monkeypatch, env)
    assert en_base == "cancelled", en_base
    assert rep["status"] != "done"


def test_base_cancelled_reste_cancelled_sans_succes(tmp_path, monkeypatch):
    env = "texte libre sans succes"
    rep, en_base = _rendre(tmp_path, monkeypatch, env, status_initial="cancelled")
    assert en_base == "cancelled", en_base
    assert rep["status"] != "done"

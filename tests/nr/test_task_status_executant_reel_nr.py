"""NR : `task action=status` expose `executant_reel` sans regression sur les bases sans `reaffectations`."""
from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import types
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_jobid as J  # noqa: E402
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402

TID = "job_exec_reel_1"


def _db_sans_reaffectations(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute(
        "CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, status TEXT, result TEXT, job_id TEXT, "
        "from_agent TEXT)"
    )
    c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?)", (TID, "d", "OPENCODE_GLM", "running", "", TID, "CLAUDE"))
    c.commit()
    c.close()
    return types.SimpleNamespace(_task_db=lambda: sqlite3.connect(db))


def _db_avec_reaffectations(tmp_path, reaff_val):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute(
        "CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, status TEXT, result TEXT, job_id TEXT, "
        "from_agent TEXT, reaffectations TEXT)"
    )
    c.execute(
        "INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?)",
        (TID, "d", "OPENCODE_GLM", "running", "", TID, "CLAUDE", reaff_val),
    )
    c.commit()
    c.close()
    return types.SimpleNamespace(_task_db=lambda: sqlite3.connect(db))


def test_executant_reel_sans_colonne_reaffectations_rend_inconnu(tmp_path, monkeypatch):
    monkeypatch.setattr(J, "load_job", lambda jid: None)
    rep = json.loads(asyncio.run(ToolRegistry.handle_task_status(_db_sans_reaffectations(tmp_path), {"task_id": TID}, "CLAUDE", 1)))
    assert rep["executant_reel"] == "INCONNU"
    assert rep["status"] == "running"


def test_executant_reel_avec_reaffectation_rend_dernier_agent(tmp_path, monkeypatch):
    monkeypatch.setattr(J, "load_job", lambda jid: None)
    reaff = json.dumps([{"de": "OPENCODE_GLM", "vers": "ANTIGRAVITY"}])
    rep = json.loads(asyncio.run(ToolRegistry.handle_task_status(_db_avec_reaffectations(tmp_path, reaff), {"task_id": TID}, "CLAUDE", 1)))
    assert rep["executant_reel"] == "ANTIGRAVITY"


def test_executant_reel_sans_reaffectation_rend_agent_initial(tmp_path, monkeypatch):
    monkeypatch.setattr(J, "load_job", lambda jid: None)
    rep = json.loads(asyncio.run(ToolRegistry.handle_task_status(_db_avec_reaffectations(tmp_path, "[]"), {"task_id": TID}, "CLAUDE", 1)))
    assert rep["executant_reel"] == "OPENCODE_GLM"

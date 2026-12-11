"""NR 21/11 -- `task action=result` rend le statut REELLEMENT ecrit en base, jamais « done » en dur.

Mesure : job_0cee27c1 clos par une enveloppe ERR_TEST_FAIL/FAILURE -> tasks.db `failed` (correct), mais la reponse de
l'outil disait `"status": "done"` (app/forge_mcp_registry.py, retour de handle_task_result code en dur). Un appelant
qui lit la reponse croit a un succes : faux calme (REQUESTED != ACHIEVED, constitution semantique).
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

TID = "job_test_2_antigravity_handoff_next"


def _soi(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, status TEXT, result TEXT, job_id TEXT, "
              "from_agent TEXT, updated_at TEXT)")
    c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?)", (TID, "d", "ANTIGRAVITY", "running", "", TID, "", ""))
    c.commit()
    c.close()
    return types.SimpleNamespace(_task_db=lambda: sqlite3.connect(db), root=tmp_path), db


def _rendre(tmp_path, monkeypatch, resultat):
    monkeypatch.setattr(J, "load_job", lambda jid: None)
    monkeypatch.setattr(S, "enforce_separation", lambda *a, **k: (True, ""))
    soi, db = _soi(tmp_path)
    rep = json.loads(asyncio.run(ToolRegistry.handle_task_result(soi, {"task_id": TID, "result": resultat},
                                                                 "CLAUDE", 1)))
    c = sqlite3.connect(db)
    en_base = c.execute("SELECT status FROM tasks WHERE id=?", (TID,)).fetchone()[0]
    c.close()
    return rep, en_base


def test_enveloppe_d_echec_rendue_failed_comme_en_base(tmp_path, monkeypatch):
    env = json.dumps({"intent": "ERR_TEST_FAIL", "status_code": "FAILURE", "pointer_ref": "log@15:58 KO"})
    rep, en_base = _rendre(tmp_path, monkeypatch, env)
    assert en_base == "failed"
    assert rep["status"] == en_base, rep


def test_succes_rendu_done_comme_en_base(tmp_path, monkeypatch):
    env = json.dumps({"intent": "OK_DONE", "status_code": "SUCCESS", "pointer_ref": "commit abc"})
    rep, en_base = _rendre(tmp_path, monkeypatch, env)
    assert rep["status"] == en_base, rep

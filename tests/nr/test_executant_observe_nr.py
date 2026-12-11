"""NR proprioception lot 2 : `executant_reel` = l'exécutant OBSERVÉ (écrit au démarrage réel), jamais le décidé.
Hermétique : base SQLite factice."""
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
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402
import forge_task_executor as TE  # noqa: E402

TID = "job_obs_1"
REAFF = json.dumps([{"de": "CODEX", "vers": "CLAUDE_HEADLESS_OAUTH"}])


def _db(tmp_path, observe=None, avec_colonne=True):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, status TEXT, result TEXT, job_id TEXT, "
              "from_agent TEXT, reaffectations TEXT" + (", executant_observe TEXT" if avec_colonne else "") + ")")
    if avec_colonne:
        c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?)",
                  (TID, "d", "CLAUDE_HEADLESS_OAUTH", "pending", "", TID, "CLAUDE", REAFF, observe))
    else:
        c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?)",
                  (TID, "d", "CLAUDE_HEADLESS_OAUTH", "pending", "", TID, "CLAUDE", REAFF))
    c.commit()
    c.close()
    return db


def _statut(db, monkeypatch):
    monkeypatch.setattr(J, "load_job", lambda jid: None)
    fake = types.SimpleNamespace(_task_db=lambda: sqlite3.connect(db))
    return json.loads(asyncio.run(ToolRegistry.handle_task_status(fake, {"task_id": TID}, "CLAUDE", 1)))


def test_reaffectee_jamais_demarree_rend_inconnu_et_dit_le_decide(tmp_path, monkeypatch):
    rep = _statut(_db(tmp_path), monkeypatch)
    assert rep["executant_reel"] == "INCONNU"
    assert rep["execute_decide"] == "CLAUDE_HEADLESS_OAUTH"


def test_reaffectee_puis_demarree_par_x_rend_x(tmp_path, monkeypatch):
    obs = json.dumps({"surface": "X", "pid": 42, "quand": "2026-11-21T10:00:00"})
    rep = _statut(_db(tmp_path, observe=obs), monkeypatch)
    assert rep["executant_reel"] == "X"


def test_base_sans_la_colonne_ne_leve_pas(tmp_path, monkeypatch):
    rep = _statut(_db(tmp_path, avec_colonne=False), monkeypatch)
    assert rep["executant_reel"] == "CLAUDE_HEADLESS_OAUTH"  # base ancienne : lecture historique, sans exception
    assert rep["status"] == "pending"


def test_demarrage_reel_ecrit_l_observe_sans_toucher_au_statut(tmp_path):
    db = _db(tmp_path, avec_colonne=False)  # base ancienne : la colonne est ajoutee sans exception
    c = sqlite3.connect(db)
    c.execute("UPDATE tasks SET status='running'")
    TE._enregistrer_executant_observe(c, TID, "CLAUDE_HEADLESS_OAUTH")
    c.commit()
    st, obs = c.execute("SELECT status, executant_observe FROM tasks WHERE id=?", (TID,)).fetchone()
    c.close()
    d = json.loads(obs)
    assert st == "running"
    assert d["surface"] == "CLAUDE_HEADLESS_OAUTH" and isinstance(d["pid"], int) and d["quand"]

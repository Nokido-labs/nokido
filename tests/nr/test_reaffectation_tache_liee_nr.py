# -*- coding: utf-8 -*-
"""NR R11-A : reaffectation = acte explicite, lie et chaine (DELEG-REAFF-001, 003, 004).

Base et journal temporaires. Rouges sur l'ancien code : `remplace` n'existait pas, `reaffecter` rendait False.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_mcp_registry as R  # noqa: E402
from app.forge_mcp_registry import ToolRegistry  # noqa: E402

SCHEMA = ("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT DEFAULT 'pending', "
          "result TEXT, created_at TEXT, updated_at TEXT, job_id TEXT, from_agent TEXT, from_ring INTEGER)")


@pytest.fixture
def reg(tmp_path, monkeypatch):
    import nokido_agent.app.forge_jobid as J
    import nokido_agent.app.forge_db_path as DBPath
    import nokido_agent.app.forge_message_frame as MF
    sb = tmp_path / "sandbox"
    sb.mkdir()
    db = sb / "tasks.db"
    c = sqlite3.connect(str(db))
    c.execute(SCHEMA)
    c.commit()
    c.close()
    m2m = sb / "m2m.db"

    def _open_m2m():
        k = sqlite3.connect(str(m2m))
        k.execute("CREATE TABLE IF NOT EXISTS agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
                  "correlation_id TEXT, method TEXT, payload TEXT, status TEXT, created_at TEXT)")
        return k

    monkeypatch.setattr(DBPath, "open_m2m", _open_m2m)
    monkeypatch.setattr(MF.INBOX, "push", lambda f: None)
    monkeypatch.setattr(J, "persist_job", lambda ctx: None)
    monkeypatch.setattr(J, "load_job", lambda jid: None)
    r = types.SimpleNamespace(root=tmp_path, _task_db=lambda: sqlite3.connect(str(db)),
                              _avertissement_agent=lambda ag: None,
                              _ring_delegant=lambda x: max(0, min(4, int(x))),
                              _reveiller_executeur_de=lambda ag: None)
    r._lien_reaffectation = lambda t, j: ToolRegistry._lien_reaffectation(r, t, j)
    r.db = db
    r.journal = sb / R.JOURNAL_TACHES
    return r


def _assign(reg, **kw):
    args = {"agent": "CODEX", "task": "consigne " + kw.get("task_id", "x")}
    args.update(kw)
    return json.loads(asyncio.run(ToolRegistry.handle_task_assign(reg, args, "CLAUDE", 1)))


def _status(reg, tid):
    return json.loads(asyncio.run(ToolRegistry.handle_task_status(reg, {"task_id": tid}, "CLAUDE", 1)))


def _statut_db(reg, tid):
    c = sqlite3.connect(str(reg.db))
    try:
        return c.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()
    finally:
        c.close()


def test_lien_bidirectionnel(reg):
    assert _assign(reg, task_id="A")["ok"]
    r = _assign(reg, task_id="B", remplace="A", motif="session morte")
    assert r["ok"], r
    a, b = _status(reg, "A"), _status(reg, "B")
    assert a["status"] == "superseded" and a["remplacee_par"] == "B"
    assert b["remplace"] == "A" and b["status"] == "pending"
    assert a["motif_reaffectation"] == "session morte" and a["reaff_auteur"] == "CLAUDE"
    assert a["reaff_ts"] and len(a["sha12_consigne_ancienne"]) == 12 and len(a["sha12_consigne_nouvelle"]) == 12
    assert _statut_db(reg, "A") == ("superseded",)  # jamais supprimee


def test_trois_refus_dits(reg):
    _assign(reg, task_id="A")
    inconnu = _assign(reg, task_id="B", remplace="ZZZ", motif="m")
    sans_motif = _assign(reg, task_id="B", remplace="A")
    assert not inconnu["ok"] and "inconnue" in inconnu["error"]
    assert not sans_motif["ok"] and "motif" in sans_motif["error"]
    c = sqlite3.connect(str(reg.db))
    c.execute("UPDATE tasks SET status='done' WHERE id='A'")
    c.commit()
    c.close()
    terminal = _assign(reg, task_id="B", remplace="A", motif="m")
    assert not terminal["ok"] and "terminale" in terminal["error"]
    assert _statut_db(reg, "B") is None  # aucun effet de bord


def test_chaine_reconstruite_depuis_le_seul_journal(reg):
    _assign(reg, task_id="A")
    _assign(reg, task_id="B", remplace="A", motif="m1")
    _assign(reg, task_id="C", remplace="B", motif="m2")
    reg.db.unlink()  # le journal seul
    for depart in ("A", "B", "C"):
        assert R.chaine_reaffectations(reg.journal, depart) == ["A", "B", "C"]
    e = [json.loads(x) for x in reg.journal.read_text(encoding="utf-8").splitlines()]
    assert [x["type"] for x in e] == ["assign", "reaffect", "reaffect"] and e[0]["prev_hash"] == ""


def test_ligne_alteree_detectee(reg):
    _assign(reg, task_id="A")
    _assign(reg, task_id="B", remplace="A", motif="m1")
    _assign(reg, task_id="C", remplace="B", motif="m2")
    assert R.verifier_journal_taches(reg.journal)["ok"]
    lignes = reg.journal.read_text(encoding="utf-8").splitlines()
    lignes[1] = lignes[1].replace("m1", "mX")
    reg.journal.write_bytes(("\n".join(lignes) + "\n").encode("utf-8"))
    v = R.verifier_journal_taches(reg.journal)
    assert not v["ok"] and v["rupture"] == 3
    with pytest.raises(ValueError):
        R.chaine_reaffectations(reg.journal, "A")


def test_goap_reaffecter_produit_le_lien(reg, tmp_path):
    import forge_goap_cycle_vie as G
    _assign(reg, task_id="A")
    te = types.SimpleNamespace(_db=lambda: sqlite3.connect(str(reg.db)), ROOT=tmp_path,
                               TASKS_DB=str(reg.db))
    ok = G._Reel(te, {"id": "A", "agent": "CODEX"}).reaffecter({}, "MORTE")
    assert ok is True
    a = _status(reg, "A")
    assert a["status"] == "superseded" and a["remplacee_par"]
    assert _status(reg, a["remplacee_par"])["remplace"] == "A"
    ev = [json.loads(x) for x in reg.journal.read_text(encoding="utf-8").splitlines()]
    assert ev[-1]["type"] == "reaffect" and ev[-1]["author"] == "goap_cycle_vie"
    assert R.verifier_journal_taches(reg.journal)["ok"]

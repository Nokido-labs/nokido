# -*- coding: utf-8 -*-
"""NR DELEG-REAFF-002 : une tache `superseded` ne livre plus (executeur : aucun commit ; merge gate : REFUSE)."""
import importlib
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _base(tmp_path, status, remplacee_par=None):
    f = tmp_path / "tasks.db"
    c = sqlite3.connect(str(f))
    c.execute("CREATE TABLE tasks (id TEXT, status TEXT, remplacee_par TEXT, description TEXT, result TEXT,"
              " attempt INTEGER, updated_at TEXT)")
    c.execute("INSERT INTO tasks (id, status, remplacee_par, description) VALUES ('t1', ?, ?, '')",
              (status, remplacee_par))
    c.commit()
    c.close()
    return f


def _executeur(monkeypatch, f):
    m = importlib.import_module("forge_task_executor")

    def _db():
        c = sqlite3.connect(str(f))
        c.row_factory = sqlite3.Row
        return c
    monkeypatch.setattr(m, "_db", _db)
    return m


def test_executeur_superseded_ne_committe_pas(tmp_path, monkeypatch):
    m = _executeur(monkeypatch, _base(tmp_path, "superseded", "t2"))
    assert m._committer_pour_agent(str(tmp_path), "t1", "fait", "codex") is None
    assert m._remplacante_de("t1") == "t2"


def test_executeur_superseded_ne_rend_pas_done(tmp_path, monkeypatch):
    f = _base(tmp_path, "superseded", "t2")
    m = _executeur(monkeypatch, f)
    m._mark_done(m._db(), "t1", "ok", True)
    c = sqlite3.connect(str(f))
    assert c.execute("SELECT status FROM tasks WHERE id='t1'").fetchone()[0] == "superseded"


def test_executeur_tache_normale_inchangee(tmp_path, monkeypatch):
    m = _executeur(monkeypatch, _base(tmp_path, "running"))
    assert m._remplacante_de("t1") is None


def _gate(monkeypatch, f, message):
    g = importlib.import_module("forge_merge_gate")
    monkeypatch.setattr(g, "TASKS_DB", f)

    def faux(args, cwd=None, **_kw):
        if args[:2] == ["show", "-s"]:
            return 0, message, ""
        if "--name-only" in args:
            return 0, "app/a.py", ""
        return 0, "", ""
    monkeypatch.setattr(g, "_git", faux)
    return g


def test_merge_gate_refuse_sha_d_une_tache_superseded(tmp_path, monkeypatch):
    g = _gate(monkeypatch, _base(tmp_path, "superseded", "t2"), "feat\n\nTache t1, executee par x")
    r = g.reconcilier("abc", ["app/a.py"], apply=True, root=tmp_path)
    assert r["decision"] == "REFUSE" and "t2" in r["motif"] and not r["applique"]


def test_merge_gate_tache_normale_inchangee(tmp_path, monkeypatch):
    g = _gate(monkeypatch, _base(tmp_path, "completed"), "feat\n\nTache t1, executee par x")
    r = g.reconcilier("abc", ["app/a.py"], apply=False, root=tmp_path)
    assert r["decision"].startswith("DRY-RUN")


def test_merge_gate_tache_introuvable_inchangee_mais_dite(tmp_path, monkeypatch):
    g = _gate(monkeypatch, _base(tmp_path, "completed"), "feat\n\nTache zz, executee par x")
    r = g.reconcilier("abc", ["app/a.py"], apply=False, root=tmp_path)
    assert r["decision"].startswith("DRY-RUN") and "task not found" in r["note_tache"]

# -*- coding: utf-8 -*-
"""NR 15/11 : un echec DECLARE (intent final ERR_*) ou constate (LIMITE_TOURS, RIEN_PRODUIT) n'est jamais `done`."""
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_task_executor as T  # noqa: E402
from forge_mcp_registry import ToolRegistry  # noqa: E402


@pytest.fixture()
def base(tmp_path, monkeypatch):
    (tmp_path / "sandbox").mkdir()
    ToolRegistry._task_db(SimpleNamespace(root=tmp_path)).close()  # init REELLE
    db = tmp_path / "sandbox" / "tasks.db"
    monkeypatch.setattr(T, "TASKS_DB", db)
    monkeypatch.setattr(T, "_publier_tache", lambda *a, **k: None)
    monkeypatch.setattr(T, "_hub_call", lambda *a, **k: None)
    return db


def _clore(db, ok, detail, intent=None):
    c = sqlite3.connect(str(db))
    c.execute("INSERT INTO tasks (id, description, agent, status) VALUES ('t1','d','A','running')")
    c.commit()
    c.close()
    T._clore_delegation("t1", "tok", ok, detail, intent)
    c = sqlite3.connect(str(db))
    st = c.execute("SELECT status FROM tasks WHERE id='t1'").fetchone()[0]
    try:
        cause = c.execute("SELECT cause_echec FROM tasks WHERE id='t1'").fetchone()[0]
    except sqlite3.OperationalError:
        cause = None
    return st, cause


def test_err_internal_sans_commit_est_failed_cause_intent(base):
    d = '[effet observe] commits produits : 0 (aucun) ; fichiers non commites : 0 | {"intent":"ERR_INTERNAL","pointer_ref":"x"}'
    assert _clore(base, True, d, "ERR_INTERNAL") == ("failed", "ERR_INTERNAL")


def test_err_internal_lu_dans_le_rendu_sans_param(base):
    d = '[effet observe] commits produits : 0 (aucun) ; fichiers non commites : 0 | blabla\n{"intent":"ERR_INTERNAL","pointer_ref":"x"}'
    assert _clore(base, True, d) == ("failed", "ERR_INTERNAL")


def test_limite_tours_failed(base):
    d = "[effet observe] commits produits : 0 ; [LIMITE TOURS] error_max_turns | rien"
    assert _clore(base, True, d) == ("failed", "LIMITE_TOURS")


def test_rien_produit_failed(base):
    d = "[RIEN PRODUIT] (RIEN_PRODUIT) ni commit ni fichier | fait"
    assert _clore(base, True, d)[0] == "failed"


def test_derniere_ligne_illisible_cause_illisible(base):
    d = "[effet observe] commits produits : 0 (aucun) ; fichiers non commites : 0 | texte sans intent"
    assert _clore(base, True, d) == ("failed", "ILLISIBLE")


def test_ok_done_avec_commit_reste_done(base):
    d = '[effet observe] commits produits : 1 (a..b) ; fichiers non commites : 0 | {"intent":"OK_DONE","pointer_ref":"x"}'
    st, cause = _clore(base, True, d, "OK_DONE")
    assert st == "completed" and not cause

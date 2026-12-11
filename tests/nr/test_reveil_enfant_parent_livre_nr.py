"""NR 21/11 -- reveil des enfants BLOQUE_PAR_DEPENDANCE quand le parent finit LIVRE par une autre voie."""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as E

pytestmark = pytest.mark.timeout(30)

AGENT = "OPENCODE_GLM"
PARENT = "job_parent_livre"
ENFANT = "job_enfant_bloque"
SCHEMA = (
    "CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT DEFAULT 'pending',"
    " result TEXT, created_at TEXT, updated_at TEXT, job_id TEXT, from_agent TEXT, depend_de TEXT,"
    " cause_echec TEXT, attempt INTEGER DEFAULT 0, checkpoint TEXT DEFAULT '{}', lease_until TEXT,"
    " progress_at TEXT, garde INTEGER DEFAULT 0, exec_pid INTEGER, exec_cree REAL)"
)


@pytest.fixture()
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("NOKIDO_BUS_TACHES", "0")
    monkeypatch.setattr(E, "TASKS_DB", tmp_path / "tasks.db")
    monkeypatch.setattr(E, "_BLOQUEES_DITES", set())
    c = sqlite3.connect(tmp_path / "tasks.db")
    c.execute(SCHEMA)
    c.commit()
    c.close()
    return tmp_path / "tasks.db"


def _tache(chemin, tid, statut, depend_de=None, cause="", result="", attempt=0, agent=AGENT):
    c = sqlite3.connect(chemin)
    c.execute(
        "INSERT INTO tasks (id, description, agent, status, result, created_at, updated_at, job_id, depend_de,"
        " cause_echec, attempt) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (tid, "consigne de " + tid, agent, statut, result, tid, tid, tid,
         json.dumps(depend_de) if depend_de else None, cause or None, attempt),
    )
    c.commit()
    c.close()


def _lire(chemin, tid):
    c = sqlite3.connect(chemin)
    try:
        return c.execute("SELECT status, result FROM tasks WHERE id=?", (tid,)).fetchone()
    finally:
        c.close()


def test_parent_livre_reveille_enfant(base):
    _tache(base, PARENT, "done", cause="", result="livre")
    _tache(base, ENFANT, "BLOQUE_PAR_DEPENDANCE", depend_de=[PARENT], result="bloque")
    E._reveiller_enfants_depends(base)
    statut, result = _lire(base, ENFANT)
    assert statut == "pending"
    assert result is not None and result.startswith("[REVEIL")


def test_parent_failed_reste_bloque(base):
    _tache(base, PARENT, "failed", cause="NON_LIVRE")
    _tache(base, ENFANT, "BLOQUE_PAR_DEPENDANCE", depend_de=[PARENT])
    E._reveiller_enfants_depends(base)
    assert _lire(base, ENFANT)[0] == "BLOQUE_PAR_DEPENDANCE"


def test_deux_parents_un_seul_livre_reste_bloque(base):
    _tache(base, "p1", "done", cause="")
    _tache(base, "p2", "failed", cause="NON_LIVRE")
    _tache(base, ENFANT, "BLOQUE_PAR_DEPENDANCE", depend_de=["p1", "p2"])
    E._reveiller_enfants_depends(base)
    assert _lire(base, ENFANT)[0] == "BLOQUE_PAR_DEPENDANCE"


def test_depend_de_illisible_reste_bloque(base):
    c = sqlite3.connect(base)
    c.execute("INSERT INTO tasks (id, description, agent, status, result, depend_de, cause_echec) VALUES (?,?,?,?,?,?,?)",
              (ENFANT, "desc", AGENT, "BLOQUE_PAR_DEPENDANCE", "bloque", "{bad json", None))
    c.commit()
    c.close()
    E._reveiller_enfants_depends(base)
    assert _lire(base, ENFANT)[0] == "BLOQUE_PAR_DEPENDANCE"


def test_idempotence_deuxieme_passage(base):
    _tache(base, PARENT, "done", cause="")
    _tache(base, ENFANT, "BLOQUE_PAR_DEPENDANCE", depend_de=[PARENT])
    E._reveiller_enfants_depends(base)
    r1 = _lire(base, ENFANT)
    E._reveiller_enfants_depends(base)
    r2 = _lire(base, ENFANT)
    assert r1 == r2
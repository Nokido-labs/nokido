"""NR : la tache de diagnostic hook_integrity arrive dans tasks.db/tasks (file LUE par l'executeur) via `hub task assign`."""
import importlib.util
import json
import sqlite3
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "tools" / "hook_integrity_check.py"
_spec = importlib.util.spec_from_file_location("hic_tache", _SRC)
hic = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hic)

PB = [{"etat": "mort", "cible": "x/hook_a.py", "detail": "absent"}]


def _db(tmp_path):
    p = tmp_path / "tasks.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE tasks(id TEXT, description TEXT, agent TEXT, status TEXT)")
    c.commit()
    c.close()
    return p


def _hub_qui_ecrit(db, appels):
    """Faux hub : comme le vrai `task assign`, il ECRIT dans tasks.db/tasks."""
    def hub(outil, args):
        appels.append((outil, args))
        c = sqlite3.connect(db)
        c.execute("INSERT INTO tasks VALUES(?,?,?,?)", ("t1", args["task"], args["agent"], "pending"))
        c.commit()
        c.close()
        return json.dumps({"ok": True, "task_id": "t1"})
    return hub


def test_tache_arrive_dans_la_table_lue_par_l_executeur(tmp_path):
    db, appels = _db(tmp_path), []
    r = hic._ouvrir_tache_diagnostic(PB, appel_hub=_hub_qui_ecrit(db, appels), tasks_db=db)
    assert r["etat"] == "OUVERTE" and r["task_id"] == "t1"
    assert appels[0][0] == "task" and appels[0][1]["action"] == "assign"
    rows = sqlite3.connect(db).execute("SELECT id, status, description FROM tasks").fetchall()
    assert len(rows) == 1 and rows[0][1] == "pending" and r["marqueur"] in rows[0][2]


def test_dedoublonnage_idempotent(tmp_path):
    db, appels = _db(tmp_path), []
    hub = _hub_qui_ecrit(db, appels)
    hic._ouvrir_tache_diagnostic(PB, appel_hub=hub, tasks_db=db)
    r2 = hic._ouvrir_tache_diagnostic(PB, appel_hub=hub, tasks_db=db)
    assert r2["etat"] == "DEJA_OUVERTE" and len(appels) == 1


def test_fail_closed_file_illisible_dit(tmp_path):
    appels = []
    r = hic._ouvrir_tache_diagnostic(PB, appel_hub=lambda o, a: appels.append(a), tasks_db=tmp_path / "absent.db")
    assert r["etat"] == "ILLISIBLE" and not appels


def test_fail_closed_hub_refuse_dit(tmp_path):
    db = _db(tmp_path)
    r = hic._ouvrir_tache_diagnostic(PB, appel_hub=lambda o, a: "ERR: 401", tasks_db=db)
    assert r["etat"] == "REFUS"


def test_aucune_voie_interdite_dans_la_source():
    src = _SRC.read_text(encoding="utf-8")
    assert "INSERT INTO" not in src and "create_task" not in src

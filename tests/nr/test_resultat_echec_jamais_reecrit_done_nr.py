"""NR : une tache close `failed` n'est jamais reecrite `done` par le hub.

Bug mesure 15-16/11 : `app/forge_mcp_registry.handle_task_result` posait
`_statut = "done"` par defaut puis UPDATE sans lire le statut_code/intent de
l'enveloppe M2M ni le statut deja ecrit en base. Reproduit : 4 enveloppes
{"intent":"ERR_*","status_code":"FAILURE"} enregistrees `done`.
"""
import asyncio
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.forge_mcp_registry import ToolRegistry  # noqa: E402


class _Reg:
    def __init__(self, root):
        self.root = Path(root)
        (self.root / "sandbox").mkdir(parents=True, exist_ok=True)

    _task_db = ToolRegistry._task_db


def _prep(tmp_path, tid, status="pending"):
    reg = _Reg(tmp_path)
    c = reg._task_db()
    c.execute(
        "INSERT INTO tasks(id,description,agent,status,job_id) VALUES(?,?,?,?,?)",
        (tid, "d", "CLAUDE", status, tid),
    )
    c.commit()
    c.close()
    return reg


def _status(reg, tid):
    c = reg._task_db()
    st = c.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0]
    c.close()
    return st


def _run(reg, tid, texte):
    asyncio.run(
        ToolRegistry.handle_task_result(reg, {"task_id": tid, "result": texte}, "CLAUDE", 2)
    )


def test_enveloppe_err_internal_failed(tmp_path):
    reg = _prep(tmp_path, "t1", "pending")
    _run(reg, "t1", '{"intent":"ERR_INTERNAL","status_code":"FAILURE"}')
    assert _status(reg, "t1") == "failed", _status(reg, "t1")


def test_base_failed_texte_libre_reste_failed(tmp_path):
    reg = _prep(tmp_path, "t2", "failed")
    _run(reg, "t2", "texte libre")
    assert _status(reg, "t2") == "failed", _status(reg, "t2")


def test_base_failed_succes_devient_done(tmp_path):
    reg = _prep(tmp_path, "t3", "failed")
    _run(reg, "t3", '{"status_code":"SUCCESS"}')
    assert _status(reg, "t3") == "done", _status(reg, "t3")


def test_texte_libre_base_running_devient_done(tmp_path):
    reg = _prep(tmp_path, "t4", "running")
    _run(reg, "t4", "texte libre")
    assert _status(reg, "t4") == "done", _status(reg, "t4")
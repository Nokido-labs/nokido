"""NR : jobs_state suit tasks.db (echec -> failed, succes -> completed) ; status nomme l'ecart."""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.forge_mcp_registry import ToolRegistry  # noqa: E402
from nokido_agent.app import forge_jobid as fj  # noqa: E402


class _Reg:
    def __init__(self, root):
        self.root = Path(root)
        (self.root / "sandbox").mkdir(parents=True, exist_ok=True)

    _task_db = ToolRegistry._task_db


def _prep(tmp_path, monkeypatch, tid):
    monkeypatch.setattr(fj, "DEFAULT_DB", tmp_path / "jobs.db")
    reg = _Reg(tmp_path)
    c = reg._task_db()
    c.execute("INSERT INTO tasks(id,description,agent,status,job_id) VALUES(?,?,?,?,?)",
              (tid, "d", "CLAUDE", "pending", tid))
    c.commit()
    c.close()
    ctx = fj.JobContext(job_id=tid, agent="CLAUDE", intent_type="t")
    assert fj.persist_job(ctx)
    return reg


def _result(reg, tid, texte):
    asyncio.run(ToolRegistry.handle_task_result(reg, {"task_id": tid, "result": texte}, "CLAUDE", 2))
    return fj.load_job(tid)


def _status(reg, tid):
    return json.loads(asyncio.run(ToolRegistry.handle_task_status(reg, {"task_id": tid}, "CLAUDE", 2)))


def test_echec_tasks_db_donne_failed(tmp_path, monkeypatch):
    reg = _prep(tmp_path, monkeypatch, "t_fail")
    ctx = _result(reg, "t_fail", "Sorry, I cannot fulfill your request")
    assert ctx.status == "failed", ctx.status


def test_succes_donne_completed(tmp_path, monkeypatch):
    reg = _prep(tmp_path, monkeypatch, "t_ok")
    ctx = _result(reg, "t_ok", "Rapport complet : " + "contenu utile. " * 20)
    assert ctx.status == "completed", ctx.status


def test_status_nomme_l_ecart(tmp_path, monkeypatch):
    reg = _prep(tmp_path, monkeypatch, "t_div")
    c = reg._task_db()
    c.execute("UPDATE tasks SET status='failed' WHERE id='t_div'")
    c.commit()
    c.close()
    d = _status(reg, "t_div")
    assert d["status"] == "failed"
    assert d.get("statut_jobs_state") == "pending"


def test_status_sans_ecart_ne_dit_rien_en_trop(tmp_path, monkeypatch):
    reg = _prep(tmp_path, monkeypatch, "t_fin")
    _result(reg, "t_fin", "Rapport complet : " + "contenu utile. " * 20)
    assert "statut_jobs_state" not in _status(reg, "t_fin")

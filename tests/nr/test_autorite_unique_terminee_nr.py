# -*- coding: utf-8 -*-
"""NR F1/F2 (b) : une seule autorite peut declarer une tache d'execution terminee (`tasks.db`).

Decision owner `decision_f1f2_architecture_collective_2026-11-28` et conception
`docs/F1F2B_LIEN_AUTORITES_TACHES.md` :
- `sandbox/tasks.db` (`tools/forge_task_executor.py`) = seule autorite d'execution canonique ;
- `agent_tasks` (`app/forge_task_bus.py`) = deliberation uniquement ;
- `RAG/cowork.db` (`app/forge_cowork.py`) = mission / backlog / projection uniquement.

Statut attendu avant le chantier d'implementation F1/F2 (b) :
- Controle positif `tasks.db` : VERT.
- Sondes `forge_task_bus` et `forge_cowork` : ROUGE (prouvent les trous d'autorite existants).

Isolation stricte : toutes les bases vivent sous `tmp_path` ; aucune base reelle n'est touchee.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

try:
    from nokido_agent.app import forge_cowork as CW
    from nokido_agent.app import forge_mcp_registry as MR
    from nokido_agent.app import forge_task_bus as TB
    from nokido_agent.tools import forge_task_executor as TE
except ImportError:  # repli checkout sans paquet installe
    import forge_cowork as CW  # type: ignore[no-redef]
    import forge_mcp_registry as MR  # type: ignore[no-redef]
    import forge_task_bus as TB  # type: ignore[no-redef]
    import forge_task_executor as TE  # type: ignore[no-redef]


def _init_tasks_db(tmp_path: Path, monkeypatch) -> Path:
    (tmp_path / "sandbox").mkdir(parents=True, exist_ok=True)
    MR.ToolRegistry._task_db(SimpleNamespace(root=tmp_path)).close()
    db = tmp_path / "sandbox" / "tasks.db"
    monkeypatch.setattr(TE, "TASKS_DB", db)
    monkeypatch.setattr(TE, "_publier_tache", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_hub_call", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_manifester_livraison", lambda *a, **k: [])
    return db


def test_tasks_db_est_autorite_valide_de_cloture_execution(tmp_path, monkeypatch):
    """Controle positif : tasks.db (via forge_task_executor) peut marquer une tache d'execution terminee."""
    db = _init_tasks_db(tmp_path, monkeypatch)
    conn = sqlite3.connect(str(db))
    conn.execute("INSERT INTO tasks (id, description, agent, status) VALUES ('t_exec_1', 'ecrire module', 'CODEX', 'running')")
    conn.commit()
    conn.close()

    detail = '[effet observe] commits produits : 1 (a..b) ; fichiers non commites : 0 | {"intent":"OK_DONE","pointer_ref":"x"}'
    TE._clore_delegation("t_exec_1", "tok", True, detail, "OK_DONE")

    conn = sqlite3.connect(str(db))
    st = conn.execute("SELECT status FROM tasks WHERE id='t_exec_1'").fetchone()[0]
    conn.close()
    assert st in ("completed", "done"), f"tasks.db doit pouvoir clore une execution reussie (obtenu: {st!r})"


def test_task_bus_set_status_ne_peut_pas_marquer_done_une_tache_execution(tmp_path, monkeypatch):
    """forge_task_bus (deliberation) ne doit jamais marquer `done` une tache d'execution hors tasks.db."""
    monkeypatch.setattr(TB, "_DB_PATH", tmp_path / "bus.db")
    t = TB.create_task(
        title="exec code hors tasks.db",
        description="modifier app/exemple.py",
        executor="ollama:qwen2.5",
        task_type="code",
    )
    refuse = False
    try:
        res = TB.set_status(t["id"], "done")
        refuse = not bool(res)
    except (ValueError, PermissionError):
        refuse = True

    row = TB.get_task(t["id"])
    assert refuse and row is not None and row["status"] != "done", (
        "TROU F1/F2(b) : forge_task_bus.set_status a marque 'done' une tache d'execution "
        f"(task_type='code', id={t['id']!r}) dans agent_tasks sans passer par tasks.db "
        f"(status={row['status'] if row else None!r})"
    )


def test_task_bus_submit_result_ne_peut_pas_marquer_done_une_tache_execution(tmp_path, monkeypatch):
    """forge_task_bus.submit_result ne doit jamais marquer `done` une tache d'execution hors tasks.db."""
    monkeypatch.setattr(TB, "_DB_PATH", tmp_path / "bus.db")
    t = TB.create_task(
        title="exec devops hors tasks.db",
        description="redemarrer service",
        executor="ollama:qwen2.5",
        task_type="devops",
    )
    refuse = False
    try:
        res = TB.submit_result(t["id"], [{"step": 1, "output": "ok", "ok": True}], status="done")
        refuse = not bool(res)
    except (ValueError, PermissionError):
        refuse = True

    row = TB.get_task(t["id"])
    assert refuse and row is not None and row["status"] != "done", (
        "TROU F1/F2(b) : forge_task_bus.submit_result a marque 'done' une tache d'execution "
        f"(task_type='devops', id={t['id']!r}) dans agent_tasks sans passer par tasks.db "
        f"(status={row['status'] if row else None!r})"
    )


def test_task_bus_forge_review_ne_peut_pas_marquer_done_une_tache_execution(tmp_path, monkeypatch):
    """forge_task_bus.forge_review(approved) ne doit jamais passer une tache d'execution en `done` hors tasks.db."""
    monkeypatch.setattr(TB, "_DB_PATH", tmp_path / "bus.db")
    t = TB.create_task(
        title="revue exec code hors tasks.db",
        description="patcher app/exemple.py",
        executor="ollama:qwen2.5",
        task_type="code",
    )
    try:
        TB.forge_review(t["id"], verdict="approved", notes="ok", acteur=TB.ACTEUR_FORGE)
    except (ValueError, PermissionError):
        pass

    row = TB.get_task(t["id"])
    assert row is not None and row["status"] != "done", (
        "TROU F1/F2(b) : forge_task_bus.forge_review(approved) a marque 'done' une tache d'execution "
        f"(task_type='code', id={t['id']!r}) dans agent_tasks sans execution canonique dans tasks.db "
        f"(status={row['status'] if row else None!r})"
    )


def test_cowork_run_once_ne_peut_pas_marquer_done_une_tache_execution_hors_tasks_db(tmp_path, monkeypatch):
    """forge_cowork (mission/backlog) ne doit jamais marquer `done` une tache d'execution sans tasks.db."""
    _init_tasks_db(tmp_path, monkeypatch)  # tasks.db isolee et VIDE : 0 tache executee
    monkeypatch.setenv("LAFORGE_COWORK_MEMORY", "0")
    monkeypatch.setattr(CW, "DB", str(tmp_path / "cowork.db"))
    monkeypatch.setattr(CW, "ART_DIR", tmp_path / "cowork_art")
    monkeypatch.setattr(CW, "_cowork_memory", lambda _pid: None)
    monkeypatch.setattr(CW, "_digest", lambda *a, **k: None)

    pid = CW.create_project(
        goal="mission F1/F2(b) autorite unique",
        backlog=[{"id": "exec_code_1", "description": "ecrire module x", "type": "code", "reversible": True}],
    )
    try:
        CW.run_once(pid, llm=lambda _t: "X = 1\n")
    except (ValueError, PermissionError, RuntimeError):
        pass

    proj = CW.get_project(pid)
    assert proj is not None
    item = next(t for t in proj["backlog"] if t["id"] == "exec_code_1")
    assert not item.get("done") and proj["status"] != "completed", (
        "TROU F1/F2(b) : forge_cowork.run_once a marque la tache d'execution done=True "
        f"(item.done={item.get('done')!r}, project.status={proj['status']!r}) dans cowork.db "
        "alors qu'aucune execution n'est terminee dans tasks.db"
    )

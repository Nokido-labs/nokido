#!/usr/bin/env python3
"""forge_cowork.py — collegue IA persistant ("Cowork" souverain internalise).

Design : docs/cowork_internalization_design.md (panel multi-LLM 3 tours, 2026-06-09).
Compose les organes existants (task_queue/mailbox/blackboard/GOAP/swarm/acp) ; le neuf =
l'entite CoworkProject + la boucle coworker.

P1 (ce fichier) : CoworkProject + boucle doc REVERSIBLE end-to-end :
    backlog -> draft (LLM local) -> checkpoint generalise (fichier + sha256) -> digest review inbox.

PARADE R3 (anti-contention mono-writer, UNANIME panel adversarial) : ce module N'ECRIT PAS sur
le mono-writer du hub. DB DEDIEE (RAG/cowork.db), artefacts en FICHIERS (sandbox/cowork/<id>/),
seul un RESUME LEGER part en mailbox (notify). Zero pression sur le verrou hub/blackboard.

Modes : --selftest (stub LLM, zero hub/cloud) | --once <project_id> | (nu) = daemon supervise.
"""
from __future__ import annotations

__FORGE_COLOR__ = "cognition/agent collegue persistant, panel multi-LLM"  # declare le 2026-09-06 (audit : REGULE sans organe)

import hashlib
import json
import logging
import math
import sqlite3
import sys
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DB = str(ROOT / "RAG" / "cowork.db")  # DEDIE : jamais le mono-writer hub (parade R3)
ART_DIR = ROOT / "sandbox" / "cowork"
HEARTBEAT = ROOT / "sandbox" / "cowork_daemon.heartbeat"
INTERVAL = 30
_VALID_STATUS = ("idle", "running", "awaiting_approval", "completed", "failed")
# F1/F2(b) : `tasks.db` seule autorite d'execution/cloture (lecture seule `mode=ro`, assignation via outil `task`).
_EXEC_TYPES = frozenset({"code", "devops", "execution", "exec", "deploy", "ops", "shell"})
_TASKS_DONE, _TASKS_FAIL = frozenset({"completed", "done"}), frozenset({"failed", "cancelled"})
TASKS_DB: Path | None = None
_LOG = logging.getLogger(__name__)


def init_db() -> None:
    con = sqlite3.connect(DB)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(
        """CREATE TABLE IF NOT EXISTS cowork_projects (
            id TEXT PRIMARY KEY,
            goal TEXT NOT NULL,
            context_refs TEXT NOT NULL DEFAULT '{}',
            backlog TEXT NOT NULL DEFAULT '[]',
            review_thread TEXT,
            status TEXT NOT NULL DEFAULT 'idle',
            created_at REAL DEFAULT (unixepoch()),
            updated_at REAL )"""
    )
    con.commit()
    con.close()


# ── Entite CoworkProject ────────────────────────────────────────────────────
def create_project(goal: str, backlog: list[dict], context_refs: dict | None = None) -> str:
    """backlog = [{id?, description, type('doc'|'code'|'research'), reversible:bool}, ...]."""
    init_db()
    pid = "proj_" + uuid.uuid4().hex[:10]
    for i, t in enumerate(backlog):
        t.setdefault("id", f"{pid}_t{i}")
        t.setdefault("type", "doc")
        t.setdefault("reversible", True)
    con = sqlite3.connect(DB)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(
        "INSERT INTO cowork_projects (id, goal, context_refs, backlog, status, updated_at) "
        "VALUES (?,?,?,?,?,?)",
        (pid, goal, json.dumps(context_refs or {}), json.dumps(backlog), "idle", time.time()),
    )
    con.commit()
    con.close()
    _mem = _cowork_memory(pid)
    if _mem is not None:
        try:
            _mem.set_persona(
                "Cowork — collegue IA persistant Nokido (souverain, local-first)",
                user_persona="user",
                facts=f"Projet: {goal}",
            )
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_cowork.py', 83, exc_info=True)
    return pid


def get_project(pid: str) -> dict | None:
    init_db()
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    r = con.execute("SELECT * FROM cowork_projects WHERE id=?", (pid,)).fetchone()
    con.close()
    if not r:
        return None
    d = dict(r)
    d["context_refs"] = json.loads(d["context_refs"] or "{}")
    d["backlog"] = json.loads(d["backlog"] or "[]")
    return d


def _set_status(pid: str, status: str) -> None:
    assert status in _VALID_STATUS, status
    con = sqlite3.connect(DB)
    con.execute("UPDATE cowork_projects SET status=?, updated_at=? WHERE id=?", (status, time.time(), pid))
    con.commit()
    con.close()


def list_active() -> list[str]:
    init_db()
    con = sqlite3.connect(DB)
    rows = con.execute("SELECT id FROM cowork_projects WHERE status IN ('idle', 'running') ORDER BY created_at").fetchall()
    con.close()
    return [r[0] for r in rows]


# ── Checkpoint generalise (type-dispatche ; artefact = FICHIER, pas le mono-writer) ──
def checkpoint(cowork_id: str, task: dict, content: str) -> dict:
    """Ecrit l'artefact (fichier + sha256). type=code -> validation AST (P3) ; doc/research -> .md.
    ROLLBACK (P3) : sauve .prev avant ecrasement ; code AST KO + prev existe -> restore .prev
    (ne casse jamais le bon artefact precedent). Retourne un RESUME LEGER (seul truc qui sort)."""
    ttype = task.get("type", "doc")
    ext = ".py" if ttype == "code" else ".md"
    d = ART_DIR / cowork_id
    d.mkdir(parents=True, exist_ok=True)
    path = d / (task["id"] + ext)
    prev_path = d / (task["id"] + ext + ".prev")
    prev_sha = None
    if path.exists():
        prev = path.read_text(encoding="utf-8")
        prev_sha = hashlib.sha256(prev.encode("utf-8")).hexdigest()
        prev_path.write_text(prev, encoding="utf-8")
    path.write_text(content, encoding="utf-8")
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
    summary = {"cowork_id": cowork_id, "task_id": task["id"], "type": ttype, "path": str(path),
               "sha256": sha, "prev_sha256": prev_sha, "bytes": len(content.encode("utf-8")),
               "reversible": bool(task.get("reversible", True)), "ts": time.time()}
    if ttype == "code":
        try:
            import ast as _ast

            _ast.parse(content)
            summary["ast_ok"] = True
        except SyntaxError as e:
            summary["ast_ok"] = False
            summary["ast_error"] = f"{e.msg} L{e.lineno}"
            if prev_sha:
                path.write_text(prev_path.read_text(encoding="utf-8"), encoding="utf-8")
                summary["rolled_back"] = True
    return summary


def _digest(cowork_id: str, summary: dict) -> None:
    """Resume LEGER vers la review inbox. Durable = review.jsonl (fichier) ;
    notify = mailbox best-effort. AUCUNE ecriture lourde sur le mono-writer hub."""
    rj = ART_DIR / cowork_id / "review.jsonl"
    rj.parent.mkdir(parents=True, exist_ok=True)
    with rj.open("a", encoding="utf-8") as f:
        f.write(json.dumps(summary, ensure_ascii=False) + "\n")
    try:  # notify best-effort (ne bloque jamais la boucle)
        from nokido_agent.app.forge_mailbox import push as _mbpush

        _mbpush(agent="user", sender="cowork_daemon",
                payload={"kind": "cowork_review", **summary}, ring=2)
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_cowork.py', 166, exc_info=True)


def _draft_local(task: dict, goal: str, mem_context: str = "") -> str:
    """Draft via LLM LOCAL (ollama :11434, souverain, zero cloud). Fallback = stub.
    mem_context = memoire Letta du projet (persona + rappels) injectee en tete."""
    _mc = f"{mem_context}\n\n" if mem_context else ""
    prompt = f"{_mc}Goal: {goal}\nTask: {task.get('description', task.get('id'))}\nProduce the deliverable content only."
    try:
        import urllib.request

        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/generate",
            data=json.dumps({"model": "qwen2.5-coder:7b", "prompt": prompt, "stream": False}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()).get("response", "").strip() or f"# {goal}\n\n(empty)"
    except Exception as e:
        return f"# {goal}\n\n(local LLM unavailable: {type(e).__name__}) — task {task.get('id')}"


# ── Boucle coworker ───────────────────────────────────────────────────────────
def _cowork_memory(pid: str):
    """Memoire Letta persistante du projet cowork (agent_id='cowork', session=pid).
    async_writes=True -> archivage en thread (parade R3 : jamais bloquer/contendre
    le mono-writer hub depuis la boucle cowork). Kill-switch LAFORGE_COWORK_MEMORY=0."""
    import os as _os

    if _os.environ.get("LAFORGE_COWORK_MEMORY", "1") == "0":
        return None
    try:
        from nokido_agent.app.forge_memory_archival import get_agent_memory

        return get_agent_memory("cowork", session_id=pid, async_writes=True)
    except Exception:
        return None


def run_task(proj: dict, task: dict, *, llm=None) -> dict:
    """1 tache : draft -> checkpoint -> digest. Code AST invalide -> raise (rollback deja fait, pas de digest)."""
    _mem = _cowork_memory(proj["id"])
    _ctx = ""
    if _mem is not None:
        try:
            # session_filter : la memoire d'un projet ne rappelle que CE projet (agent_id partage).
            _ctx = _mem.compose_context(
                recall_query=str(task.get("description") or task.get("id") or ""), max_chars=2000,
                session_filter=True,
            )
        except Exception:
            _ctx = ""
    drafter = llm or (lambda t: _draft_local(t, proj["goal"], mem_context=_ctx))
    content = drafter(task)
    cp = checkpoint(proj["id"], task, content)
    if cp.get("ast_ok") is False:  # P3 : ne "complete" jamais du code casse
        raise ValueError(f"code AST invalide: {cp.get('ast_error')} (rolled_back={cp.get('rolled_back', False)})")
    _digest(proj["id"], cp)
    if _mem is not None:
        try:
            _mem.remember("user", f"Task: {task.get('description', task.get('id'))}")
            _mem.remember("assistant", content[:4000])
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_cowork.py', 227, exc_info=True)
    return cp


def _ground(claim: str):
    """Vet via forge_grounder (best-effort). None si grounder indispo -> propose_next traite comme UNCERTAIN."""
    try:
        from nokido_agent.app.forge_grounder import ground

        return ground(claim)
    except Exception:
        return None


def propose_next(pid: str, *, max_tasks: int = 3, llm=None, ground_fn=None) -> dict:
    """INITIATIVE BORNEE (P3) : propose <=max_tasks taches, chacune VETTEE par le grounder
    (rejet si verdict REFUTED = hors-scope/non-sense). Reversible -> auto-backlog ; irreversible ->
    backlog + gate au run (P2). Bornes : max_tasks + jugement grounder. Sovereign (LLM local + ground)."""
    proj = get_project(pid)
    if not proj:
        return {"error": "no such project", "id": pid}
    gen = llm or (lambda prompt: _draft_local({"description": prompt}, proj["goal"]))
    prompt = (f"Goal: {proj['goal']}\nContext: {json.dumps(proj.get('context_refs', {}))[:400]}\n"
              f"Existing backlog: {len(proj['backlog'])} tasks.\n"
              f"Propose up to {max_tasks} concrete NEXT tasks. JSON list ONLY: "
              '[{"description":"...","type":"doc|code|research","reversible":true|false}].')
    raw = gen(prompt)
    try:
        cand = json.loads(raw[raw.index("["):raw.rindex("]") + 1])
    except Exception:
        cand = []
    vet = ground_fn or _ground
    accepted, rejected = [], []
    for c in cand[:max_tasks]:
        desc = str(c.get("description", ""))[:200]
        if not desc:
            continue
        v = vet(f"La tache '{desc}' est un prochain pas SENSE et DANS LE SCOPE pour l'objectif '{proj['goal']}'.")
        verdict = (v or {}).get("verdict", "UNCERTAIN")
        if verdict == "REFUTED":
            rejected.append({"description": desc, "verdict": verdict})
            continue
        accepted.append({"id": f"{pid}_p{len(proj['backlog']) + len(accepted)}", "description": desc,
                         "type": c.get("type", "doc"), "reversible": bool(c.get("reversible", True)),
                         "proposed": True, "verdict": verdict})
    proj["backlog"].extend(accepted)
    _persist_backlog(pid, proj["backlog"])
    if accepted and get_project(pid)["status"] == "completed":
        _set_status(pid, "idle")  # nouveau travail -> reactive le projet
    return {"id": pid, "proposed": len(cand), "accepted": len(accepted), "rejected": len(rejected),
            "tasks": [t["description"] for t in accepted]}


def _tasks_db_path() -> Path:
    try:
        from nokido_agent.app.forge_task_bus import chemin_tasks_db
    except ImportError:
        from app.forge_task_bus import chemin_tasks_db
    return chemin_tasks_db(TASKS_DB, ROOT)

def _read_execution_state(task_id: str) -> dict | None:
    """Lit l'etat canonique dans `tasks.db` (`mode=ro`), suit `relance_de`."""
    db = _tasks_db_path()
    if not db.exists():
        return None
    try:
        with closing(sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)) as con:
            con.row_factory = sqlite3.Row
            cols = {r[1] for r in con.execute("PRAGMA table_info(tasks)")}
            if not {"id", "status"} <= cols:
                return None
            sel = ", ".join(["id", "status"] + [c for c in ("cause_echec", "executant_observe") if c in cols])
            cur_id, seen = str(task_id), {str(task_id)}
            for _ in range(16):
                row = con.execute(f"SELECT {sel} FROM tasks WHERE id=?", (cur_id,)).fetchone()
                if not row:
                    return None
                st, cause = str(row["status"] or "").strip().lower(), (str(row["cause_echec"] or "").strip() if "cause_echec" in cols else "")
                nxt = con.execute("SELECT id FROM tasks WHERE relance_de=? ORDER BY rowid DESC LIMIT 1", (cur_id,)).fetchone() if ("relance_de" in cols and (st in _TASKS_FAIL or (st in _TASKS_DONE and cause))) else None
                if not (nxt and nxt[0] and str(nxt[0]) not in seen):
                    break
                cur_id, seen = str(nxt[0]), seen | {str(nxt[0])}
            raw_obs = row["executant_observe"] if "executant_observe" in cols else None
            try:
                obs = json.loads(raw_obs) if isinstance(raw_obs, str) and raw_obs.startswith("{") else None
                reel = (obs.get("surface") if isinstance(obs, dict) else raw_obs) or "INCONNU"
            except (TypeError, ValueError):
                reel = raw_obs or "INCONNU"
            return {"task_id": str(row["id"]), "status": st, "cause_echec": cause, "executant_reel": reel}
    except Exception as e:  # noqa: BLE001 — fail-closed
        _LOG.warning("[cowork] lecture tasks.db impossible pour %s (%s)", task_id, e)
        return None

def _collect_ledger_deliverables(task_id: str) -> list[dict]:
    ldb = _tasks_db_path().parent / "context_ledger.db"
    if not ldb.exists():
        return []
    try:
        with closing(sqlite3.connect(f"{ldb.resolve().as_uri()}?mode=ro", uri=True)) as con:
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute("SELECT uri, sha256, taille, essence FROM context_ledger WHERE active=1 AND json_extract(meta,'$.task_id')=?", (str(task_id),))]
    except Exception as e:  # noqa: BLE001 — ledger best-effort
        _LOG.debug("[cowork] context_ledger.db illisible pour %s (%s)", task_id, e)
        return []

def _resolve_depend_de(proj: dict, task: dict, *, require_done: bool = True) -> tuple[list[str], bool]:
    raw = task.get("depend_de")
    if not raw:
        return [], True
    by_id = {str(it["id"]): it for it in proj.get("backlog", []) if it.get("id")}
    out: list[str] = []
    for ds in (str(d).strip() for d in (raw if isinstance(raw, (list, tuple)) else [raw]) if str(d).strip()):
        ref = by_id.get(ds)
        if ref is None:
            if ds not in out:
                out.append(ds)
            continue
        if ref.get("rejected"):
            continue
        if ref.get("failed"):
            return [], False
        if require_done:
            if not ref.get("done"):
                return [], False
            if ref.get("execution_task_id"):
                tid = str(ref["execution_task_id"])
                if tid not in out:
                    out.append(tid)
        elif ref.get("execution_task_id"):
            tid = str(ref["execution_task_id"])
            if tid not in out:
                out.append(tid)
        elif not ref.get("done"):
            return [], False
    return out, True


def _has_failed_dep(proj: dict, task: dict) -> bool:
    by_id = {str(it["id"]): it for it in proj.get("backlog", []) if it.get("id")}
    stack, seen = [task], set()
    while stack:
        raw = stack.pop().get("depend_de")
        if not raw:
            continue
        for ds in (str(d).strip() for d in (raw if isinstance(raw, (list, tuple)) else [raw]) if str(d).strip()):
            if ds in seen:
                continue
            seen.add(ds)
            ref = by_id.get(ds)
            if ref is None or ref.get("rejected"):
                continue
            if ref.get("failed"):
                return True
            if not ref.get("done"):
                stack.append(ref)
    return False


def _collect_upstream_pointers(proj: dict, task: dict) -> list[dict]:
    """Pointeurs Context Ledger (uri + sha256, sans copie) des dependances amont deja terminees."""
    raw = task.get("depend_de")
    if not raw:
        return []
    by_id = {str(it["id"]): it for it in proj.get("backlog", []) if it.get("id")}
    ptrs: list[dict] = []
    for ds in (str(d).strip() for d in (raw if isinstance(raw, (list, tuple)) else [raw]) if str(d).strip()):
        ref = by_id.get(ds)
        if not ref or ref.get("rejected"):
            continue
        dep_exec = str(ref.get("execution_task_id") or ds)
        for liv in ref.get("livrables") or []:
            if isinstance(liv, dict) and liv.get("uri"):
                ptrs.append({"item_id": ds, "task_id": dep_exec,
                             "uri": str(liv["uri"]), "sha256": str(liv.get("sha256") or "")})
    return ptrs


def _call_hub_task(args: dict) -> str:
    if "pytest" in sys.modules or _tasks_db_path().resolve() != (ROOT / "sandbox" / "tasks.db").resolve():
        return "ERR:hub non appele en mode isole"
    from app.forge_mpc_executor import _hub_call
    return _hub_call("task", args, timeout=15)


def _submit_execution_task(proj: dict, task: dict, depend_de: list[str] | None = None) -> tuple[dict | None, str | None]:
    ag = str(task.get("agent") or "AUTO").upper()
    parts = [f"[MISSION_ID: {proj['id']}] [COWORK_ITEM: {task['id']}]", str(task.get("description") or "").strip()]
    hist = task.get("retry_history") or []
    if hist and isinstance(hist[-1], dict):
        prev = hist[-1]
        parts.append(
            f"[REPRISE_CIBLEE: tentative={int(task.get('retry_count') or len(hist))}"
            f" precedent={prev.get('execution_task_id') or ''}"
            f" cause={prev.get('cause_echec') or ''}]"
        )
    ptrs = _collect_upstream_pointers(proj, task)
    if ptrs:
        lines = [f"- {p['item_id']} ({p['task_id']}): {p['uri']} sha256={p['sha256']}" for p in ptrs]
        parts.append("[ENTREES_LEDGER]\n" + "\n".join(lines))
    body = "\n".join(p for p in parts if p).strip()
    args = {"action": "assign", "agent": "ANTIGRAVITY" if ag == "AGY" else ag,
            "task": body,
            "intent": str(task.get("type") or "code").strip().lower(), "priority": int(task.get("priority", 5)),
            **({"contrat": task["contrat"]} if task.get("contrat") is not None else ({"livrable": task["livrable"]} if task.get("livrable") is not None else {})),
            **({"depend_de": list(depend_de)} if depend_de else {})}
    try:
        raw = _call_hub_task(args)
        parsed = json.loads(raw) if raw and not str(raw).startswith("ERR:") else None
    except Exception as e:  # noqa: BLE001 — fail-closed
        return None, f"hub indisponible ({type(e).__name__}: {e})"
    return (parsed, None) if isinstance(parsed, dict) and parsed.get("ok") and parsed.get("task_id") else (None, str((parsed.get("error") if isinstance(parsed, dict) else None) or raw or "hub indisponible"))


def _step_execution(pid: str, proj: dict, t: dict, done: list, delegated: list) -> str:
    exec_id = t.get("execution_task_id")
    base = {"cowork_id": pid, "mission_id": pid, "task_id": t["id"], "type": t.get("type", "code"), "ts": time.time()}
    if exec_id:
        info = _read_execution_state(str(exec_id))
        st = info["status"] if info else "unknown"
        if info:
            exec_id, cause, reel = info["task_id"], info["cause_echec"], info["executant_reel"]
            t.update(execution_task_id=exec_id, execution_status=st)
            meta = {**base, "execution_task_id": exec_id, "frame_id": t.get("assign_frame_id"), "executant_reel": reel}
            if st in _TASKS_DONE and not cause:
                livs = _collect_ledger_deliverables(exec_id)
                t.update(livrables=livs, executant_reel=reel, done=True)
                done.append({**meta, "status": st, "livrables": [{"uri": x["uri"], "sha256": x["sha256"]} for x in livs]})
                _digest(pid, done[-1])
                return "done"
            if st in _TASKS_FAIL or (st in _TASKS_DONE and cause):
                t.update(failed=True, cause_echec=cause or st, executant_reel=reel)
                _digest(pid, {**meta, "status": "failed", "cause_echec": t["cause_echec"]})
                return "failed"
        delegated.append({"task_id": t["id"], "execution_task_id": str(exec_id), "status": st})
        return "in_flight"
    deps, ready = _resolve_depend_de(proj, t, require_done=True)
    if not ready:
        return "waiting"
    resp, err = _submit_execution_task(proj, t, deps or None)
    if resp is None:
        t.update(execution_status="delegation_failed", delegation_error=err)
        _LOG.warning("[cowork] delegation impossible pour %s/%s : %s", pid, t["id"], err)
        _digest(pid, {**base, "status": "failed", "delegated": False, "error": err})
        return "failed"
    t.pop("delegation_error", None)
    t.update(execution_task_id=resp["task_id"], job_id=resp.get("job_id") or resp["task_id"], execution_status="pending",
             **({"assign_frame_id": resp["frame_id"]} if resp.get("frame_id") else {}))
    delegated.append({"task_id": t["id"], "execution_task_id": resp["task_id"], "frame_id": resp.get("frame_id"), "status": "pending"})
    return "in_flight"


def run_once(pid: str, *, llm=None) -> dict:
    """Execute le backlog d'UN projet. Reversible OU approuve -> run ; irreversible non-approuve
    -> PARK (awaiting_approval + notify), s'arrete sur CE projet (le daemon continue les AUTRES).
    Tache 'done' persistee -> idempotent entre ticks. Reprise = approve() (event) -> idle -> tick."""
    proj = get_project(pid)
    if not proj:
        return {"error": "no such project", "id": pid}
    _set_status(pid, "running")
    done, delegated, waiting, parked, has_in_flight, has_failed = [], [], [], None, False, False
    try:
        for t in proj["backlog"]:
            if t.get("done") or t.get("rejected") or t.get("failed"):
                has_failed = has_failed or bool(t.get("failed") and not t.get("rejected"))
                continue
            if not t.get("reversible", True) and not t.get("approved"):
                parked = t                       # P2 : gate irreversible
                plan_id = _notify_approval(proj, t)   # mailbox + review + file hub
                if plan_id:
                    t["pending_plan_id"] = plan_id    # P4 : pont reprise via promotion_queue
                _set_status(pid, "awaiting_approval")
                break                            # PARK : ne bloque pas les AUTRES projets
            if str(t.get("type") or "doc").strip().lower() in _EXEC_TYPES or t.get("execution_task_id"):
                out = _step_execution(pid, proj, t, done, delegated)
                if out == "waiting":
                    waiting.append(t)
                else:
                    has_in_flight = has_in_flight or out == "in_flight"
                    has_failed = has_failed or out == "failed"
                continue
            if not _resolve_depend_de(proj, t, require_done=True)[1]:
                waiting.append(t)
                continue
            done.append(run_task(proj, t, llm=llm))
            t["done"] = True
        has_in_flight = has_in_flight or any(not _has_failed_dep(proj, wt) for wt in waiting)
        _persist_backlog(pid, proj["backlog"])
        if parked:
            return {"id": pid, "status": "awaiting_approval", "parked": parked["id"], "checkpoints": done}
        if all(bool(t.get("done")) for t in proj["backlog"] if not t.get("rejected")) and not has_in_flight and not has_failed:
            _set_status(pid, "completed")
            return {"id": pid, "goal": proj["goal"], "status": "completed", "checkpoints": done}
        st_final = "running" if has_in_flight else "failed"
        _set_status(pid, st_final)
        return {"id": pid, "goal": proj["goal"], "status": st_final, "checkpoints": done, "delegated": delegated}
    except Exception as e:
        _persist_backlog(pid, proj["backlog"])
        _set_status(pid, "failed")
        return {"id": pid, "error": str(e), "status": "failed", "checkpoints": done}


def _persist_backlog(pid: str, backlog: list[dict]) -> None:
    con = sqlite3.connect(DB)
    con.execute("UPDATE cowork_projects SET backlog=?, updated_at=? WHERE id=?",
                (json.dumps(backlog), time.time(), pid))
    con.commit()
    con.close()


def _notify_approval(proj: dict, task: dict) -> str | None:
    """Remonte une demande d'approbation (tache irreversible). Durable=review.jsonl ; notify=mailbox ;
    file hub=_queue_for_approval (rare+leger -> OK vs mono-writer). Retourne le plan_id (pont reprise P4)."""
    payload = {"kind": "cowork_approval_request", "project": proj["id"], "goal": proj["goal"],
               "task": task["id"], "description": task.get("description"), "reason": "irreversible"}
    rj = ART_DIR / proj["id"] / "review.jsonl"
    rj.parent.mkdir(parents=True, exist_ok=True)
    with rj.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    try:
        from nokido_agent.app.forge_mailbox import push as _mbpush

        _mbpush(agent="user", sender="cowork_daemon", payload=payload, ring=2)
    except Exception as e:  # noqa: BLE001
        import logging as _lg

        # Une demande d'APPROBATION perdue n'atteint jamais l'humain, et rien ne
        # distingue « pas de demande » de « demande evaporee ». Le travail reste alors
        # en attente d'un accord que personne ne sait devoir donner.
        _lg.getLogger(__name__).error(
            "[cowork] demande d'approbation NON deposee dans la boite de user "
            "(%s: %s) | consequence: personne ne sera sollicite, et l'attente passera "
            "pour un silence de l'owner", type(e).__name__, str(e)[:100])
    try:
        import asyncio
        import re as _re

        from nokido_agent.app.forge_meta_tools import _queue_for_approval

        r = asyncio.run(_queue_for_approval(name="cowork_task",
                                            args={"project": proj["id"], "task": task["id"]},
                                            entity_id="cowork_daemon", reason=task.get("description", "irreversible")))
        m = _re.search(r"id=([0-9a-fA-F]+)", str(r))
        return m.group(1) if m else None
    except Exception:
        return None


TRUSTED_RING = 2  # forge_integrity.IntegrityRing.TRUSTED — approuver/rejeter une tache irreversible = privilegie


def approve(pid: str, task_id: str, *, ring: int = TRUSTED_RING) -> dict:
    """Resume (event d'approbation) : marque la tache approuvee + repasse 'idle' -> le daemon reprend.
    TRUST-RING : approuver une tache IRREVERSIBLE = privilegie -> ring <= TRUSTED requis (ACP/untrusted refuse)."""
    if int(ring) > TRUSTED_RING:
        return {"error": "ring insuffisant pour approve (irreversible) — valider via flux trusted",
                "ring": int(ring), "id": pid}
    proj = get_project(pid)
    if not proj:
        return {"error": "no such project", "id": pid}
    hit = False
    for t in proj["backlog"]:
        if t["id"] == task_id:
            t["approved"] = True
            hit = True
    _persist_backlog(pid, proj["backlog"])
    _set_status(pid, "idle")
    return {"id": pid, "approved": task_id, "found": hit, "status": "idle"}


def reject(pid: str, task_id: str, *, ring: int = TRUSTED_RING) -> dict:
    """Rejette la tache (skip) + repasse 'idle'. TRUST-RING : ring <= TRUSTED requis."""
    if int(ring) > TRUSTED_RING:
        return {"error": "ring insuffisant pour reject — valider via flux trusted", "ring": int(ring), "id": pid}
    proj = get_project(pid)
    if not proj:
        return {"error": "no such project", "id": pid}
    for t in proj["backlog"]:
        if t["id"] == task_id:
            t["rejected"] = True
    _persist_backlog(pid, proj["backlog"])
    _set_status(pid, "idle")
    return {"id": pid, "rejected": task_id, "status": "idle"}


def retry(pid: str, task_id: str, ring: int = TRUSTED_RING) -> dict:
    """Reprise ciblee d'UNE tache en echec : efface son seul etat d'echec + repasse 'idle'.
    Les autres taches (ex. deja 'done') ne sont jamais touchees. TRUST-RING : ring <= TRUSTED requis."""
    if int(ring) > TRUSTED_RING:
        return {"error": "ring insuffisant pour retry — valider via flux trusted", "ring": int(ring), "id": pid}
    proj = get_project(pid)
    if not proj:
        return {"error": "no such project", "id": pid}
    target = next((t for t in proj["backlog"] if t.get("id") == task_id), None)
    if target is None:
        return {"error": "no such task", "id": pid, "task_id": task_id, "found": False}
    if target.get("done"):
        return {"error": "tache deja terminee (done) — reprise refusee", "id": pid, "task_id": task_id, "found": True}
    if target.get("rejected"):
        return {"error": "tache rejetee — reprise refusee", "id": pid, "task_id": task_id, "found": True}
    if not target.get("failed") and target.get("execution_status") != "delegation_failed":
        return {"error": "tache non en echec — reprise refusee", "id": pid, "task_id": task_id, "found": True}
    prev_exec_id = target.get("execution_task_id")
    hist = list(target.get("retry_history") or [])
    hist.append({
        "execution_task_id": prev_exec_id,
        "cause_echec": target.get("cause_echec") or target.get("delegation_error"),
        "execution_status": target.get("execution_status"),
        "executant_reel": target.get("executant_reel"),
        "ts": time.time(),
    })
    for k in ("failed", "cause_echec", "execution_task_id", "job_id", "assign_frame_id",
              "execution_status", "executant_reel", "delegation_error", "livrables"):
        target.pop(k, None)
    target["retry_history"] = hist
    target["retry_count"] = len(hist)
    if prev_exec_id:
        target["retried_from"] = prev_exec_id
    _persist_backlog(pid, proj["backlog"])
    _set_status(pid, "idle")
    return {"id": pid, "retried": task_id, "previous_execution_task_id": prev_exec_id,
            "retry_count": target["retry_count"], "found": True, "status": "idle"}


def _promotion_status(plan_id: str) -> str | None:
    """Lit le statut d'une demande dans la promotion_queue du hub (read-only, best-effort)."""
    try:
        edb = str(ROOT / "RAG" / "embeddings.db")
        con = sqlite3.connect(f"file:{edb}?mode=ro", uri=True)
        row = con.execute("SELECT status FROM promotion_queue WHERE chunk_id=?", (plan_id,)).fetchone()
        con.close()
        return row[0] if row else None
    except Exception:
        return None


def _poll_approvals(status_fn=None) -> int:
    """P4 : pont approbation hub -> reprise cowork. Scanne les projets awaiting_approval, lit le
    statut de leur demande (promotion_queue) ; approved -> approve() (reprise), rejected -> reject().
    Rend la reprise EVENT-driven sans approve() CLI : l'humain valide via le flux hub natif."""
    sf = status_fn or _promotion_status
    n = 0
    init_db()
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT id, backlog FROM cowork_projects WHERE status='awaiting_approval'").fetchall()
    con.close()
    for r in rows:
        try:
            backlog = json.loads(r["backlog"] or "[]")
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_cowork.py', 423, exc_info=True)
            continue
        for t in backlog:
            plan_id = t.get("pending_plan_id")
            if not plan_id:
                continue
            st = sf(plan_id)
            if st == "approved":
                approve(r["id"], t["id"])
                n += 1
            elif st == "rejected":
                reject(r["id"], t["id"])
                n += 1
    return n


# ── Daemon supervise (single-instance guard + heartbeat, pattern NokidoTraceCollectorRich) ──
def _another_instance_alive() -> bool:
    try:
        import os as _os
        import psutil  # type: ignore

        me = _os.getpid()
        for p in psutil.process_iter(["pid", "cmdline"]):
            if p.info["pid"] == me:
                continue
            cl = " ".join(p.info.get("cmdline") or [])
            if "forge_cowork" in cl and "--selftest" not in cl and "--once" not in cl:
                return True
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_cowork.py', 452, exc_info=True)
    return False


def _beat(tick: int, active: int) -> None:
    try:
        import os as _os

        HEARTBEAT.parent.mkdir(parents=True, exist_ok=True)
        HEARTBEAT.write_text(json.dumps({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "pid": _os.getpid(),
            "tick": tick, "interval_s": INTERVAL, "active_projects": active}))
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_cowork.py', 465, exc_info=True)


def run_daemon(max_ticks: int | None = None) -> int:
    init_db()
    ticks = 0
    if max_ticks is None:
        # Guard GRACIEUX (idle-wait, comme NokidoTraceCollectorRich) : si une instance vit deja
        # (ex: orphan survivant a un restart superviseur), on reste VIVANT (heartbeat tick=-1) au lieu
        # d'exit -> evite la quick-fail quarantine ; relais auto quand l'orphan meurt (reboot).
        while _another_instance_alive():
            _beat(-1, 0)
            time.sleep(INTERVAL)
    while max_ticks is None or ticks < max_ticks:
        try:
            _poll_approvals()  # P4 : reprise auto sur approbation hub (promotion_queue)
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_cowork.py', 482, exc_info=True)
        active = list_active()
        for pid in active:
            try:
                run_once(pid)
            except Exception as e:
                print(f"[cowork] {pid} error: {e}", file=sys.stderr)
        ticks += 1
        if max_ticks is None:
            _beat(ticks, len(active))
        if max_ticks is None or ticks < max_ticks:
            time.sleep(INTERVAL)
    return 0


# ── Pilote autonome borne (coeur agnostique) ────────────────────────────────
# Decision owner 30/11 : autonomie bornee canalisee dans forge_cowork.
# Aucun appel LLM dans la selection ; aucun vocabulaire ni chemin prive ici.

INCONNU = "INCONNU"
_CHAMPS_SCORE = ("gain", "valeur_epistemique", "deblocage", "cout")
_STATUTS_FAITS = frozenset(
    {"FAIT", "FAITE", "DONE", "COMPLETED", "DEJA_FAITE", "OK", "SUCCES", "VALIDE", "PROUVE"}
)
_STATUTS_REFUTES = frozenset({"REFUTE", "REFUTEE", "REFUTED"})
_STATUTS_INCONNUS = frozenset({"INCONNU", "UNKNOWN", "TIMEOUT", "ILLISIBLE", "NA", "N/A", "?"})
_STATUTS_EN_VOL = frozenset({"EN_VOL", "EN_COURS", "RUNNING", "PENDING", "IN_FLIGHT", "SUBMITTED"})
_LOURDEURS_LOURDES = frozenset({"lourde", "lourd", "heavy", "haute", "high"})
_CLES_HIST_CONTENEUR = frozenset(
    {"faites", "done", "deja_faites", "refutees", "hypotheses_refutees", "en_vol", "en_cours", "historique"}
)


def _nombre_connu(val) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        return f if math.isfinite(f) else None
    return None


def _norm_texte(val) -> str:
    if not isinstance(val, str):
        return ""
    return " ".join(val.strip().lower().split())


def _norm_perimetre(val):
    if val is None:
        return None
    if isinstance(val, str):
        s = _norm_texte(val)
        if not s:
            return None
        if s.upper() in _STATUTS_INCONNUS:
            return "__INCONNU__"
        return s
    if isinstance(val, dict):
        return json.dumps(val, sort_keys=True, ensure_ascii=False) if val else None
    if isinstance(val, (list, tuple)):
        return tuple(_norm_perimetre(x) for x in val) if val else None
    return str(val)


def _est_lourde(item: dict) -> bool:
    if not isinstance(item, dict):
        return False
    if item.get("lourde") is True or item.get("heavy") is True:
        return True
    return str(item.get("lourdeur") or "").strip().lower() in _LOURDEURS_LOURDES


def _extraire_deps(cand: dict) -> list[str]:
    out: list[str] = []
    for cle in ("depend_de", "dependances"):
        raw = cand.get(cle)
        if not raw:
            continue
        items = [raw] if isinstance(raw, str) else (list(raw) if isinstance(raw, (list, tuple, set)) else [])
        for it in items:
            s = str(it).strip()
            if s and s not in out:
                out.append(s)
    return out


def _fusionner_source_historique(src, done_ids: set[str], en_vol_ids: set[str], refutees: list[dict]) -> None:
    if not src:
        return
    if isinstance(src, (set, frozenset)):
        for x in src:
            s = str(x).strip()
            if s:
                done_ids.add(s)
        return
    if isinstance(src, (list, tuple)):
        for item in src:
            if isinstance(item, str):
                s = item.strip()
                if s:
                    done_ids.add(s)
            elif isinstance(item, dict):
                cid = str(item.get("id") or "").strip()
                st = str(item.get("statut") or item.get("verdict") or item.get("status") or "").strip().upper()
                if st in _STATUTS_INCONNUS:
                    continue
                if item.get("refute") is True or st in _STATUTS_REFUTES:
                    refutees.append(dict(item))
                elif st in _STATUTS_EN_VOL:
                    if cid:
                        en_vol_ids.add(cid)
                elif item.get("fait") is True or st in _STATUTS_FAITS or not st:
                    if cid:
                        done_ids.add(cid)
        return
    if isinstance(src, dict):
        for cle in ("faites", "done", "deja_faites", "deps_satisfaites"):
            v = src.get(cle)
            if isinstance(v, (list, tuple, set, frozenset)):
                for x in v:
                    s = str(x).strip()
                    if s:
                        done_ids.add(s)
        for cle in ("en_vol", "en_cours"):
            v = src.get(cle)
            if isinstance(v, (list, tuple, set, frozenset)):
                for x in v:
                    s = str(x).strip()
                    if s:
                        en_vol_ids.add(s)
        for cle in ("refutees", "hypotheses_refutees"):
            v = src.get(cle)
            if isinstance(v, (list, tuple)):
                for r in v:
                    if isinstance(r, str) and r.strip():
                        refutees.append({"id": r.strip()})
                    elif isinstance(r, dict):
                        st = str(r.get("statut") or r.get("verdict") or r.get("status") or "").strip().upper()
                        if st not in _STATUTS_INCONNUS:
                            refutees.append(dict(r))
        if "historique" in src and src["historique"] is not src:
            _fusionner_source_historique(src["historique"], done_ids, en_vol_ids, refutees)
        for k, entry in src.items():
            if k in _CLES_HIST_CONTENEUR and isinstance(entry, (list, tuple, set, frozenset, dict)):
                continue
            if k == "deps_satisfaites" and isinstance(entry, (list, tuple, set, frozenset)):
                continue
            cid = str(k).strip()
            if not cid:
                continue
            if entry is True:
                done_ids.add(cid)
            elif entry is False or entry is None:
                continue
            elif isinstance(entry, str):
                st = entry.strip().upper()
                if st in _STATUTS_INCONNUS:
                    continue
                if st in _STATUTS_REFUTES:
                    refutees.append({"id": cid})
                elif st in _STATUTS_EN_VOL:
                    en_vol_ids.add(cid)
                elif st in _STATUTS_FAITS:
                    done_ids.add(cid)
            elif isinstance(entry, dict):
                st = str(entry.get("statut") or entry.get("verdict") or entry.get("status") or "").strip().upper()
                if st in _STATUTS_INCONNUS:
                    continue
                if entry.get("refute") is True or st in _STATUTS_REFUTES:
                    rec = dict(entry)
                    rec.setdefault("id", cid)
                    refutees.append(rec)
                elif st in _STATUTS_EN_VOL:
                    en_vol_ids.add(cid)
                elif entry.get("fait") is True or st in _STATUTS_FAITS or (not st and entry.get("refute") is not True):
                    done_ids.add(cid)


def _extraire_historique(historique, etat: dict) -> tuple[set[str], set[str], list[dict]]:
    done_ids: set[str] = set()
    en_vol_ids: set[str] = set()
    refutees: list[dict] = []
    _fusionner_source_historique(historique, done_ids, en_vol_ids, refutees)
    if isinstance(etat, dict):
        for cle in ("deja_faites", "deps_satisfaites"):
            v = etat.get(cle)
            if isinstance(v, (list, tuple, set, frozenset)):
                done_ids.update(str(x).strip() for x in v if str(x).strip())
        v_vol = etat.get("en_vol")
        if isinstance(v_vol, (list, tuple, set, frozenset)):
            en_vol_ids.update(str(x).strip() for x in v_vol if str(x).strip())
        for cle in ("refutees", "hypotheses_refutees"):
            v = etat.get(cle)
            if isinstance(v, (list, tuple)):
                for r in v:
                    if isinstance(r, str) and r.strip():
                        refutees.append({"id": r.strip()})
                    elif isinstance(r, dict):
                        st = str(r.get("statut") or r.get("verdict") or r.get("status") or "").strip().upper()
                        if st not in _STATUTS_INCONNUS:
                            refutees.append(dict(r))
    return done_ids, en_vol_ids, refutees


def _est_refutee_dans_perimetre(cand: dict, refutees: list[dict]) -> tuple[bool, str]:
    marq = cand.get("marqueurs") if isinstance(cand.get("marqueurs"), dict) else {}
    st = str(cand.get("statut") or cand.get("verdict") or "").strip().upper()
    if st not in _STATUTS_INCONNUS:
        if cand.get("refute") is True or marq.get("refute") is True or st in _STATUTS_REFUTES:
            perim_ref = _norm_perimetre(cand.get("perimetre_refute"))
            perim_c = _norm_perimetre(cand.get("perimetre"))
            if perim_ref is None or (perim_ref != "__INCONNU__" and perim_c == perim_ref):
                return True, f"refutee dans son perimetre exact ({cand.get('perimetre')})"

    cid = str(cand.get("id") or "").strip()
    chyp = _norm_texte(cand.get("hypothese"))
    if chyp.upper() in _STATUTS_INCONNUS:
        chyp = ""
    cperim = _norm_perimetre(cand.get("perimetre"))
    for r in refutees:
        if not isinstance(r, dict):
            continue
        rid = str(r.get("id") or "").strip()
        rhyp = _norm_texte(r.get("hypothese"))
        if rhyp.upper() in _STATUTS_INCONNUS:
            rhyp = ""
        rperim = _norm_perimetre(r.get("perimetre"))
        match_id = bool(cid and rid and cid == rid)
        match_hyp = bool(chyp and rhyp and chyp == rhyp)
        if not (match_id or match_hyp):
            continue
        if rperim == "__INCONNU__":
            continue
        preuve = f" (preuve: {r['preuve']})" if r.get("preuve") else ""
        if rperim is not None:
            if cperim != "__INCONNU__" and cperim == rperim:
                return True, f"refutee dans le perimetre exact '{r.get('perimetre')}'{preuve}"
        elif match_id or cperim is None:
            return True, f"refutee{preuve}"
    return False, ""


def _soins_actifs(etat: dict) -> tuple[bool, set[str], list[str]]:
    if not isinstance(etat, dict):
        return False, set(), []
    tr = str(etat.get("transition") or "").strip().upper()
    liste_soins = etat.get("soins") if isinstance(etat.get("soins"), (list, tuple)) else []
    soin_unique = etat.get("soin")
    actif = bool(
        tr == "SOIN"
        or etat.get("route_soin") is True
        or etat.get("soif_bloquee") is True
        or liste_soins
        or soin_unique
    )
    if not actif:
        return False, set(), []

    tokens: set[str] = set()
    labels: list[str] = []

    def _ajouter(obj) -> None:
        if isinstance(obj, str) and obj.strip():
            tokens.add(obj.strip().lower())
            labels.append(obj.strip())
        elif isinstance(obj, dict):
            cl = str(obj.get("classe") or "").strip()
            ch = str(obj.get("champ") or "").strip()
            sid = str(obj.get("id") or "").strip()
            for x in (cl, ch, sid):
                if x:
                    tokens.add(x.lower())
            if cl and ch:
                tokens.add(f"{cl.lower()}:{ch.lower()}")
                labels.append(f"{cl}[{ch}]")
            elif cl or ch or sid:
                labels.append(cl or ch or sid)

    for s in liste_soins:
        _ajouter(s)
    if soin_unique and not isinstance(soin_unique, bool):
        _ajouter(soin_unique)
    cl_top = etat.get("classe_soin")
    if isinstance(cl_top, str) and cl_top.strip():
        tokens.add(cl_top.strip().lower())
        if not labels:
            labels.append(cl_top.strip())
    return True, tokens, labels


def _soigne_etat(cand: dict, soin_tokens: set[str]) -> bool:
    has_targets = False
    cand_tokens: set[str] = set()
    generic_soin = False
    for cle in ("soins", "soigne", "remede_soin", "remede_pour"):
        val = cand.get(cle)
        if val is True:
            generic_soin = True
        elif isinstance(val, str) and val.strip():
            has_targets = True
            cand_tokens.add(val.strip().lower())
        elif isinstance(val, (list, tuple, set, frozenset)):
            for x in val:
                if isinstance(x, str) and x.strip():
                    has_targets = True
                    cand_tokens.add(x.strip().lower())
    if has_targets:
        if "*" in cand_tokens or not soin_tokens:
            return True
        return bool(cand_tokens & soin_tokens)
    if generic_soin:
        return True
    return (
        str(cand.get("type") or "").strip().lower() == "soin"
        or str(cand.get("couche") or "").strip().upper() == "SOIN"
    )


def selectionner_experience(
    etat: dict | None,
    candidates: list[dict] | None,
    historique=None,
    budget: dict | None = None,
) -> dict:
    """Selecteur DETERMINISTE d'experience (aucun appel LLM, aucune mutation des entrees).

    Inhibiteurs LEXICOGRAPHIQUES avant tout score :
      (1) refutee dans son perimetre exact -> inhibee (REFUTE) ;
      (2) deja faite -> pas de repetition (DEJA_FAITE) ;
      (3) dependance non satisfaite -> BLOQUE_PAR_DEPENDANCE ;
      (4) INCONNU jamais lu comme negatif ;
      (5) si `etat` porte un SOIN : seules les candidates qui le soignent sont eligibles.

    Score : gain * valeur_epistemique * deblocage - cout.
    Champs manquants = INCONNU (candidate classee apres les connues, jamais convertie en 0 silencieux).
    Rend {choix, classement, inhibees[{id, motif}], raison}.
    """
    etat_d = etat if isinstance(etat, dict) else {}
    budget_d = dict(budget) if isinstance(budget, dict) else {}
    cands = [c for c in (candidates or []) if isinstance(c, dict)]

    if str(etat_d.get("transition") or "").strip().upper() == "CLOS" or etat_d.get("clos") is True:
        inhib = [
            {"id": str(c.get("id") or f"candidate_{i}").strip(), "motif": "MISSION_CLOSE", "detail": "etat CLOS"}
            for i, c in enumerate(cands)
        ]
        return {"choix": None, "classement": [], "inhibees": inhib, "raison": "etat CLOS : aucune experience a lancer"}

    plafond_j = budget_d.get("plafond_jour", budget_d.get("plafond_journalier", budget_d.get("max_par_jour")))
    lances_j = int(budget_d.get("lances_aujourdhui") or 0)
    if budget_d.get("epuise") is True or (plafond_j is not None and lances_j >= int(plafond_j)):
        inhib = [
            {"id": str(c.get("id") or f"candidate_{i}").strip(), "motif": "BUDGET_EPUISE", "detail": "plafond atteint"}
            for i, c in enumerate(cands)
        ]
        return {
            "choix": None,
            "classement": [],
            "inhibees": inhib,
            "raison": f"budget epuise ({lances_j}/{plafond_j}) : aucune experience selectionnee",
        }

    done_ids, en_vol_ids, refutees = _extraire_historique(historique, etat_d)
    soin_actif, soin_tokens, soin_labels = _soins_actifs(etat_d)

    lourdes_en_vol = int(budget_d.get("lourdes_en_vol") or 0)
    max_lourdes = budget_d.get("max_lourdes_en_vol")
    if max_lourdes is None and lourdes_en_vol > 0:
        max_lourdes = 1
    bloque_lourde = max_lourdes is not None and lourdes_en_vol >= int(max_lourdes)
    max_cout = _nombre_connu(budget_d.get("max_cout"))

    inhibees: list[dict] = []
    eligibles: list[dict] = []

    for i, c in enumerate(cands):
        cid = str(c.get("id") or f"candidate_{i}").strip()

        # (1) Refutee dans son perimetre exact
        est_ref, detail_ref = _est_refutee_dans_perimetre(c, refutees)
        if est_ref:
            inhibees.append({"id": cid, "motif": "REFUTE", "detail": detail_ref})
            continue

        # (2) Deja faite (ou deja en vol)
        marq = c.get("marqueurs") if isinstance(c.get("marqueurs"), dict) else {}
        st_c = str(c.get("statut") or c.get("verdict") or "").strip().upper()
        if cid in done_ids or c.get("fait") is True or marq.get("fait") is True or st_c in _STATUTS_FAITS:
            inhibees.append({"id": cid, "motif": "DEJA_FAITE", "detail": "deja executee (pas de repetition)"})
            continue
        if cid in en_vol_ids:
            inhibees.append({"id": cid, "motif": "EN_VOL", "detail": "experience deja en vol"})
            continue

        # (3) Dependance non satisfaite
        deps = _extraire_deps(c)
        manquantes = [d for d in deps if d not in done_ids]
        if manquantes:
            inhibees.append(
                {
                    "id": cid,
                    "motif": "BLOQUE_PAR_DEPENDANCE",
                    "detail": "dependance(s) non satisfaite(s) : " + ", ".join(manquantes),
                }
            )
            continue

        # (5) SOIN dans l'etat : seules les candidates qui le soignent sont eligibles
        if soin_actif and not _soigne_etat(c, soin_tokens):
            inhibees.append(
                {
                    "id": cid,
                    "motif": "SOIN_PRIORITAIRE",
                    "detail": "etat en SOIN (" + (", ".join(soin_labels) or "actif") + ") : candidate non remede",
                }
            )
            continue

        # Gardes budgetaires par candidate (une lourde en vol / plafond cout)
        if bloque_lourde and _est_lourde(c):
            inhibees.append(
                {
                    "id": cid,
                    "motif": "LOURDE_EN_VOL",
                    "detail": f"plafond lourdes en vol atteint ({lourdes_en_vol}/{max_lourdes})",
                }
            )
            continue
        cout_val = _nombre_connu(c.get("cout"))
        if max_cout is not None and cout_val is not None and cout_val > max_cout:
            inhibees.append({"id": cid, "motif": "BUDGET_COUT", "detail": f"cout {cout_val} > max_cout {max_cout}"})
            continue

        # (4) Calcul du score : champs manquants = INCONNU, jamais 0 silencieux
        vals = {k: _nombre_connu(c.get(k)) for k in _CHAMPS_SCORE}
        inconnus = [k for k in _CHAMPS_SCORE if vals[k] is None]
        if not inconnus:
            # Formule ADDITIVE (owner 01/12) : l'ancienne multiplicative annulait toute piste de SOIF a gain 0.
            score = (vals["gain"] + 10.0 * vals["valeur_epistemique"]) * vals["deblocage"] - vals["cout"]
            score_connu = True
        else:
            score = INCONNU
            score_connu = False

        entree = dict(c)
        for k in _CHAMPS_SCORE:
            if vals[k] is None:
                entree[k] = INCONNU
        entree.update({"id": cid, "score": score, "score_connu": score_connu, "champs_inconnus": inconnus})
        eligibles.append(entree)

    classement = sorted(
        eligibles,
        key=_cle_classement,
    )
    choix = classement[0] if classement else None

    if choix is not None:
        prefixe = f"SOIN actif ({', '.join(soin_labels) or 'soin'}) : " if soin_actif else ""
        if choix["score_connu"]:
            raison = f"{prefixe}candidate '{choix['id']}' retenue (score={choix['score']:.4g}, {len(inhibees)} inhibee(s))"
        else:
            raison = (
                f"{prefixe}candidate '{choix['id']}' retenue avec score INCONNU "
                f"(champs manquants : {', '.join(choix['champs_inconnus'])} ; {len(inhibees)} inhibee(s))"
            )
    elif soin_actif:
        raison = f"aucune candidate remede pour le SOIN actif ({', '.join(soin_labels) or 'soin'})"
    elif inhibees:
        motifs = ", ".join(sorted({x["motif"] for x in inhibees}))
        raison = f"aucune candidate eligible ({len(inhibees)} inhibee(s) : {motifs})"
    else:
        raison = "aucune candidate fournie"

    return {"choix": choix, "classement": classement, "inhibees": inhibees, "raison": raison}


def _meme_jour_utc(ts_a, ts_b: float) -> bool:
    if not isinstance(ts_a, (int, float)) or isinstance(ts_a, bool):
        return False
    return datetime.fromtimestamp(float(ts_a), tz=timezone.utc).date() == datetime.fromtimestamp(ts_b, tz=timezone.utc).date()


def _verifier_admission_ressources(*, heavy: bool = True, lane: str | None = None) -> dict:
    """Interroge forge_lane_admission.check_ressources (fail-closed si indisponible)."""
    try:
        from nokido_agent.app import forge_lane_admission as _fla

        return dict(_fla.check_ressources(heavy=heavy, lane=lane))
    except Exception as exc:  # noqa: BLE001 — fail-closed
        return {"ok": False, "reason": f"admission ressources indisponible ({type(exc).__name__}: {exc})"}


def _appeler_admission(adm_fn, *, heavy: bool, lane: str | None) -> dict:
    try:
        try:
            res = adm_fn(heavy=heavy, lane=lane)
        except TypeError:
            try:
                res = adm_fn(heavy=heavy)
            except TypeError:
                res = adm_fn()
    except Exception as exc:  # noqa: BLE001 — fail-closed
        return {"ok": False, "reason": f"admission ressources en erreur ({type(exc).__name__}: {exc})"}
    if isinstance(res, dict):
        return dict(res)
    return {"ok": bool(res), "reason": "" if res else "refus admission ressources"}


def _formater_entree_journal(
    *,
    horodatage: str,
    decision: str,
    raison: str,
    choix: dict | None = None,
    inhibees: list[dict] | None = None,
    classement: list | None = None,
) -> str:
    cid = str((choix or {}).get("id") or "aucune")
    hyp = str((choix or {}).get("hypothese") or (choix or {}).get("description") or "—")
    issue = str((choix or {}).get("issue_attendue") or (choix or {}).get("methode") or "—")
    def _val_ou_inconnu(d: dict, cle: str):
        v = d.get(cle)
        return INCONNU if (v is None or (isinstance(v, str) and not v.strip())) else v

    if choix:
        gain = _val_ou_inconnu(choix, "gain")
        ve = _val_ou_inconnu(choix, "valeur_epistemique")
        deb = _val_ou_inconnu(choix, "deblocage")
        sc = _val_ou_inconnu(choix, "score")
        gain_txt = f"gain={gain} ; valeur_epistemique={ve} ; deblocage={deb} ; score={sc}"
        cout = _val_ou_inconnu(choix, "cout")
        lourd = choix.get("lourdeur") or ("lourde" if _est_lourde(choix) else "legere")
        deps = ", ".join(_extraire_deps(choix)) or "aucune"
        cout_txt = f"cout={cout} ; lourdeur={lourd} ; depend_de={deps}"
        cand_txt = f"{cid} — {hyp}"
    else:
        cand_txt, gain_txt, cout_txt = "aucune", "—", "—"

    if inhibees:
        inhib_txt = " ; ".join(f"{x.get('id')}: {x.get('motif')}" for x in inhibees[:12])
        if len(inhibees) > 12:
            inhib_txt += f" (+{len(inhibees) - 12})"
    else:
        inhib_txt = "aucun"

    def _cell(s: str) -> str:
        return str(s).replace("\n", " ").replace("|", "/")

    lignes_classement = []
    if classement is not None:
        # 01/12 (owner) : le dry-run conserve le classement INTEGRAL, pas seulement le choix.
        def _rang(x) -> str:
            if isinstance(x, dict):
                return f"{x.get('id')} (score={_val_ou_inconnu(x, 'score')})"
            return str(x)
        txt = " > ".join(_rang(x) for x in classement) if classement else "vide"
        lignes_classement = [f"| Classement intégral | {_cell(txt)} |"]

    return "\n".join(
        [
            f"### Pilote — {horodatage} — {decision} ({cid})",
            "| Champ | Contenu |",
            "|---|---|",
            f"| Candidate | {_cell(cand_txt)} |",
            f"| Issue attendue | {_cell(issue)} |",
            f"| Gain / valeur épistémique | {_cell(gain_txt)} |",
            f"| Coût / dépendances | {_cell(cout_txt)} |",
            f"| Inhibiteurs connus | {_cell(inhib_txt)} |",
            *lignes_classement,
            f"| Décision | {_cell(decision)} — {_cell(raison)} |",
            "| Résultat observé | — |",
        ]
    )


def _cle_classement(x: dict) -> tuple:
    """Owner 01/12 : connues par score decroissant ; INCONNU jamais 0, apres les connues, par nombre d'inconnus ;
    ex-aequo : deblocage desc, valeur_epistemique desc, cout asc, puis id (un axe INCONNU se range apres les connus)."""
    def _axe(cle: str, signe: float) -> tuple:
        v = _nombre_connu(x.get(cle))
        return (1, 0.0) if v is None else (0, signe * v)

    departage = (_axe("deblocage", -1.0), _axe("valeur_epistemique", -1.0), _axe("cout", 1.0), x["id"])
    if x["score_connu"]:
        return (0, -x["score"], *departage)
    return (1, len(x["champs_inconnus"]), *departage)


def _ecrire_journal_pilote(
    journal,
    *,
    now_ts: float,
    decision: str,
    raison: str,
    choix: dict | None = None,
    inhibees: list[dict] | None = None,
    classement: list | None = None,
) -> bool:
    horodatage = datetime.fromtimestamp(now_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    md = _formater_entree_journal(
        horodatage=horodatage, decision=decision, raison=raison, choix=choix, inhibees=inhibees,
        classement=classement,
    )
    entree = {
        "ts": now_ts,
        "horodatage": horodatage,
        "decision": decision,
        "raison": raison,
        "choix": dict(choix) if isinstance(choix, dict) else None,
        "inhibees": list(inhibees or []),
        "classement": list(classement) if classement is not None else None,
        "markdown": md,
    }
    if callable(journal):
        journal(entree)
        return True
    if isinstance(journal, (str, Path)):
        p = Path(journal)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write("\n" + md + "\n")
        return True
    return False


def _construire_description_candidate(choix: dict) -> str:
    desc = choix.get("description")
    if isinstance(desc, str) and desc.strip() and desc.strip().upper() != INCONNU:
        return desc.strip()
    cm = choix.get("consigne_modele")
    if isinstance(cm, str) and cm.strip() and cm.strip().upper() != INCONNU:
        return cm.strip()
    morceaux = [f"Experience {choix['id']}"]
    for cle in ("hypothese", "couche", "methode", "perimetre", "fiche_source"):
        v = choix.get(cle)
        if v is not None and str(v).strip() and str(v).strip().upper() != INCONNU:
            morceaux.append(f"{cle}={v}")
    return " | ".join(morceaux)


def pilote_tick(
    pid: str,
    *,
    source_etat,
    source_candidates,
    journal,
    budget: dict | None,
    lancer: bool = True,
    fichier_arret: str | Path | None = None,
    source_historique=None,
    admission_fn=None,
    maintenant: float | None = None,
    ring: int = TRUSTED_RING,
) -> dict:
    """Un tick du pilote autonome borne dans forge_cowork.

    1. Verifie le fichier d'arret (si present -> rien lance, raison journalisee).
    2. Lit l'etat et les candidates, fusionne l'historique du projet.
    3. Verifie le budget : plafond journalier N, une lourde en vol au plus, admission RAM.
    4. Selectionne deterministiquement via `selectionner_experience`.
    5. Ecrit UNE entree au journal (gabarit) AVANT tout lancement, puis approuve (`approve`)
       et soumet (`_submit_execution_task`).
    """
    now_ts = time.time() if maintenant is None else float(maintenant)
    budget_d = dict(budget) if isinstance(budget, dict) else {}
    proj = get_project(pid)

    stop_raw = (
        fichier_arret
        or budget_d.get("fichier_arret")
        or budget_d.get("stop_file")
        or ((proj or {}).get("context_refs") or {}).get("fichier_arret")
    )
    if stop_raw is not None and Path(stop_raw).exists():
        raison = f"arret demande : fichier d'arret present ({stop_raw})"
        _ecrire_journal_pilote(journal, now_ts=now_ts, decision="ARRET", raison=raison)
        return {
            "ok": True,
            "pid": pid,
            "decision": "arret",
            "lance": False,
            "choix": None,
            "raison": raison,
            "journalise": True,
        }

    if not proj:
        raison = f"projet introuvable : {pid}"
        _ecrire_journal_pilote(journal, now_ts=now_ts, decision="ERREUR", raison=raison)
        return {
            "ok": False,
            "pid": pid,
            "decision": "erreur",
            "lance": False,
            "choix": None,
            "raison": raison,
            "journalise": True,
        }

    try:
        etat = source_etat() if callable(source_etat) else source_etat
        if not isinstance(etat, dict):
            raise TypeError(f"etat attendu dict, recu {type(etat).__name__}")
    except Exception as exc:  # noqa: BLE001 — fail-closed
        raison = f"source_etat illisible ({type(exc).__name__}: {exc})"
        _ecrire_journal_pilote(journal, now_ts=now_ts, decision="ARRET", raison=raison)
        return {"ok": False, "pid": pid, "decision": "erreur_etat", "lance": False, "choix": None, "raison": raison, "journalise": True}

    try:
        if callable(source_candidates):
            brut_cands = source_candidates()
        elif isinstance(source_candidates, (str, Path)):
            brut_cands = json.loads(Path(source_candidates).read_text(encoding="utf-8"))
        else:
            brut_cands = source_candidates
        if isinstance(brut_cands, dict):
            brut_cands = brut_cands.get("experiences") or brut_cands.get("candidates") or []
        if not isinstance(brut_cands, list):
            raise TypeError(f"candidates attendues list, recu {type(brut_cands).__name__}")
        candidates = list(brut_cands)
    except Exception as exc:  # noqa: BLE001 — fail-closed
        raison = f"source_candidates illisible ({type(exc).__name__}: {exc})"
        _ecrire_journal_pilote(journal, now_ts=now_ts, decision="ARRET", raison=raison)
        return {"ok": False, "pid": pid, "decision": "erreur_candidates", "lance": False, "choix": None, "raison": raison, "journalise": True}

    # Etat vivant du backlog du projet (termine / en vol / lourdes en vol / lances aujourd'hui)
    backlog = list(proj.get("backlog") or [])
    backlog_modifie = False
    backlog_done: set[str] = set()
    backlog_en_vol: set[str] = set()
    backlog_lourdes_en_vol = 0
    backlog_lances_jour = 0

    for t in backlog:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("id") or "").strip()
        if _meme_jour_utc(t.get("launched_at"), now_ts):
            backlog_lances_jour += 1
        exec_id = t.get("execution_task_id")
        if exec_id and not t.get("done") and not t.get("failed") and not t.get("rejected"):
            info = _read_execution_state(str(exec_id))
            if info:
                st = info["status"]
                cause = info["cause_echec"]
                if st in _TASKS_DONE and not cause:
                    t.update(done=True, en_vol=False, execution_status=st)
                    backlog_modifie = True
                elif st in _TASKS_FAIL or (st in _TASKS_DONE and cause):
                    t.update(failed=True, en_vol=False, cause_echec=cause or st, execution_status=st)
                    backlog_modifie = True
        if t.get("done"):
            if tid:
                backlog_done.add(tid)
        elif (exec_id or t.get("en_vol")) and not t.get("failed") and not t.get("rejected"):
            if tid:
                backlog_en_vol.add(tid)
            if _est_lourde(t):
                backlog_lourdes_en_vol += 1

    if backlog_modifie:
        _persist_backlog(pid, backlog)

    # Plafond journalier N
    plafond_jour = budget_d.get("plafond_jour", budget_d.get("plafond_journalier", budget_d.get("max_par_jour")))
    lances_jour = max(backlog_lances_jour, int(budget_d.get("lances_aujourdhui") or 0))
    if budget_d.get("epuise") is True or (plafond_jour is not None and lances_jour >= int(plafond_jour)):
        raison = f"budget journalier epuise ({lances_jour}/{plafond_jour})"
        _ecrire_journal_pilote(journal, now_ts=now_ts, decision="différé : budget épuisé", raison=raison)
        return {
            "ok": True,
            "pid": pid,
            "decision": "budget_epuise",
            "lance": False,
            "choix": None,
            "raison": raison,
            "journalise": True,
        }

    # Fusion de l'historique (source externe + budget + etat + backlog projet)
    done_all: set[str] = set(backlog_done)
    en_vol_all: set[str] = set(backlog_en_vol)
    refutees_all: list[dict] = []
    hist_ext = source_historique() if callable(source_historique) else source_historique
    for src in (hist_ext, budget_d.get("historique"), etat.get("historique")):
        _fusionner_source_historique(src, done_all, en_vol_all, refutees_all)
    hist_fusionne = {"faites": sorted(done_all), "en_vol": sorted(en_vol_all), "refutees": refutees_all}

    lourdes_en_vol = max(backlog_lourdes_en_vol, int(budget_d.get("lourdes_en_vol") or 0))
    max_lourdes = int(budget_d.get("max_lourdes_en_vol", 1))
    budget_sel = {
        **budget_d,
        "lourdes_en_vol": lourdes_en_vol,
        "max_lourdes_en_vol": max_lourdes,
        "lances_aujourdhui": lances_jour,
    }
    sel = selectionner_experience(etat, candidates, hist_fusionne, budget_sel)
    choix = sel["choix"]
    if choix is None:
        _ecrire_journal_pilote(
            journal,
            now_ts=now_ts,
            decision="aucune candidate éligible",
            raison=sel["raison"],
            inhibees=sel["inhibees"],
        )
        return {
            "ok": True,
            "pid": pid,
            "decision": "aucune_eligible",
            "lance": False,
            "choix": None,
            "selection": sel,
            "raison": sel["raison"],
            "journalise": True,
        }

    # Dry-run (owner 01/12) : lancer=False = simulation SANS effet d'execution. Branche placee AVANT l'admission
    # RAM : ni admission, ni approve, ni soumission ; proposition + classement integral + inhibiteurs au journal.
    if not lancer:
        _ecrire_journal_pilote(
            journal,
            now_ts=now_ts,
            decision="proposé (lancer=False)",
            raison=sel["raison"],
            choix=choix,
            inhibees=sel["inhibees"],
            classement=sel.get("classement"),
        )
        return {
            "ok": True,
            "pid": pid,
            "decision": "propose",
            "lance": False,
            "choix": choix,
            "selection": sel,
            "classement": sel.get("classement"),
            "raison": sel["raison"],
            "journalise": True,
        }

    # Admission RAM (refus RAM = ne pas lancer, journaliser "différé : RAM")
    adm_fn = admission_fn or budget_d.get("admission_fn") or _verifier_admission_ressources
    adm_res = _appeler_admission(adm_fn, heavy=True, lane=budget_d.get("lane"))
    if not adm_res.get("ok"):
        motif_ram = str(adm_res.get("reason") or "admission RAM refusee")
        raison_ram = f"différé : RAM ({motif_ram})"
        _ecrire_journal_pilote(
            journal,
            now_ts=now_ts,
            decision="différé : RAM",
            raison=raison_ram,
            choix=choix,
            inhibees=sel["inhibees"],
        )
        return {
            "ok": True,
            "pid": pid,
            "decision": "differe_ram",
            "lance": False,
            "choix": choix,
            "selection": sel,
            "admission": adm_res,
            "raison": raison_ram,
            "journalise": True,
        }

    # Preparation de l'entree backlog pour approve + _submit_execution_task
    task_id = str(choix["id"])
    task_item = next((t for t in backlog if isinstance(t, dict) and t.get("id") == task_id), None)
    task_spec = {
        "id": task_id,
        "description": _construire_description_candidate(choix),
        "type": str(choix.get("type") or "code"),
        "reversible": False,
        "approved": False,
        "agent": str(choix.get("agent") or "AUTO"),
        "priority": int(choix.get("priority", 5)),
        "lourdeur": choix.get("lourdeur") or ("lourde" if _est_lourde(choix) else "legere"),
        "lourde": _est_lourde(choix),
        "depend_de": _extraire_deps(choix),
        **({"contrat": choix["contrat"]} if choix.get("contrat") is not None else {}),
        **({"livrable": choix["livrable"]} if choix.get("livrable") is not None else {}),
    }
    if task_item is None:
        backlog.append(task_spec)
    else:
        task_item.update(task_spec)
    _persist_backlog(pid, backlog)

    # ORDRE STRICT : journaliser la decision AVANT approbation et soumission
    _ecrire_journal_pilote(
        journal,
        now_ts=now_ts,
        decision="lancer",
        raison=sel["raison"],
        choix=choix,
        inhibees=sel["inhibees"],
    )

    app_res = approve(pid, task_id, ring=ring)
    if app_res.get("error"):
        return {
            "ok": False,
            "pid": pid,
            "decision": "refus_approbation",
            "lance": False,
            "choix": choix,
            "selection": sel,
            "approve": app_res,
            "error": app_res["error"],
            "raison": app_res["error"],
            "journalise": True,
        }

    proj_apres = get_project(pid) or proj
    backlog_apres = list(proj_apres.get("backlog") or [])
    task_approuvee = next((t for t in backlog_apres if isinstance(t, dict) and t.get("id") == task_id), task_spec)
    by_id = {str(it["id"]): it for it in backlog_apres if isinstance(it, dict) and it.get("id")}
    exec_deps = [
        str(by_id[d]["execution_task_id"])
        for d in _extraire_deps(choix)
        if d in by_id and by_id[d].get("execution_task_id")
    ]

    resp, err = _submit_execution_task(proj_apres, task_approuvee, exec_deps or None)
    if resp is None:
        task_approuvee.update(execution_status="delegation_failed", delegation_error=err, en_vol=False)
        _persist_backlog(pid, backlog_apres)
        return {
            "ok": False,
            "pid": pid,
            "decision": "echec_soumission",
            "lance": False,
            "choix": choix,
            "task_id": task_id,
            "selection": sel,
            "approve": app_res,
            "error": err,
            "raison": str(err or "echec soumission"),
            "journalise": True,
        }

    task_approuvee.update(
        execution_task_id=resp["task_id"],
        job_id=resp.get("job_id") or resp["task_id"],
        execution_status="pending",
        launched_at=now_ts,
        en_vol=True,
        **({"assign_frame_id": resp["frame_id"]} if resp.get("frame_id") else {}),
    )
    _persist_backlog(pid, backlog_apres)
    _set_status(pid, "running")
    return {
        "ok": True,
        "pid": pid,
        "decision": "lancer",
        "lance": True,
        "choix": choix,
        "task_id": task_id,
        "execution_task_id": resp["task_id"],
        "selection": sel,
        "approve": app_res,
        "admission": adm_res,
        "raison": sel["raison"],
        "journalise": True,
    }


def _selftest() -> int:
    """Chaine end-to-end SANS hub/cloud (LLM stubbe) : create -> run_once -> assert artefact+checkpoint+digest."""
    init_db()
    pid = create_project("Draft README for the cowork PoC",
                         [{"description": "Draft a short README.md", "type": "doc", "reversible": True}])
    stub = lambda t: "# Cowork PoC\n\nGenerated by the cowork loop (selftest stub).\n"
    res = run_once(pid, llm=stub)
    assert res.get("status") == "completed", res
    cp = res["checkpoints"][0]
    assert Path(cp["path"]).exists() and cp["sha256"] and cp["bytes"] > 0, cp
    review = ART_DIR / pid / "review.jsonl"
    assert review.exists() and review.read_text(encoding="utf-8").strip(), "digest review.jsonl manquant"
    proj = get_project(pid)
    assert proj["status"] == "completed", proj
    print(f"COWORK-P1 OK | project={pid} status=completed | artifact={Path(cp['path']).name} "
          f"sha={cp['sha256'][:12]} bytes={cp['bytes']} | digest=review.jsonl | DB dediee (mono-writer hub intact)")
    # P2 : gate irreversible + park / resume
    pid2 = create_project("Deploy a config change",
                          [{"description": "reversible note", "type": "doc", "reversible": True},
                           {"description": "irreversible deploy", "type": "doc", "reversible": False}])
    r = run_once(pid2, llm=stub)
    assert r["status"] == "awaiting_approval" and r.get("parked"), r
    assert get_project(pid2)["status"] == "awaiting_approval", get_project(pid2)
    tid = [t["id"] for t in get_project(pid2)["backlog"] if not t["reversible"]][0]
    approve(pid2, tid)
    assert get_project(pid2)["status"] == "idle", get_project(pid2)
    r2 = run_once(pid2, llm=stub)
    assert r2["status"] == "completed", r2
    print(f"COWORK-P2 OK | task1 run -> task2 irreversible PARK (awaiting_approval) "
          f"-> approve -> resume -> completed (park-and-continue + event resume)")
    # P3 : initiative bornee (grounder-vettee) + checkpoint code AST + rollback
    gen_stub = ('[{"description":"write changelog","type":"doc","reversible":true},'
                '{"description":"BAD risky deploy","type":"code","reversible":false}]')
    ground_stub = lambda claim: {"verdict": "REFUTED" if "BAD" in claim else "GROUNDED"}
    pid3 = create_project("Maintain docs", [])
    pr = propose_next(pid3, llm=lambda p: gen_stub, ground_fn=ground_stub)
    assert pr["accepted"] == 1 and pr["rejected"] == 1, pr  # 'BAD' rejete par le grounder
    okcp = checkpoint(pid3, {"id": "c_ok", "type": "code"}, "x = 1\n")
    assert okcp.get("ast_ok") is True, okcp
    badcp = checkpoint(pid3, {"id": "c_bad", "type": "code"}, "def (:\n")
    assert badcp.get("ast_ok") is False, badcp
    print(f"COWORK-P3 OK | initiative bornee grounder-vettee (1 accepte / 1 REFUTED) "
          f"+ checkpoint code AST (valide ok / invalide ko) + rollback prev")
    # P4 : pont approbation hub (promotion_queue) -> reprise auto
    pid4 = create_project("P4 deploy", [{"description": "irrev step", "type": "doc", "reversible": False}])
    run_once(pid4, llm=stub)
    assert get_project(pid4)["status"] == "awaiting_approval", get_project(pid4)
    p4 = get_project(pid4)
    p4["backlog"][0]["pending_plan_id"] = "testplan"
    _persist_backlog(pid4, p4["backlog"])
    nres = _poll_approvals(status_fn=lambda pl: "approved" if pl == "testplan" else None)
    assert nres == 1 and get_project(pid4)["status"] == "idle", get_project(pid4)
    # TRUST-RING : approve depuis un ring non-trusted (ACP/untrusted=4) refuse
    assert "ring insuffisant" in approve("x", "t", ring=4).get("error", ""), "trust-ring gate KO"
    print(f"COWORK-P4 OK | poll auto-resume (event-driven) + TRUST-RING gate (approve ring>TRUSTED refuse)")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    if "--propose" in sys.argv:
        i = sys.argv.index("--propose")
        print(json.dumps(propose_next(sys.argv[i + 1]), ensure_ascii=True))
        raise SystemExit(0)
    if "--approve" in sys.argv:
        i = sys.argv.index("--approve")
        print(json.dumps(approve(sys.argv[i + 1], sys.argv[i + 2]), ensure_ascii=False))
        raise SystemExit(0)
    if "--reject" in sys.argv:
        i = sys.argv.index("--reject")
        print(json.dumps(reject(sys.argv[i + 1], sys.argv[i + 2]), ensure_ascii=False))
        raise SystemExit(0)
    if "--retry" in sys.argv:
        i = sys.argv.index("--retry")
        print(json.dumps(retry(sys.argv[i + 1], sys.argv[i + 2]), ensure_ascii=False))
        raise SystemExit(0)
    if "--once" in sys.argv:
        i = sys.argv.index("--once")
        pid = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
        print(json.dumps(run_once(pid), ensure_ascii=False, indent=2))
        raise SystemExit(0)
    raise SystemExit(run_daemon())

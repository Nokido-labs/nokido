"""
forge_durable.py — durable execution (Temporal pattern) on Nokido SQLite.

Mined from temporalio/temporal: durable, RESUMABLE multi-step workflows WITHOUT a
Go temporal server. Each step's result is event-sourced in SQLite; on crash/restart
the workflow REPLAYS — completed steps return their stored result (skipped, exactly
once), execution resumes at the first incomplete step. Per-step retries + backoff.
Steps ("activities") are the side-effecting calls (LLM / exec / HTTP).

Upgrades the doctrine's "deport long multi-step" deliverable: a deported workflow
becomes crash-resilient + exactly-once-per-step, instead of run_job's re-run-from-
scratch. A real `temporal server start-dev` is an optional heavyweight alternative;
this is the sovereign local-first version (pure stdlib + SQLite, no install).

    wf = DurableWorkflow("ingest_repo_42")
    a = wf.step("clone", clone_fn, url)         # runs once; replayed after a crash
    b = wf.step("ingest", ingest_fn, a)         # resumes HERE if it died after clone
    wf.complete()
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "RAG" / "durable.db"
_DEFAULT_WORKFLOW_DB = ROOT / "RAG" / "execution_traces.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS durable_steps (
    run_id TEXT NOT NULL,
    step TEXT NOT NULL,
    status TEXT NOT NULL,
    result_json TEXT,
    input_hash TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    updated REAL NOT NULL,
    PRIMARY KEY (run_id, step)
);
CREATE TABLE IF NOT EXISTS durable_runs (
    run_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    started REAL NOT NULL,
    updated REAL NOT NULL
);
"""


class DurableError(RuntimeError):
    pass


class WorkflowPaused(Exception):
    """Levée quand un workflow attend un signal (ex: approbation humaine avant un effet
    irréversible). Le run reste 'paused' ; fournir le signal au re-run le débloque."""

    def __init__(self, run_id: str, reason: str):
        super().__init__(f"workflow {run_id} paused: {reason}")
        self.run_id, self.reason = run_id, reason


class WorkflowDivergence(Exception):
    """Levée au REPLAY quand une activity deja completee est rappelee avec d'AUTRES entrees.

    Audit ChatGPT web du 15/10, verifie : `input_hash` etait ecrit mais jamais relu, donc une meme
    `step_key` appelee avec des entrees differentes rendait l'ANCIENNE sortie en silence. Ni rejouer
    la sortie perimee, ni re-executer l'effet de bord (il a deja eu lieu) : on s'arrete et on le dit."""

    def __init__(self, run_id: str, step_key: str, attendu: str, recu: str):
        super().__init__(f"workflow {run_id} : activity {step_key!r} rappelee avec d'autres entrees "
                         f"(hash enregistre {attendu}, recu {recu}) -- ni replay ni re-execution")
        self.run_id, self.step_key, self.attendu, self.recu = run_id, step_key, attendu, recu


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


class WorkflowStore:
    """Event log durable (sqlite). Une ligne par activity complétée = l'histoire rejouable."""

    def __init__(self, db_path: Path | None = None):
        if db_path is None:
            env_db = os.environ.get("FORGE_DURABLE_WORKFLOW_DB")
            resolved = Path(env_db) if env_db else _DEFAULT_WORKFLOW_DB
        else:
            resolved = Path(db_path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(resolved))
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS workflow_runs(
              run_id TEXT PRIMARY KEY, workflow TEXT, status TEXT,
              created_at TEXT, updated_at TEXT, result_json TEXT);
            CREATE TABLE IF NOT EXISTS workflow_steps(
              run_id TEXT, step_key TEXT, activity TEXT, input_hash TEXT,
              output_json TEXT, status TEXT, ts TEXT,
              PRIMARY KEY(run_id, step_key));
            """
        )
        self.conn.commit()

    def get_step(self, run_id: str, step_key: str):
        return self.conn.execute(
            "SELECT output_json, status, input_hash FROM workflow_steps WHERE run_id=? AND step_key=?",
            (run_id, step_key),
        ).fetchone()

    def put_step(self, run_id, step_key, activity, input_hash, output, status):
        self.conn.execute(
            "INSERT OR REPLACE INTO workflow_steps"
            "(run_id,step_key,activity,input_hash,output_json,status,ts) VALUES(?,?,?,?,?,?,?)",
            (run_id, step_key, activity, input_hash, json.dumps(output, default=str), status, _now()),
        )
        self.conn.commit()

    def upsert_run(self, run_id, workflow, status, result=None):
        rj = json.dumps(result, default=str) if result is not None else None
        if self.conn.execute("SELECT 1 FROM workflow_runs WHERE run_id=?", (run_id,)).fetchone():
            self.conn.execute(
                "UPDATE workflow_runs SET status=?, updated_at=?, result_json=? WHERE run_id=?",
                (status, _now(), rj, run_id))
        else:
            self.conn.execute(
                "INSERT INTO workflow_runs(run_id,workflow,status,created_at,updated_at,result_json)"
                " VALUES(?,?,?,?,?,?)", (run_id, workflow, status, _now(), _now(), rj))
        self.conn.commit()


class WorkflowContext:
    """Passé au workflow_fn. TOUT effet de bord doit passer par `.activity()` pour être
    rejouable. `.replayed` / `.executed` = compteurs (preuve du replay)."""

    def __init__(self, store: WorkflowStore, run_id: str, signals: dict | None = None):
        self.store, self.run_id, self.signals = store, run_id, signals or {}
        self.replayed = self.executed = 0
        self.replayed_sans_hash = 0   # lignes anterieures au controle : rejouees, entrees NON verifiees

    def activity(self, key: str, fn, *args, **kwargs):
        h = _hash([args, sorted(kwargs.items())])
        cached = self.store.get_step(self.run_id, key)
        if cached and cached[1] == "completed":
            enregistre = cached[2] if len(cached) > 2 else None
            if enregistre and enregistre != h:
                raise WorkflowDivergence(self.run_id, key, enregistre, h)
            if not enregistre:
                self.replayed_sans_hash += 1
            self.replayed += 1
            return json.loads(cached[0])          # REPLAY : effet de bord PAS ré-exécuté
        out = fn(*args, **kwargs)                  # 1re exécution réelle
        self.store.put_step(self.run_id, key, getattr(fn, "__name__", "fn"), h, out, "completed")
        self.executed += 1
        return out

    def wait_signal(self, key: str, reason: str = "approbation requise"):
        """Pause→signal : sert la règle 'confirmer l'irréversible'. Le workflow pause avant
        un effet destructif ; il reprend quand le signal est fourni au re-run."""
        if key in self.signals:
            return self.activity(f"signal:{key}", lambda: self.signals[key])
        raise WorkflowPaused(self.run_id, f"{reason} (signal '{key}')")


def durable_run(run_id: str, workflow_fn, *, store: WorkflowStore | None = None,
                db: Path | None = None, signals: dict | None = None) -> dict:
    """Exécute (ou REPREND) un workflow. Idempotent par run_id grâce à l'event log."""
    owned_store = store is None
    active_store = store or WorkflowStore(db)
    name = getattr(workflow_fn, "__name__", "wf")
    ctx = WorkflowContext(active_store, run_id, signals=signals)
    active_store.upsert_run(run_id, name, "running")
    try:
        try:
            result = workflow_fn(ctx)
        except WorkflowPaused:
            active_store.upsert_run(run_id, name, "paused")
            raise
        except Exception:
            active_store.upsert_run(run_id, name, "failed")
            raise
        active_store.upsert_run(run_id, name, "completed", result=result)
        return {"run_id": run_id, "result": result, "replayed": ctx.replayed, "executed": ctx.executed}
    finally:
        if owned_store:
            active_store.conn.close()


class DurableWorkflow:
    """A resumable workflow keyed by run_id. Re-instantiating with the same
    run_id replays completed steps from the store and resumes the rest."""

    def __init__(self, run_id, db_path=None, now=None):
        self.run_id = run_id
        self.db = str(db_path or DEFAULT_DB)
        self._now = now or time.time
        Path(self.db).parent.mkdir(parents=True, exist_ok=True)
        con = self._conn()
        try:
            con.executescript(_SCHEMA)
            cols = {r[1] for r in con.execute("PRAGMA table_info(durable_steps)")}
            if "input_hash" not in cols:
                con.execute("ALTER TABLE durable_steps ADD COLUMN input_hash TEXT")
            con.execute(
                "INSERT OR IGNORE INTO durable_runs (run_id,status,started,updated) VALUES (?,?,?,?)",
                (run_id, "running", self._now(), self._now()))
            con.commit()
        finally:
            con.close()

    def _conn(self):
        con = sqlite3.connect(self.db, timeout=30)
        con.row_factory = sqlite3.Row
        return con

    def _get(self, step):
        con = self._conn()
        try:
            return con.execute("SELECT status,result_json,input_hash,attempts FROM durable_steps "
                               "WHERE run_id=? AND step=?", (self.run_id, step)).fetchone()
        finally:
            con.close()

    def _put(self, step, status, result_json, attempts, input_hash=None):
        con = self._conn()
        try:
            con.execute(
                "INSERT INTO durable_steps (run_id,step,status,result_json,input_hash,attempts,updated) "
                "VALUES (?,?,?,?,?,?,?) ON CONFLICT(run_id,step) DO UPDATE SET "
                "status=excluded.status, result_json=excluded.result_json, "
                "input_hash=excluded.input_hash, attempts=excluded.attempts, updated=excluded.updated",
                (self.run_id, step, status, result_json, input_hash, attempts, self._now()))
            con.execute("UPDATE durable_runs SET updated=? WHERE run_id=?", (self._now(), self.run_id))
            con.commit()
        finally:
            con.close()

    def _input_hash(self, *args, **kwargs) -> str:
        """Compute a stable hash from the step's arguments (for divergence detection)."""
        return _hash([args, sorted(kwargs.items())])

    def step(self, name, fn, *args, retries=3, backoff=0.5, **kwargs):
        """Run (or REPLAY) one durable step. If already completed -> return the
        stored result without re-running UNLESS the input_hash differs (divergence).
        Else run fn(*args, **kwargs) with retries; persist the JSON-serialisable result on success."""
        current_hash = self._input_hash(*args, **kwargs)
        row = self._get(name)
        if row and row["status"] == "completed":
            stored_hash = row["input_hash"]
            if stored_hash and stored_hash != current_hash:
                raise WorkflowDivergence(self.run_id, name, stored_hash, current_hash)
            return json.loads(row["result_json"]) if row["result_json"] else None
        attempts = row["attempts"] if row else 0
        last = None
        for i in range(retries):
            try:
                res = fn(*args, **kwargs)
                self._put(name, "completed", json.dumps(res), attempts + i + 1, input_hash=current_hash)
                return res
            except WorkflowPaused:
                raise
            except Exception as e:  # noqa: BLE001
                last = e
                self._put(name, "failed", None, attempts + i + 1, input_hash=current_hash)
                if i < retries - 1:
                    time.sleep(backoff * (2 ** i))
        raise DurableError(f"step '{name}' failed after {retries} attempts: {last}")

    def wait_signal(self, key: str, signals: dict | None = None, reason: str = "approbation requise"):
        """Pause le workflow tant que le signal `key` n'est pas fourni."""
        if signals and key in signals:
            return self.step(f"signal:{key}", lambda v: v, signals[key])
        raise WorkflowPaused(self.run_id, f"{reason} (signal '{key}')")

    def complete(self):
        con = self._conn()
        try:
            con.execute("UPDATE durable_runs SET status='completed', updated=? WHERE run_id=?",
                        (self._now(), self.run_id))
            con.commit()
        finally:
            con.close()

    def history(self):
        con = self._conn()
        try:
            rows = con.execute("SELECT step,status,attempts FROM durable_steps "
                               "WHERE run_id=? ORDER BY updated", (self.run_id,)).fetchall()
            return [dict(r) for r in rows]
        finally:
            con.close()

    def reset(self):
        con = self._conn()
        try:
            con.execute("DELETE FROM durable_steps WHERE run_id=?", (self.run_id,))
            con.execute("DELETE FROM durable_runs WHERE run_id=?", (self.run_id,))
            con.commit()
        finally:
            con.close()


# Garde anti-boucle PROPRE aux reprises apres crash, distincte de `max_retries`
# (qui borne les echecs applicatifs). Au-dela, le noeud est reellement suspect :
# c'est peut-etre LUI qui fait tomber le processus a chaque fois.
_MAX_REPRISES_CRASH = 5


def identite_processus(pid=None):
    """(pid, heure de creation) : l'identite d'un processus qui survit a la reutilisation de son pid. Heure illisible
    -> None, jamais une date inventee."""
    import os
    pid = pid or os.getpid()
    try:
        import psutil
        return pid, psutil.Process(pid).create_time()
    except Exception:  # noqa: BLE001  # muet-ok : identite incomplete = INCERTAIN en aval, dit par runner_vivant
        return pid, None


def runner_vivant(pid, cree, process_fn=None):
    """True : le processus qui a pris le noeud vit encore (meme pid ET meme heure de creation). False : PROUVE mort
    (pid absent, zombie, ou pid reutilise par un autre). None : illisible (acces refuse, identite incomplete) --
    INCERTAIN, qui ne vaut jamais « mort » (constitution : UNKNOWN != NO)."""
    if not pid or cree is None:
        return None
    try:
        if process_fn is None:
            import psutil
            process_fn = psutil.Process
        return abs(process_fn(int(pid)).create_time() - float(cree)) < 1.0
    except Exception as e:  # noqa: BLE001
        return False if type(e).__name__ in ("NoSuchProcess", "ZombieProcess") else None


def recover_chain_nodes(conn_factory, threshold_s=600, process_fn=None):
    """Crash-resume for forge_chain_executor (durable pattern): a node left
    'running' after a crash is never re-picked by execute_pending (which only
    takes pending/retry_pending) -> the chain wedges. Re-queue stale 'running'
    nodes to 'retry_pending' (resume), respecting max_retries. Returns count.
    Call it at the top of execute_pending; conn_factory = ChainExecutor._get_conn."""
    import re as _re
    from datetime import datetime, timezone, timedelta
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(seconds=threshold_s)).isoformat()
    conn = conn_factory()
    try:
        # STALE != DEAD (mesure 15/10, P2 roadmap_p2_noeud_running_orphelin_20261015). Le seul critere etait l'AGE :
        # tout noeud `running` depuis plus de `threshold_s` repartait en `retry_pending` -- or l'etape `ingest` de
        # `wj_fc7e31285b` a tourne 29 min VIVANTE (369 chunks) : un noeud lent etait relance EN DOUBLE pendant qu'il
        # travaillait. Desormais `run_node` ecrit l'identite du processus (pid + heure de creation) et seule une
        # mort PROUVEE relance ; vivant ou illisible (INCERTAIN) -> on ne touche pas. Une ligne SANS identite (ecrite
        # avant ce correctif) garde le seul critere disponible, l'age, comme avant.
        cols = {c[1] for c in conn.execute("PRAGMA table_info(agent_chain_nodes)").fetchall()}
        ident = {"runner_pid", "runner_cree"} <= cols
        rows = conn.execute(
            "SELECT id, retry_count, max_retries, error, started_at%s FROM agent_chain_nodes WHERE status='running'"
            % (", runner_pid, runner_cree" if ident else "")).fetchall()
        n = 0
        for r in rows:
            if ident and r["runner_pid"]:
                if runner_vivant(r["runner_pid"], r["runner_cree"], process_fn) is not False:
                    continue
            elif r["started_at"] and r["started_at"] >= cutoff:
                continue
            # UN CRASH DU HUB N'EST PAS UN ECHEC DU NOEUD (mesure 2026-08-20).
            # Avant : chaque reprise consommait un `retry_count`. Le hub est mort
            # 3 fois dans la journee ; une chaine de veille a donc epuise ses 3
            # essais SANS JAMAIS avoir echoue par sa faute, puis s'est figee en
            # `failed` avec toute sa suite bloquee derriere elle. Confondre « le
            # travail a plante » et « l'infrastructure est morte sous lui » punit
            # le noeud pour une panne qui n'est pas la sienne.
            # On ne touche donc plus a `retry_count` (reserve aux VRAIS echecs) et
            # on compte les reprises separement, encode dans le message (aucune
            # migration de schema necessaire), avec sa propre garde anti-boucle.
            _prev = 0
            _m = _re.search(r"crash-resume #(\d+)", r["error"] or "")
            if _m:
                try:
                    _prev = int(_m.group(1))
                except ValueError:
                    _prev = 0
            _reprises = _prev + 1
            new = "retry_pending" if _reprises <= _MAX_REPRISES_CRASH else "failed"
            preuve = ("runner mort pid %s" % r["runner_pid"] if ident and r["runner_pid"]
                      else "stale running sans identite de processus")
            conn.execute("UPDATE agent_chain_nodes SET status=?, error=? WHERE id=?",
                         (new, "recovered: %s (crash-resume #%d)" % (preuve, _reprises),
                          r["id"]))
            n += 1
        conn.commit()
        return n
    finally:
        conn.close()


def run_steps(run_id, steps, db_path=None):
    """Run a list of steps as a durable resumable workflow (adoption API for
    orchestrate / ad-hoc deports). steps = [(name, fn), ...] with fn() -> JSON.
    Completed steps replay on restart; returns {name: result}."""
    wf = DurableWorkflow(run_id, db_path=db_path)
    out = {}
    for spec in steps:
        name, fn = spec[0], spec[1]
        out[name] = wf.step(name, fn)
    wf.complete()
    return out


def _selftest():
    db = ROOT / "sandbox" / "_durable_selftest.db"
    flag = ROOT / "sandbox" / "_durable_flag.tmp"
    for p in (db, flag):
        try:
            p.unlink()
        except Exception:  # noqa: BLE001
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_durable.py', 260, exc_info=True)
    side = {"a": 0, "b": 0}

    def a_step():
        side["a"] += 1
        return {"v": 10}

    def b_step(prev):
        side["b"] += 1
        if not flag.exists():        # simulate a crash on the first run
            flag.write_text("1", encoding="utf-8")
            raise RuntimeError("simulated crash")
        return {"sum": prev["v"] + 5}

    # Run 1: a completes, b crashes -> workflow raises.
    wf = DurableWorkflow("selftest", db_path=db)
    crashed = False
    try:
        ra = wf.step("a", a_step)
        wf.step("b", b_step, ra, retries=1)
    except DurableError:
        crashed = True

    # Run 2 (resume): a REPLAYS (not re-run), b succeeds.
    wf2 = DurableWorkflow("selftest", db_path=db)
    ra2 = wf2.step("a", a_step)
    rb2 = wf2.step("b", b_step, ra2, retries=2)
    wf2.complete()

    ok = (crashed and side["a"] == 1 and ra2 == {"v": 10} and rb2 == {"sum": 15})
    for p in (db, flag):
        try:
            p.unlink()
        except Exception:  # noqa: BLE001
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_durable.py', 294, exc_info=True)
    print(json.dumps({"crashed_first": crashed, "a_ran_once": side["a"] == 1,
                      "replayed": ra2 == {"v": 10}, "resumed_ok": rb2 == {"sum": 15},
                      "pass": ok}))
    return 0 if ok else 1


def main():
    import sys
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    print(json.dumps({"usage": "from forge_durable import DurableWorkflow"}))


if __name__ == "__main__":
    main()

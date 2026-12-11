# -*- coding: utf-8 -*-
"""NR F1/F2 — Chaine de bout en bout de la colonie (sans LLM, sans reseau, tmp_path seul).

Prouve la chaine complete :
  mission Cowork
  -> 2 taches d'execution en PARALLELE (A, B) ; 3e tache C (depend_de=[A, B]) NON soumise
  -> A terminee avec pointeur Context Ledger + B refusee par le juge (cause_echec='JUGE_REFUS')
  -> C toujours NON soumise (aucun faux progres)
  -> reprise ciblee `forge_cowork.retry(pid, 'B', ring=...)` de la SEULE tache refusee
     (A jamais redeleguee)
  -> B terminee avec pointeur Context Ledger
  -> C soumise avec depend_de=[exec_A, exec_B_retried] et nourrie par les pointeurs Context Ledger de A et B
  -> C terminee avec pointeur Context Ledger
  -> mission terminee (`completed`), digest `review.jsonl` contenant les 3 pointeurs (uri + sha256).
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools", ROOT / "tests" / "nr"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

try:
    from nokido_agent.app import forge_context_ledger as CL
    from nokido_agent.app import forge_cowork as CW
    from nokido_agent.tools import forge_task_executor as TE
except ImportError:  # repli checkout sans paquet installe
    import forge_context_ledger as CL  # type: ignore[no-redef]
    import forge_cowork as CW  # type: ignore[no-redef]
    import forge_task_executor as TE  # type: ignore[no-redef]

from test_autorite_unique_terminee_nr import _init_tasks_db


def _setup_colonie_env(tmp_path: Path, monkeypatch) -> dict:
    """Isole entierement tasks.db, context_ledger.db, cowork.db, review.jsonl et mailbox sous tmp_path."""
    tasks_db = _init_tasks_db(tmp_path, monkeypatch)
    # Colonnes canoniques d'execution utilisees par _read_execution_state et _dependances_pretes
    conn = sqlite3.connect(str(tasks_db))
    existing = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
    for col_def in (
        ("cause_echec", "TEXT"),
        ("executant_observe", "TEXT"),
        ("depend_de", "TEXT"),
        ("relance_de", "TEXT"),
    ):
        if col_def[0] not in existing:
            conn.execute(f"ALTER TABLE tasks ADD COLUMN {col_def[0]} {col_def[1]}")
    conn.commit()
    conn.close()

    monkeypatch.setenv("LAFORGE_COWORK_MEMORY", "0")
    monkeypatch.setattr(CW, "DB", str(tmp_path / "cowork.db"))
    monkeypatch.setattr(CW, "ART_DIR", tmp_path / "cowork_art")
    monkeypatch.setattr(CW, "TASKS_DB", tasks_db)
    monkeypatch.setattr(CW, "_cowork_memory", lambda _pid: None)

    mailbox_events: list[dict] = []

    def _fake_mbpush(**kwargs):
        mailbox_events.append(dict(kwargs))

    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_mailbox", SimpleNamespace(push=_fake_mbpush))

    ledger = CL.ContextLedger(
        db_path=tmp_path / "sandbox" / "context_ledger.db",
        racine=tmp_path,
        racines_autorisees=[tmp_path],
    )
    liv_dir = tmp_path / "sandbox" / "livrables"
    liv_dir.mkdir(parents=True, exist_ok=True)

    submitted: list[dict] = []
    seq = {"n": 0}

    def _fake_hub_task(args: dict) -> str:
        seq["n"] += 1
        call = dict(args)
        tid = f"exec_{seq['n']}"
        fid = f"frm_{seq['n']}"
        call["_returned_task_id"] = tid
        call["_returned_frame_id"] = fid
        submitted.append(call)

        c = sqlite3.connect(str(tasks_db))
        c.execute(
            "INSERT INTO tasks (id, description, agent, status, job_id, depend_de) VALUES (?,?,?,?,?,?)",
            (
                tid,
                str(args.get("task") or ""),
                str(args.get("agent") or "AUTO"),
                "pending",
                tid,
                json.dumps(args.get("depend_de") or []),
            ),
        )
        c.commit()
        c.close()
        return json.dumps({"ok": True, "task_id": tid, "job_id": tid, "frame_id": fid})

    monkeypatch.setattr(CW, "_call_hub_task", _fake_hub_task)

    def _finish_task(
        exec_id: str,
        *,
        status: str,
        cause_echec: str = "",
        surface: str = "CODEX",
        artifact_name: str | None = None,
        artifact_body: str | None = None,
    ) -> dict | None:
        c = sqlite3.connect(str(tasks_db))
        c.execute(
            "UPDATE tasks SET status=?, cause_echec=?, executant_observe=? WHERE id=?",
            (status, cause_echec, json.dumps({"surface": surface}), exec_id),
        )
        c.commit()
        c.close()
        if artifact_name and artifact_body is not None:
            fp = liv_dir / artifact_name
            fp.write_text(artifact_body, encoding="utf-8")
            return ledger.indexer(
                uri=str(fp),
                essence=f"livrable {artifact_name} ({surface})",
                meta={"task_id": exec_id, "agent": surface, "role": "livrable"},
            )
        return None

    return {
        "tasks_db": tasks_db,
        "ledger": ledger,
        "submitted": submitted,
        "mailbox": mailbox_events,
        "finish_task": _finish_task,
    }


def _item(pid: str, item_id: str) -> dict:
    proj = CW.get_project(pid)
    assert proj is not None
    return next(t for t in proj["backlog"] if t["id"] == item_id)


def _cowork_item_of_call(call: dict) -> str:
    txt = str(call.get("task") or "")
    marker = "[COWORK_ITEM: "
    i = txt.find(marker)
    assert i >= 0, f"marqueur COWORK_ITEM absent dans {txt!r}"
    j = txt.find("]", i + len(marker))
    return txt[i + len(marker):j].strip()


def test_colonie_f1f2_e2e_parallele_refus_reprise_ciblee_depend_de_digest(tmp_path, monkeypatch):
    """E2E complet F1/F2 : 2 taches paralleles -> refus juge -> reprise ciblee -> depend_de + pointeurs -> digest."""
    env = _setup_colonie_env(tmp_path, monkeypatch)
    submitted = env["submitted"]
    finish_task = env["finish_task"]

    pid = CW.create_project(
        goal="Mission F1/F2 E2E colonie parallele + refus juge + reprise ciblee",
        backlog=[
            {"id": "A", "description": "produire module A", "type": "code", "reversible": True, "agent": "CODEX"},
            {"id": "B", "description": "produire module B", "type": "code", "reversible": True, "agent": "AGY"},
            {
                "id": "C",
                "description": "assembler les livrables de A et B",
                "type": "code",
                "reversible": True,
                "agent": "CLAUDE",
                "depend_de": ["A", "B"],
            },
        ],
    )

    # ── 1. run_once n°1 : exactement 2 delegations (A, B) en parallele, C NON soumise ──
    r1 = CW.run_once(pid)
    assert r1["status"] == "running"
    assert len(submitted) == 2, f"run_once n°1 doit soumettre exactement A et B, obtenu {len(submitted)}: {submitted}"
    assert [_cowork_item_of_call(c) for c in submitted] == ["A", "B"]
    assert [d["task_id"] for d in r1["delegated"]] == ["A", "B"]

    a1, b1, c1 = _item(pid, "A"), _item(pid, "B"), _item(pid, "C")
    exec_a1 = a1["execution_task_id"]
    exec_b1 = b1["execution_task_id"]
    assert exec_a1 and exec_b1 and exec_a1 != exec_b1
    assert not c1.get("execution_task_id"), "C ne doit pas etre soumise avant la fin de A et B"

    # ── 2. A terminee (livrable Ledger) + B refusee par le juge (cause_echec='JUGE_REFUS') ──
    secret_body_a = "VALEUR_INTERNE_A_NE_PAS_COPIER = 111\n"
    ptr_a = finish_task(
        exec_a1,
        status="completed",
        surface="CODEX",
        artifact_name="livrable_a.py",
        artifact_body=secret_body_a,
    )
    assert ptr_a and ptr_a["uri"] and ptr_a["sha256"]

    finish_task(exec_b1, status="failed", cause_echec="JUGE_REFUS", surface="ANTIGRAVITY")

    r2 = CW.run_once(pid)
    a2, b2, c2 = _item(pid, "A"), _item(pid, "B"), _item(pid, "C")
    assert a2.get("done") is True
    assert a2.get("executant_reel") == "CODEX"
    assert [(x["uri"], x["sha256"]) for x in a2.get("livrables") or []] == [(ptr_a["uri"], ptr_a["sha256"])]
    assert b2.get("failed") is True
    assert not b2.get("done")
    assert b2.get("cause_echec") == "JUGE_REFUS"
    assert not c2.get("execution_task_id"), "C doit rester NON soumise tant que B est en echec"
    assert len(submitted) == 2, "aucune nouvelle delegation ne doit partir pendant l'echec de B"
    assert r2["status"] == "failed"
    assert CW.get_project(pid)["status"] == "failed"

    # Un tick supplementaire sans reprise ne produit aucun faux progres
    r2_bis = CW.run_once(pid)
    assert r2_bis["status"] == "failed"
    assert len(submitted) == 2
    assert not _item(pid, "C").get("execution_task_id")

    # ── 3. Reprise ciblee de B seul : B redeleguee SEULE, A jamais redeleguee, C toujours en attente ──
    assert hasattr(CW, "retry"), "forge_cowork.retry(pid, task_id, ring) doit exister"
    res_retry = CW.retry(pid, "B", CW.TRUSTED_RING)
    assert "error" not in res_retry, res_retry
    assert res_retry["retried"] == "B"
    assert res_retry["previous_execution_task_id"] == exec_b1
    assert res_retry["retry_count"] == 1
    assert res_retry["status"] == "idle"
    assert CW.get_project(pid)["status"] == "idle"

    r3 = CW.run_once(pid)
    assert r3["status"] == "running"
    assert len(submitted) == 3, f"reprise ciblee doit redeleguer B SEULE, obtenu {len(submitted)}"
    assert _cowork_item_of_call(submitted[2]) == "B"
    assert [_cowork_item_of_call(c) for c in submitted].count("A") == 1, "A ne doit jamais etre redeleguee"
    assert "JUGE_REFUS" in submitted[2]["task"] and exec_b1 in submitted[2]["task"]

    a3, b3, c3 = _item(pid, "A"), _item(pid, "B"), _item(pid, "C")
    exec_b2 = b3["execution_task_id"]
    assert a3.get("done") is True and a3["execution_task_id"] == exec_a1
    assert exec_b2 and exec_b2 != exec_b1
    assert not b3.get("failed") and not b3.get("done")
    assert not c3.get("execution_task_id"), "C ne doit partir qu'une fois la reprise de B terminee"

    # ── 4. B (tentative 2) terminee -> C soumise avec depend_de=[exec_A, exec_B2] + pointeurs Ledger ──
    secret_body_b = "VALEUR_INTERNE_B_NE_PAS_COPIER = 222\n"
    ptr_b = finish_task(
        exec_b2,
        status="completed",
        surface="ANTIGRAVITY",
        artifact_name="livrable_b.py",
        artifact_body=secret_body_b,
    )
    assert ptr_b and ptr_b["uri"] and ptr_b["sha256"]

    r4 = CW.run_once(pid)
    assert r4["status"] == "running"
    assert len(submitted) == 4, f"C doit maintenant etre soumise (4e delegation), obtenu {len(submitted)}"
    call_c = submitted[3]
    assert _cowork_item_of_call(call_c) == "C"
    assert call_c.get("depend_de") == [exec_a1, exec_b2], (
        f"C doit dependre des execution_task_id valides de A et B ({[exec_a1, exec_b2]}), obtenu {call_c.get('depend_de')}"
    )
    assert exec_b1 not in (call_c.get("depend_de") or []), "l'ancien exec_id echoue de B ne doit jamais nourrir C"
    # C est nourrie par les POINTEURS Context Ledger (uri + sha256), sans copie du contenu des fichiers
    assert ptr_a["uri"] in call_c["task"] and ptr_a["sha256"] in call_c["task"]
    assert ptr_b["uri"] in call_c["task"] and ptr_b["sha256"] in call_c["task"]
    assert secret_body_a.strip() not in call_c["task"]
    assert secret_body_b.strip() not in call_c["task"]

    c4 = _item(pid, "C")
    exec_c1 = c4["execution_task_id"]
    assert exec_c1
    # Coherence canonique dans tasks.db : _dependances_pretes confirme que C est debloquee
    conn = sqlite3.connect(str(env["tasks_db"]))
    try:
        pret, motif = TE._dependances_pretes(conn, exec_c1)
    finally:
        conn.close()
    assert pret is True and motif == "", f"dependances de C doivent etre pretes dans tasks.db: {motif!r}"

    # ── 5. C terminee (livrable Ledger) -> mission completed + digest contenant les 3 pointeurs ──
    ptr_c = finish_task(
        exec_c1,
        status="completed",
        surface="CLAUDE",
        artifact_name="livrable_c.py",
        artifact_body="ASSEMBLAGE = True\n",
    )
    assert ptr_c and ptr_c["uri"] and ptr_c["sha256"]

    r5 = CW.run_once(pid)
    assert r5["status"] == "completed"
    proj_final = CW.get_project(pid)
    assert proj_final is not None and proj_final["status"] == "completed"
    assert all(t.get("done") is True for t in proj_final["backlog"])
    assert [_cowork_item_of_call(c) for c in submitted] == ["A", "B", "B", "C"]

    review_path = tmp_path / "cowork_art" / pid / "review.jsonl"
    assert review_path.is_file(), "le digest review.jsonl de la mission doit exister"
    entries = [json.loads(line) for line in review_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    # L'echec initial de B est bien journalise dans le digest
    assert any(
        e.get("task_id") == "B"
        and e.get("execution_task_id") == exec_b1
        and e.get("status") == "failed"
        and e.get("cause_echec") == "JUGE_REFUS"
        for e in entries
    ), f"digest d'echec JUGE_REFUS manquant dans {entries}"

    # Les 3 pointeurs finaux (A, B repris, C) sont presents dans le digest
    digest_pointers = {
        (e["task_id"], e["execution_task_id"], liv["uri"], liv["sha256"])
        for e in entries
        if e.get("status") in ("completed", "done")
        for liv in (e.get("livrables") or [])
    }
    expected_pointers = {
        ("A", exec_a1, ptr_a["uri"], ptr_a["sha256"]),
        ("B", exec_b2, ptr_b["uri"], ptr_b["sha256"]),
        ("C", exec_c1, ptr_c["uri"], ptr_c["sha256"]),
    }
    assert expected_pointers <= digest_pointers, (
        f"le digest final doit contenir les 3 pointeurs {expected_pointers}, obtenu {digest_pointers}"
    )


def test_retry_garde_ring_et_refus_cibles(tmp_path, monkeypatch):
    """retry(pid, task_id, ring) applique la meme garde de ring qu'approve/reject et refuse les taches non echouees."""
    env = _setup_colonie_env(tmp_path, monkeypatch)
    finish_task = env["finish_task"]

    pid = CW.create_project(
        goal="Garde ring et ciblage de retry",
        backlog=[
            {"id": "A", "description": "tache A", "type": "code", "reversible": True},
            {"id": "B", "description": "tache B", "type": "code", "reversible": True},
            {"id": "C", "description": "tache C", "type": "code", "reversible": True, "depend_de": ["A", "B"]},
        ],
    )
    CW.run_once(pid)
    exec_a1 = _item(pid, "A")["execution_task_id"]
    exec_b1 = _item(pid, "B")["execution_task_id"]
    finish_task(exec_a1, status="completed", artifact_name="a.py", artifact_body="A = 1\n")
    finish_task(exec_b1, status="failed", cause_echec="JUGE_REFUS")
    CW.run_once(pid)

    assert hasattr(CW, "retry"), "forge_cowork.retry doit exister"

    # Ring non-trusted (ACP/untrusted=4) refuse en positionnel et nomme, sans muter l'etat
    r_pos = CW.retry(pid, "B", 4)
    r_kw = CW.retry(pid, "B", ring=4)
    assert "ring insuffisant" in r_pos.get("error", "")
    assert "ring insuffisant" in r_kw.get("error", "")
    assert _item(pid, "B").get("failed") is True
    assert _item(pid, "B").get("execution_task_id") == exec_b1
    assert CW.get_project(pid)["status"] == "failed"

    # Projet ou tache inexistants : refuses proprement
    assert "error" in CW.retry("proj_inexistant", "B", CW.TRUSTED_RING)
    r_missing = CW.retry(pid, "INCONNUE", CW.TRUSTED_RING)
    assert "error" in r_missing and r_missing.get("found") is False
    assert CW.get_project(pid)["status"] == "failed"

    # Tache deja done (A) : reprise refusee, A intacte
    r_done = CW.retry(pid, "A", CW.TRUSTED_RING)
    assert "error" in r_done
    assert _item(pid, "A").get("done") is True
    assert _item(pid, "A").get("execution_task_id") == exec_a1

    # Tache non echouee (C en attente) : reprise refusee
    r_wait = CW.retry(pid, "C", CW.TRUSTED_RING)
    assert "error" in r_wait
    assert CW.get_project(pid)["status"] == "failed"

    # Tache rejetee : reprise refusee
    CW.reject(pid, "B", ring=CW.TRUSTED_RING)
    r_rej = CW.retry(pid, "B", CW.TRUSTED_RING)
    assert "error" in r_rej


def test_done_avec_cause_echec_juge_bloque_aval_et_autorise_reprise(tmp_path, monkeypatch):
    """Un statut `done` portant `cause_echec='JUGE_REFUS'` (anti-faux-vert) bloque C et autorise retry(B)."""
    env = _setup_colonie_env(tmp_path, monkeypatch)
    finish_task = env["finish_task"]
    submitted = env["submitted"]

    pid = CW.create_project(
        goal="Anti-faux-vert done+cause_echec",
        backlog=[
            {"id": "A", "description": "tache A", "type": "code", "reversible": True},
            {"id": "B", "description": "tache B", "type": "code", "reversible": True},
            {"id": "C", "description": "tache C", "type": "code", "reversible": True, "depend_de": ["A", "B"]},
        ],
    )
    CW.run_once(pid)
    exec_a1 = _item(pid, "A")["execution_task_id"]
    exec_b1 = _item(pid, "B")["execution_task_id"]

    finish_task(exec_a1, status="completed", artifact_name="a2.py", artifact_body="A = 2\n")
    # Cas critique : status='done' dans tasks.db MAIS cause_echec non vide ('JUGE_REFUS')
    finish_task(exec_b1, status="done", cause_echec="JUGE_REFUS")

    r2 = CW.run_once(pid)
    assert r2["status"] == "failed"
    assert _item(pid, "A").get("done") is True
    assert _item(pid, "B").get("failed") is True and not _item(pid, "B").get("done")
    assert _item(pid, "B").get("cause_echec") == "JUGE_REFUS"
    assert not _item(pid, "C").get("execution_task_id")
    assert len(submitted) == 2

    res_retry = CW.retry(pid, "B", ring=CW.TRUSTED_RING)
    assert "error" not in res_retry and res_retry["retried"] == "B"
    CW.run_once(pid)
    assert len(submitted) == 3 and _cowork_item_of_call(submitted[2]) == "B"

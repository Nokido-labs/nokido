# -*- coding: utf-8 -*-
"""NR gain 7 : compaction par sous-but GOAP clos (drapeau eteint par defaut, aucun LLM)."""
from __future__ import annotations

import asyncio
import copy
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_handoff as fh
from forge_handoff import _compacter_pour_transfert, compacter_par_sous_but, relire_trace_sous_but

# GOAP reel
from forge_goap import GoalPlanner, PlanTree, SubGoal, execute_plan, tasks_to_plan

FLAG = "LAFORGE_COMPACT_SUBGOAL_CLOSED"


def _msgs():
    return [
        {"role": "system", "content": "sys"},
        {"role": "assistant", "content": "A1 " + "x" * 500, "subgoal": "lire", "subgoal_closed": True},
        {"role": "tool", "content": "A2 " + "y" * 500, "subgoal": "lire", "subgoal_closed": True},
        {"role": "assistant", "content": "B1 " + "z" * 300, "subgoal": "ecrire", "subgoal_closed": True},
        {"role": "assistant", "content": "C1 en cours", "subgoal": "tester", "subgoal_closed": False},
        {"role": "tool", "content": "C2 en cours", "subgoal": "tester", "subgoal_closed": False},
    ]


def test_drapeau_eteint_sortie_inchangee(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    m = _msgs()
    ref = copy.deepcopy(m)
    assert compacter_par_sous_but(m) == ref


def test_sous_but_ouvert_jamais_resume(monkeypatch):
    monkeypatch.setenv(FLAG, "1")
    out = compacter_par_sous_but(_msgs())
    ouverts = [m for m in out if m.get("subgoal") == "tester"]
    assert [m["content"] for m in ouverts] == ["C1 en cours", "C2 en cours"]


def test_chaque_clos_resume_avec_id_et_trace_relue(monkeypatch):
    monkeypatch.setenv(FLAG, "1")
    src = _msgs()
    out = compacter_par_sous_but(src)
    resumes = [m for m in out if m.get("subgoal_id")]
    assert {m["subgoal"] for m in resumes} == {"lire", "ecrire"}
    assert len(out) == 1 + 2 + 2  # system + 2 resumes + 2 ouverts
    for r in resumes:
        brut = relire_trace_sous_but(r["subgoal_id"])
        orig = [m for m in src if m.get("subgoal") == r["subgoal"]]
        assert brut == orig
        assert r["subgoal_id"] in r["content"]
    again = compacter_par_sous_but(_msgs())
    assert [m for m in again if m.get("subgoal_id")] == resumes


def test_sous_but_mixte_reste_ouvert(monkeypatch):
    monkeypatch.setenv(FLAG, "1")
    m = _msgs() + [{"role": "tool", "content": "A3 tardif", "subgoal": "lire", "subgoal_closed": False}]
    out = compacter_par_sous_but(m)
    assert [x["content"] for x in out if x.get("subgoal") == "lire"] == [
        x["content"] for x in m if x.get("subgoal") == "lire"
    ]


def test_mesure_jetons_avant_apres(monkeypatch, capsys):
    monkeypatch.setenv(FLAG, "1")
    m = [{"role": "system", "content": "sys"}]
    for i in range(8):
        m += [{"role": "tool", "content": f"m{i}-{j} " + "x" * 800, "subgoal": f"sg{i}", "subgoal_closed": True}
              for j in range(6)]
    m += [{"role": "tool", "content": "en cours " + "y" * 800, "subgoal": "open", "subgoal_closed": False}]
    avant = sum(len(x["content"]) for x in m) // 4
    apres = sum(len(x["content"]) for x in compacter_par_sous_but(m)) // 4
    with capsys.disabled():
        print(f"JETONS avant={avant} apres={apres}")
    assert apres < avant


def test_id_inconnu(monkeypatch):
    assert relire_trace_sous_but("inconnu") is None


# ---- CHEMIN REEL : plan GOAP reel de 2 sous-buts ----

def _plan_goap_deux_sous_buts():
    tasks = [
        {"id": "t1", "title": "lire", "desc": "python: print('lire')", "priority": 1},
        {"id": "t2", "title": "ecrire", "desc": "python: print('ecrire')", "priority": 2},
    ]
    plan = tasks_to_plan(tasks, ring_max=3)
    assert len(plan.subgoals) == 2
    return plan


def _plan_multi_etapes(parallel: bool = False) -> PlanTree:
    return PlanTree(
        goal="Plan deux sous-buts multi-etapes",
        parallel=parallel,
        ring_max=2,
        subgoals=[
            SubGoal(
                name="lire",
                actions=[
                    {"jsonrpc": "2.0", "method": "run_python", "params": {"code": "print('L1')"}, "id": "l1"},
                    {"jsonrpc": "2.0", "method": "run_python", "params": {"code": "print('L2')"}, "id": "l2"},
                ],
            ),
            SubGoal(
                name="ecrire",
                actions=[
                    {"jsonrpc": "2.0", "method": "run_python", "params": {"code": "print('E1')"}, "id": "e1"},
                    {"jsonrpc": "2.0", "method": "run_python", "params": {"code": "print('E2')"}, "id": "e2"},
                ],
            ),
        ],
    )


def test_chemin_reel_goap_deux_sous_buts(monkeypatch):
    monkeypatch.setenv("LAFORGE_HANDOFF_COMPACT_CHARS", "100000")
    plan = _plan_goap_deux_sous_buts()

    async def _dispatch(intent):
        return {"ok": True, "result": "ok"}

    traj = asyncio.run(execute_plan(plan, dispatch_fn=_dispatch, rollback=False))

    # 1er sous-but clos, 2e encore ouvert (scenario partiel)
    msgs = fh.plan_to_messages(plan, closed_subgoals={"lire"})
    assert len(msgs) >= 2
    assert {m["subgoal"] for m in msgs} == {"lire", "ecrire"}

    monkeypatch.setenv(FLAG, "1")
    out_on = _compacter_pour_transfert(copy.deepcopy(msgs), fh.Agent(name="X", instructions=""))
    resumes = [m for m in out_on if m.get("subgoal_id")]
    assert len(resumes) >= 1
    assert any(m.get("subgoal") == "lire" for m in resumes)
    ouverts = [m for m in out_on if m.get("subgoal") == "ecrire"]
    assert len(ouverts) == sum(1 for m in msgs if m.get("subgoal") == "ecrire")

    monkeypatch.delenv(FLAG, raising=False)
    out_off = _compacter_pour_transfert(copy.deepcopy(msgs), fh.Agent(name="X", instructions=""))
    assert out_off == msgs


def test_execute_plan_reel_deux_sous_buts_sequentiels(monkeypatch, tmp_path):
    """execute_plan reel -> marquage sous-but dans _execute_subgoal + compaction si flag allume."""
    monkeypatch.setattr("nokido_agent.app.forge_goap.persist_trajectory", lambda traj, db_path=None: True)

    async def _dispatch(intent):
        return {"ok": True, "result": f"sortie_{intent['id']}_" + "x" * 300}

    # Drapeau eteint : strictement identique a aujourd'hui (4 etapes completes intactes)
    monkeypatch.delenv(FLAG, raising=False)
    traj_off = asyncio.run(execute_plan(_plan_multi_etapes(), dispatch_fn=_dispatch, rollback=False))
    assert traj_off.ok is True
    assert len(traj_off.steps) == 4
    assert [getattr(s, "subgoal", None) for s in traj_off.steps] == ["lire", "lire", "ecrire", "ecrire"]
    assert all(getattr(s, "subgoal_closed", None) is True for s in traj_off.steps)
    assert all(s.intent.get("method") == "run_python" for s in traj_off.steps)

    # Drapeau allume : chaque sous-but clos est compacte en resume figé + subgoal_id relisible
    monkeypatch.setenv(FLAG, "1")
    traj_on = asyncio.run(execute_plan(_plan_multi_etapes(), dispatch_fn=_dispatch, rollback=False))
    assert traj_on.ok is True
    assert len(traj_on.steps) == 2
    for s, nom, ids_attendus in zip(traj_on.steps, ("lire", "ecrire"), ({"l1", "l2"}, {"e1", "e2"})):
        assert s.status == "completed"
        assert s.intent.get("method") == "subgoal_summary"
        sid = s.result["subgoal_id"]
        assert sid in s.result["summary"]
        trace = relire_trace_sous_but(sid)
        assert trace is not None and len(trace) == 2
        assert {t["intent"]["id"] for t in trace} == ids_attendus
        assert all(t["subgoal"] == nom for t in trace)


def test_execute_plan_reel_echec_jamais_compacte(monkeypatch):
    """Un sous-but qui echoue n'est JAMAIS clos ni compacte ; le sous-but amont clos est compacte."""
    monkeypatch.setattr("nokido_agent.app.forge_goap.persist_trajectory", lambda traj, db_path=None: True)

    async def _dispatch(intent):
        if intent["id"] == "e2":
            return {"ok": False, "error": "echec e2"}
        return {"ok": True, "result": f"res_{intent['id']}_" + "y" * 300}

    # Flag ON : 1er sous-but ("lire") compacte, 2e sous-but ("ecrire", en echec) intact (2 etapes)
    monkeypatch.setenv(FLAG, "1")
    traj_on = asyncio.run(execute_plan(_plan_multi_etapes(), dispatch_fn=_dispatch, rollback=False))
    assert not traj_on.ok
    assert len(traj_on.steps) == 3  # 1 resume ('lire') + 2 etapes intactes ('ecrire')
    assert traj_on.steps[0].intent.get("method") == "subgoal_summary"
    sid = traj_on.steps[0].result["subgoal_id"]
    trace = relire_trace_sous_but(sid)
    assert trace is not None and [t["intent"]["id"] for t in trace] == ["l1", "l2"]
    assert traj_on.steps[1].intent["id"] == "e1"
    assert traj_on.steps[1].status == "completed"
    assert getattr(traj_on.steps[1], "subgoal_closed", None) is False
    assert traj_on.steps[2].intent["id"] == "e2"
    assert traj_on.steps[2].status == "failed"
    assert getattr(traj_on.steps[2], "subgoal_closed", None) is False

    # Flag OFF : les 4 etapes executes restent intactes sans compaction
    monkeypatch.delenv(FLAG, raising=False)
    traj_off = asyncio.run(execute_plan(_plan_multi_etapes(), dispatch_fn=_dispatch, rollback=False))
    assert len(traj_off.steps) == 4
    assert [s.intent["id"] for s in traj_off.steps] == ["l1", "l2", "e1", "e2"]


def test_execute_plan_parallele_sans_melange(monkeypatch):
    """En mode parallel=True, les etapes concurrentes ne sont jamais melangees entre sous-buts."""
    monkeypatch.setattr("nokido_agent.app.forge_goap.persist_trajectory", lambda traj, db_path=None: True)

    async def _dispatch(intent):
        if intent["id"] in ("l1", "e1"):
            await asyncio.sleep(0.01)
        if intent["id"] == "e2":
            return {"ok": False, "error": "boom_e2"}
        return {"ok": True, "result": f"par_{intent['id']}"}

    monkeypatch.setenv(FLAG, "1")
    traj = asyncio.run(execute_plan(_plan_multi_etapes(parallel=True), dispatch_fn=_dispatch, rollback=False))

    summaries = [s for s in traj.steps if s.intent.get("method") == "subgoal_summary"]
    assert len(summaries) == 1
    assert summaries[0].result["subgoal"] == "lire"
    trace = relire_trace_sous_but(summaries[0].result["subgoal_id"])
    assert trace is not None and {t["intent"]["id"] for t in trace} == {"l1", "l2"}

    ouverts = [s for s in traj.steps if s.intent.get("method") != "subgoal_summary"]
    assert [s.intent["id"] for s in ouverts] == ["e1", "e2"]
    assert all(getattr(s, "subgoal", None) == "ecrire" for s in ouverts)
    assert all(getattr(s, "subgoal_closed", None) is False for s in ouverts)


def test_consommateur_reel_handle_plan_execute_true(monkeypatch):
    """Chemin reel outil `plan` (execute=True) via ToolRegistry.handle_plan sans editer forge_mcp_registry."""
    from nokido_agent.app.forge_mcp_registry import ToolRegistry

    monkeypatch.setattr("nokido_agent.app.forge_goap.persist_trajectory", lambda traj, db_path=None: True)

    async def _fake_plan(goal, context=None, ring_max=2):
        return _plan_multi_etapes(parallel=False)

    monkeypatch.setattr(GoalPlanner, "plan", staticmethod(_fake_plan))
    # 10/12 : depuis le lot C (26/11) handle_plan passe par forge_goap.planifier, qui refuse un plan LLM dont toutes les
    # actions partagent UNE methode (MEME_METHODE) -- le plan factice (4 x run_python) l'est. Ce NR eprouve la
    # COMPACTION de la trajectoire, pas ce garde (couvert par ses propres NR) : on le neutralise ici seulement.
    monkeypatch.setattr("nokido_agent.app.forge_goap.detecter_plan_degenere", lambda plan: None)

    reg = ToolRegistry(root_dir=RACINE)

    async def _fake_dispatch(name, args, agent, ring):
        if args.get("code") == "print('E2')":
            return "ERR: echec simule E2"
        return json.dumps({"ok": True, "result": f"out_{args.get('code')}_" + "z" * 200})

    reg.dispatch = _fake_dispatch

    # Drapeau eteint : trajectoire brute intacte
    monkeypatch.delenv(FLAG, raising=False)
    out_off = json.loads(asyncio.run(reg.handle_plan({"goal": "nr", "execute": True}, agent="nr", ring=1)))
    steps_off = out_off["trajectory"]["steps"]
    assert len(steps_off) == 4
    assert all(s["intent"]["method"] == "run_python" for s in steps_off)

    # Drapeau allume : 1er sous-but clos compacte en resume + id, 2e (en echec) intact
    monkeypatch.setenv(FLAG, "1")
    out_on = json.loads(asyncio.run(reg.handle_plan({"goal": "nr", "execute": True}, agent="nr", ring=1)))
    steps_on = out_on["trajectory"]["steps"]
    assert len(steps_on) == 3
    assert steps_on[0]["intent"]["method"] == "subgoal_summary"
    sid = steps_on[0]["result"]["subgoal_id"]
    assert relire_trace_sous_but(sid) is not None
    assert steps_on[1]["status"] == "completed" and steps_on[1]["intent"]["id"] == "e1"
    assert steps_on[2]["status"] == "failed" and steps_on[2]["intent"]["id"] == "e2"

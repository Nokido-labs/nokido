# -*- coding: utf-8 -*-
"""NR — Test du moteur durable unique (Lot T1a).

Vérifie :
  1. Le module `app/forge_durable` se charge et exporte `WorkflowDivergence`,
     `WorkflowPaused`, `DurableWorkflow` (et identité partagée avec la façade).
  2. `WorkflowPaused` est levée quand un signal d'attente n'est pas fourni.
  3. `WorkflowDivergence` est levée au replay quand les entrées d'une step diffèrent
     (sans ré-exécution), et le replay avec mêmes entrées retourne le résultat sans ré-exécuter.
  4. La façade `tools/forge_durable_workflow` produit les mêmes résultats que avant
     (replay, exactly-once) sur une base SQLite isolée sous `tmp_path`.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def test_module_se_charge():
    """Le module app/forge_durable se charge et exporte les noms publics attendus."""
    mod = importlib.import_module("forge_durable")
    assert mod is not None
    assert hasattr(mod, "DurableWorkflow"), "DurableWorkflow manquant"
    assert hasattr(mod, "WorkflowDivergence"), "WorkflowDivergence manquant"
    assert hasattr(mod, "WorkflowPaused"), "WorkflowPaused manquant"

    facade = importlib.import_module("tools.forge_durable_workflow")
    assert mod.WorkflowDivergence is facade.WorkflowDivergence
    assert mod.WorkflowPaused is facade.WorkflowPaused
    assert mod.WorkflowStore is facade.WorkflowStore
    assert mod.WorkflowContext is facade.WorkflowContext
    assert mod.durable_run is facade.durable_run


def test_workflow_paused_levee(tmp_path):
    """WorkflowPaused est levée quand un workflow attend un signal non fourni."""
    from forge_durable import DurableWorkflow, WorkflowPaused

    wf = DurableWorkflow("test-pause", db_path=tmp_path / "pause_test.db")
    with pytest.raises(WorkflowPaused) as exc_info:
        wf.wait_signal("approbation", reason="approbation requise")

    assert "paused" in str(exc_info.value).lower()
    assert exc_info.value.run_id == "test-pause"
    assert wf.wait_signal("approbation", signals={"approbation": "valide"}) == "valide"


def test_workflow_divergence_au_replay(tmp_path):
    """WorkflowDivergence est levée au replay quand les entrées d'une step diffèrent."""
    from forge_durable import DurableWorkflow, WorkflowDivergence

    db_path = tmp_path / "diverge_test.db"
    calls: list = []

    def step_a(prev):
        calls.append(prev)
        return {"sum": prev["v"] + 1} if prev else {"v": 1}

    # Run 1 : exécute step "a" avec prev={"v": 1}
    wf = DurableWorkflow("test-diverge", db_path=db_path)
    result1 = wf.step("a", step_a, prev={"v": 1})
    assert result1 == {"sum": 2}, f"Expected {{sum: 2}}, got {result1}"
    assert calls == [{"v": 1}]

    # Run 2 (réinstanciation) : mêmes entrées -> replay sans divergence ni ré-exécution
    wf2 = DurableWorkflow("test-diverge", db_path=db_path)
    result2 = wf2.step("a", step_a, prev={"v": 1})
    assert result2 == {"sum": 2}, f"Expected {{sum: 2}}, got {result2}"
    assert calls == [{"v": 1}]

    # Run 3 : entrées différentes -> WorkflowDivergence levée, sans ré-exécution
    wf3 = DurableWorkflow("test-diverge", db_path=db_path)
    with pytest.raises(WorkflowDivergence) as exc_info:
        wf3.step("a", step_a, prev={"v": 99})

    assert exc_info.value.run_id == "test-diverge"
    assert exc_info.value.step_key == "a"
    assert calls == [{"v": 1}]


def test_facade_same_results(tmp_path):
    """La façade tools/forge_durable_workflow produit les mêmes résultats que avant."""
    from tools.forge_durable_workflow import WorkflowStore, durable_run

    side_effects: list[str] = []

    def step(label):
        side_effects.append(label)
        return f"out:{label}"

    crash = {"on": True}

    def wf(ctx):
        ctx.activity("s1", step, "one")
        ctx.activity("s2", step, "two")
        if crash["on"]:
            raise RuntimeError("crash simulé avant s3")
        ctx.activity("s3", step, "three")
        return "done"

    store = WorkflowStore(tmp_path / "traces.db")
    run_id = "facade-test-1"
    try:
        with pytest.raises(RuntimeError, match="crash simulé avant s3"):
            durable_run(run_id, wf, store=store)

        crash["on"] = False
        res = durable_run(run_id, wf, store=store)
    finally:
        store.conn.close()

    assert res["result"] == "done"
    assert res["replayed"] == 2, f"Expected 2 replayed steps, got {res['replayed']}"
    assert res["executed"] == 1, f"Expected 1 executed step, got {res['executed']}"
    assert side_effects == ["one", "two", "three"], (
        f"Expected side_effects ['one','two','three'], got {side_effects}"
    )

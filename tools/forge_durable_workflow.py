"""forge_durable_workflow.py — Façade de compatibilité sur le moteur durable unique (`app/forge_durable.py`).

Conserve intacte l'API historique (`WorkflowPaused`, `WorkflowDivergence`, `WorkflowStore`,
`WorkflowContext`, `durable_run`, `_hash`, `_DEFAULT_DB`, `_demo`, `main`) tout en déléguant
l'implémentation unique à `app/forge_durable.py` (Lot T1a).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_DB = ROOT / "RAG" / "execution_traces.db"

if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))

from forge_durable import (  # noqa: E402
    WorkflowContext,
    WorkflowDivergence,
    WorkflowPaused,
    WorkflowStore,
    _hash,
    _now,
    durable_run,
)

__all__ = [
    "ROOT",
    "_DEFAULT_DB",
    "WorkflowPaused",
    "WorkflowDivergence",
    "WorkflowStore",
    "WorkflowContext",
    "durable_run",
    "_hash",
    "_now",
    "_demo",
    "main",
]


def _demo(db: str = "forge_durable_demo.db") -> int:
    """PROUVE le replay : crash après s1,s2 → re-run → s1,s2 rejoués (0 double effet), s3 exécuté."""
    side_effects: list[str] = []

    def step(label):              # une activity à effet de bord observable
        side_effects.append(label)
        return f"out:{label}"

    crash = {"on": True}

    def wf(ctx: WorkflowContext):
        ctx.activity("s1", step, "one")
        ctx.activity("s2", step, "two")
        if crash["on"]:
            raise RuntimeError("crash simulé avant s3")
        ctx.activity("s3", step, "three")
        return "done"

    store = WorkflowStore(Path(db))
    run_id = "demo-run-1"
    try:
        durable_run(run_id, wf, store=store)
    except RuntimeError as e:
        print(f"[run1] {e}  | side_effects={side_effects}")
    crash["on"] = False                                   # 'restart'
    res = durable_run(run_id, wf, store=store)
    print(f"[run2] {res}  | side_effects={side_effects}")
    ok = (side_effects == ["one", "two", "three"]         # chaque effet 1x SEULEMENT
          and res["replayed"] == 2 and res["executed"] == 1)
    print(f"[PREUVE] effets-uniques={side_effects == ['one', 'two', 'three']} "
          f"replayed={res['replayed']} executed={res['executed']} -> {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--db", default="forge_durable_demo.db")
    args = ap.parse_args()
    if args.demo:
        return _demo(args.db)
    print("usage: --demo  (PoC replay) ; sinon importer durable_run/WorkflowContext")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""NR 16/12 : les ancres des invariants de plancher critique suivent le code deplace (B90-1).

L'etape 1 (197701726) a deplace select_provider dans forge_llm_router ; forge_task_router ne fait plus que
re-exporter. La sonde statique (`def`/`=`) de verify_enforcement ne voyait plus l'ancre : critical_capability_floor
et no_silent_downgrade passaient DEGRADED (gate « DRIFT 2 invariants non-enforced, 6/8 »).
"""
from __future__ import annotations

import pytest

from nokido_agent.tools import forge_alignment_invariants as fai


@pytest.mark.parametrize("inv", ["critical_capability_floor", "no_silent_downgrade"])
def test_invariant_plancher_critique_verifie(inv):
    v = fai.verify_enforcement()[inv]
    assert v["verified"] == "OK", v["missing"]


def test_ancres_ne_visent_plus_le_module_deprecie():
    for inv in ("critical_capability_floor", "no_silent_downgrade"):
        assert all(mod != "forge_task_router" for mod, _ in fai._ANCHORS[inv])

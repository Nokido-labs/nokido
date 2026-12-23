"""NR IDN-RBAC-004 (16/12) : forge_deep_explore absent de forge_mcp_rbac._TOOL_REQUIRED_RING.

Mesure job_e33b315a05be : plafond ancien (registre._get_ring_needed) = 4, mais check_tool_capability rendait
« tool 'forge_deep_explore' not in RBAC mapping » a TOUS les rings -- 53 observations « aurait refuse » au hub
depuis le 15/12. Armer IDN-RBAC-004 aurait coupe la recon locale (lecture seule) de toutes les surfaces.
Derogation owner 16/12 : declare au plafond effectif (4, comme read), ce qui ne change aucun acces.
"""
from __future__ import annotations

import pytest

from nokido_agent.app.forge_mcp_rbac import _TOOL_REQUIRED_RING, check_tool_capability


def test_forge_deep_explore_declare_au_plafond_effectif():
    assert _TOOL_REQUIRED_RING.get("forge_deep_explore") == 4


@pytest.mark.parametrize("ring", [0, 1, 2, 3, 4])
def test_forge_deep_explore_admis_jusqu_au_ring_4(ring):
    ok, motif = check_tool_capability("forge_deep_explore", "agt_claude", ring)
    assert ok, motif


def test_ring_5_reste_refuse():
    ok, _ = check_tool_capability("forge_deep_explore", "agt_claude", 5)
    assert not ok

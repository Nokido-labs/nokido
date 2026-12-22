"""NR -- migration lot 2 vers le point d'ecriture unique de agent_messages (IDN-M2M-009, P0 owner 16/12).

Dix fichiers non CRITICAL restants (lot 1 : 1720373cb). Les fichiers CRITICAL (app/forge_mcp_registry.py,
tools/nokido_hub.py) sont migres a part, sur derogation owner.
"""
from __future__ import annotations

import pathlib
import re

import pytest

RACINE = pathlib.Path(__file__).resolve().parents[2]
LOT2 = ("app/forge_coagulation_cascade.py", "app/forge_network_dispatch.py", "app/forge_ordres_bureau.py",
        "tools/forge_gemini_autonomous_agent.py", "tools/forge_m2m_bridge.py", "tools/forge_pair_mcp.py",
        "tools/forge_pair_quarantaine.py", "tools/gemini_cli_daemon.py", "tools/gemini_poll_daemon.py",
        "tools/multi_llm_daemon.py")
_INSERT = re.compile(r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+agent_messages", re.I)


@pytest.mark.parametrize("rel", LOT2)
def test_plus_d_insert_direct(rel):
    src = (RACINE / rel).read_text(encoding="utf-8", errors="replace")
    assert not _INSERT.search(src), "%s ecrit encore agent_messages en direct" % rel


@pytest.mark.parametrize("rel", LOT2)
def test_passe_par_ecrire_message(rel):
    src = (RACINE / rel).read_text(encoding="utf-8", errors="replace")
    assert "ecrire_message(" in src, "%s ne passe pas par forge_m2m_protocol.ecrire_message" % rel

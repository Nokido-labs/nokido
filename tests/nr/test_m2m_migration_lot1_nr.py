"""NR -- migration lot 1 vers le point d'ecriture unique de agent_messages (IDN-M2M-009, P0 owner 16/12).

Sept scripts d'outils non critiques ne doivent plus faire d'INSERT direct dans agent_messages : ils passent par
`forge_m2m_protocol.ecrire_message` (mode observation par defaut : comportement inchange, verdict d'origine compte).
Les sites `INSERT OR IGNORE` passent `doublon="ignorer"` (semantique de deduplication conservee).
Les fichiers CRITICAL (forge_mcp_registry, nokido_hub) et les app/ sont hors de ce lot.
"""
from __future__ import annotations

import pathlib
import re

import pytest

RACINE = pathlib.Path(__file__).resolve().parents[2]
LOT1 = ("tools/agent_notify.py", "tools/gemini_notify.py", "tools/send_agent_task.py", "tools/forge_job_notify.py",
        "tools/cli_capture_lib.py", "tools/forge_bulk_import.py", "tools/dispatch_migration_tasks.py")
_INSERT = re.compile(r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+agent_messages", re.I)


@pytest.mark.parametrize("rel", LOT1)
def test_plus_d_insert_direct(rel):
    src = (RACINE / rel).read_text(encoding="utf-8", errors="replace")
    assert not _INSERT.search(src), "%s ecrit encore agent_messages en direct" % rel


@pytest.mark.parametrize("rel", LOT1)
def test_passe_par_ecrire_message(rel):
    src = (RACINE / rel).read_text(encoding="utf-8", errors="replace")
    assert "ecrire_message(" in src, "%s ne passe pas par forge_m2m_protocol.ecrire_message" % rel

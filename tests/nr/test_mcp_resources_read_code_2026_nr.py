"""NR MCP (analyse owner 16/12, P0) -- resources/read sur une ressource inconnue : MCP 2026-07-28 impose -32602
(Invalid Params) ; les clients d'avant 2026 gardent -32002. Le hub negocie la version (`_est26`) : il ne doit plus
emettre l'ancien code a un client moderne. Inconnue OU interdite restent indiscernables (pas de fuite d'existence).
"""
from __future__ import annotations

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _bloc_resources_read() -> str:
    src = (RACINE / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    i = src.index('elif method == "resources/read":')
    return src[i:i + 700]


def test_code_selon_version_negociee():
    bloc = _bloc_resources_read()
    assert re.search(r'"code":\s*\(?\s*-32602\s+if\s+_est26\s+else\s+-32002', bloc), bloc


def test_un_seul_message_pour_inconnue_et_interdite():
    bloc = _bloc_resources_read()
    assert bloc.count("Resource not found") == 1

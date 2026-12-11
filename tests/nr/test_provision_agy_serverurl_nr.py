"""NR 21/11 -- le bloc de config propose pour AGY (App/IDE/CLI) utilise `serverUrl`, la cle qu'Antigravity lit.

Mesure : tools/forge_provision_clients.py proposait `httpUrl` (cle de l'ancien Gemini CLI, qui n'existe plus : c'est AGY).
Antigravity lit `mcpServers.<nom>.serverUrl` (doc antigravity.google/docs/mcp, consigne D) ; le profil headless AGY du lot P
(`_config_profil_agy`) ecrit deja `serverUrl`. Un bloc a `httpUrl` colle par l'owner ne connecterait rien.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_provision_clients as P  # noqa: E402


def _bloc_agy() -> dict:
    sortie = P._cfg_blocks({})
    bloc = sortie.split("===== AGY", 1)[1].split("=====\n", 1)[1].split("\n\n=====", 1)[0]
    return json.loads(bloc[: bloc.rindex("}") + 1])


def test_bloc_agy_porte_serverurl_et_pas_httpurl():
    srv = _bloc_agy()["mcpServers"]["nokido-oauth"]
    assert srv.get("serverUrl") == P.URL, srv
    assert "httpUrl" not in srv, srv

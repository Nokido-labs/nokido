"""NR : forge_vscode_mcp_sync ne materialise plus le hub dans ~/.gemini/settings.json (Gemini CLI mort le 04/07).

Constat du 24/10 (constat_demon_gemini_client_mort_actif_20261024), choix owner du 14/11 : retirer les cibles
mortes des synchroniseurs. AGY lit ~/.gemini/antigravity-cli/settings.json et ~/.gemini/config/mcp_config.json,
jamais ~/.gemini/settings.json : un --apply y reecrivait un jeton pour un client qui n'existe plus.
"""
import importlib
import os
import sys
from pathlib import Path

_TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)


def test_aucune_cible_vers_settings_du_gemini_cli_mort():
    m = importlib.import_module("forge_vscode_mcp_sync")
    mortes = [nom for nom, cible in m.CLIENTS.items()
              if Path(cible["path"]).parts[-2:] == (".gemini", "settings.json")]
    assert not mortes, mortes

"""NR : la surface CLAUDE_HEADLESS_OAUTH se connecte au hub sous sa propre identite."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import forge_mcp_json_sync as sync
import forge_task_executor as fte


def test_config_mcp_claude_oauth_identite_propre(tmp_path):
    chemin = fte._config_mcp_claude(tmp_path, oauth=True)
    contenu = chemin.read_text(encoding="utf-8")
    cfg = json.loads(contenu)
    helper = cfg["mcpServers"]["nokido"]["headersHelper"]
    assert "CLAUDE_HEADLESS_OAUTH" in helper
    assert "Bearer " not in contenu
    assert "FORGE_TOKEN_" not in contenu


def test_config_mcp_claude_api_inchangee(tmp_path):
    chemin = fte._config_mcp_claude(tmp_path, oauth=False)
    contenu = chemin.read_text(encoding="utf-8")
    cfg = json.loads(contenu)
    helper = cfg["mcpServers"]["nokido"]["headersHelper"]
    assert "CLAUDE_HEADLESS" in helper
    assert "CLAUDE_HEADLESS_OAUTH" not in helper
    assert "Bearer " not in contenu
    assert "FORGE_TOKEN_" not in contenu


def test_emit_headers_claude_headless_oauth(monkeypatch):
    jeton_fictif = "tok_test_oauth_12345"
    monkeypatch.setattr(sync, "_jeton_propre", lambda agent: jeton_fictif if agent == "CLAUDE_HEADLESS_OAUTH" else None)
    entetes = sync.entetes_agent("CLAUDE_HEADLESS_OAUTH", provenance="TASK_EXECUTOR", tache="t1")
    assert entetes is not None
    assert entetes["Authorization"] == f"Bearer {jeton_fictif}"
    assert entetes["X-Agent-Name"] == "CLAUDE_HEADLESS_OAUTH"
    assert entetes["LaForge-Agent-Name"] == "CLAUDE_HEADLESS_OAUTH"
    assert entetes["LaForge-Provenance"] == "TASK_EXECUTOR"
    assert entetes["LaForge-Tache"] == "t1"

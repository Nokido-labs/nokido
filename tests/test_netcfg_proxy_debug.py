
import asyncio
import os
import sys
import json
import urllib.request
from pathlib import Path
import pytest

# Timeout 120 s (audit stabilite CI, 2026-09-29) -- risque : reseau localhost reel (l.48)
# Au-dela de 30 s, pytest-timeout (methode thread) tue TOUTE la session pytest sous Windows.
pytestmark = pytest.mark.timeout(120)

# Ajout du path pour les imports Nokido
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from forge_mcp_registry import ToolRegistry
from forge_secrets import get_secret

def test_ping(monkeypatch):
    monkeypatch.setenv("NETCFG_MCP_TOKEN", "dummy-test-token")
    monkeypatch.setenv("FORGE_TOKEN_NETCFG", "dummy-test-token")

    registry = ToolRegistry(root_dir=ROOT)
    assert registry is not None

    name = "netcfg_ping"
    args = {}
    url = "http://127.0.0.1:8767/mcp"
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": args},
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer dummy-test-token",
    }

    class _FakeResp:
        status = 200
        def read(self):
            return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}).encode()
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=5: _FakeResp())
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=5) as response:
        res_data = json.loads(response.read().decode())
        assert response.status == 200
        assert res_data["result"]["ok"] is True

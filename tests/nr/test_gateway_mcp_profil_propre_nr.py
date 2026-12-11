"""NR 16/11 (choix owner « profil propre partout ») : le Gateway MCP Docker lit le MEME profil que le broker.

Le broker (forge_docker_agent.run_docker, 27df4bed1) execute `docker mcp` avec HOME/USERPROFILE/DOCKER_CONFIG sous
sandbox/docker_mcp_profil ; le gardien du Gateway (tools/forge_docker_mcp_gateway.py, 28/10) reprenait l'environnement
du compte (session owner, base ~/.docker/mcp/mcp-toolkit.db). Deux magasins : le profil « laforge » cree par le hub
n'aurait jamais ete servi, et la base de l'owner restait lue/ecrite. Contrat : un seul magasin, celui du hub.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_docker_mcp_gateway as gw  # noqa: E402


def test_gateway_meme_profil_que_le_broker(monkeypatch):
    monkeypatch.setattr(gw, "jeton", lambda: "jeton-de-test")
    env = gw.env_gateway()
    attendu = str(ROOT / "sandbox" / "docker_mcp_profil")
    assert env.get("DOCKER_CONFIG") == attendu, env.get("DOCKER_CONFIG")
    assert env.get("HOME") == attendu
    assert env.get("USERPROFILE") == attendu


def test_gateway_garde_son_jeton(monkeypatch):
    monkeypatch.setattr(gw, "jeton", lambda: "jeton-de-test")
    env = gw.env_gateway()
    assert "jeton-de-test" in env.values()

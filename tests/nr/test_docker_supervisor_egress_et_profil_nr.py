"""NR 16/11 (choix owner « profil propre partout » + « semgrep distant : aucun code prive ») : le hub, client du
Gateway MCP Docker, filtre ce qui SORT vers les serveurs et lance le Gateway stdio sur le profil propre.

Constat : DockerSupervisor.call_tool envoyait `arguments` tels quels (15 serveurs dans le profil laforge, dont 6
distants : semgrep enverrait du code a mcp.semgrep.ai). spawn_gateway_stdio lancait `docker mcp gateway run` sans env
(magasin du compte, pas sandbox/docker_mcp_profil). Contrat : verrou sujets prives + pre_flight AVANT tout tools/call,
fail-closed ; stdio sur le meme profil que le broker.
"""
from __future__ import annotations

import asyncio
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_docker_supervisor as fds  # noqa: E402

pytestmark = pytest.mark.timeout(60)


def _patch_partout(monkeypatch, module_nom, attr, valeur):
    for nom in ("nokido_agent.app." + module_nom, module_nom):
        try:
            monkeypatch.setattr(importlib.import_module(nom), attr, valeur)
        except Exception:  # noqa: BLE001 - alias absent : l'autre suffit
            pass


class _PareFeuOk:
    def pre_flight(self, texte, provider=None):
        return SimpleNamespace(ok=True, safe_task=texte, reason="")


@pytest.fixture
def sup(monkeypatch):
    s = fds.DockerSupervisor()
    envoyes = []

    async def faux_jsonrpc(method, params, timeout=15.0):
        envoyes.append((method, params))
        return {"content": [{"type": "text", "text": "ok"}]}

    monkeypatch.setattr(s, "_jsonrpc", faux_jsonrpc)
    monkeypatch.setattr(s, "_armer_relache", lambda: None)
    monkeypatch.setattr(fds, "_demander_docker", lambda: None)
    _patch_partout(monkeypatch, "forge_git_egress", "sujets_exposition", lambda *a, **k: {"mots": ["projet-secret-x"]})
    _patch_partout(monkeypatch, "forge_semantic_firewall", "SemanticFirewall", _PareFeuOk)
    s._envoyes = envoyes
    return s


def test_initialize_coupe_nomme_la_dependance(monkeypatch):
    """16/11 : Gateway en boucle (profil laforge invalide), port 8811 ouvert un instant, initialize coupe par
    ConnectionResetError -> le hub rendait « docker proxy unexpected ». Contrat : DockerSupervisorError nommee."""
    s = fds.DockerSupervisor()

    async def daemon_ok():
        return True

    def reset(*a, **k):
        raise ConnectionResetError(10054, "connexion fermee par l'hote distant")

    monkeypatch.setattr(s, "ensure_daemon", daemon_ok)
    monkeypatch.setattr(fds, "_demarrer_service_gateway", lambda: None)
    monkeypatch.setattr(fds, "_port_ouvert", lambda port: True)
    monkeypatch.setattr(fds, "_jeton_gateway", lambda: "jeton-factice")
    monkeypatch.setattr(fds, "_post_http", reset)
    with pytest.raises(fds.DockerSupervisorError) as exc:
        asyncio.run(s._assurer_service_http())
    assert "BLOQUE_PAR_DEPENDANCE" in str(exc.value)
    assert "docker_mcp_gateway.log" in str(exc.value)


def test_sujet_prive_ne_sort_pas(sup):
    with pytest.raises(Exception):
        asyncio.run(sup.call_tool("semgrep_scan", {"code": "def f(): pass  # projet-secret-x"}))
    assert sup._envoyes == [], "un sujet prive est parti vers le Gateway"


def test_arguments_propres_partent(sup):
    assert asyncio.run(sup.call_tool("arxiv_search", {"query": "graph neural networks"})) == "ok"
    assert sup._envoyes and sup._envoyes[0][0] == "tools/call"


def test_gateway_stdio_sur_le_profil_propre(monkeypatch):
    s = fds.DockerSupervisor()
    capture = {}

    async def daemon_ok():
        return None

    def faux_popen(cmd, **kwargs):
        capture["env"] = kwargs.get("env")
        raise FileNotFoundError("arret du test apres capture")

    monkeypatch.setattr(s, "ensure_daemon", daemon_ok)
    monkeypatch.setattr(s, "_alive", lambda: False)
    monkeypatch.setattr(fds.subprocess, "Popen", faux_popen)
    with pytest.raises(Exception):
        asyncio.run(s.spawn_gateway_stdio())
    attendu = str(ROOT / "sandbox" / "docker_mcp_profil")
    assert (capture.get("env") or {}).get("DOCKER_CONFIG") == attendu, capture.get("env") and "env sans profil propre"

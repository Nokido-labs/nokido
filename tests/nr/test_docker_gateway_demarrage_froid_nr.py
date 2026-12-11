# -*- coding: utf-8 -*-
"""NR : le Gateway MCP Docker attend son demarrage a froid (sonde applicative >= 30 s)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import forge_docker_supervisor as sup_mod  # noqa: E402
from app.forge_docker_supervisor import DockerSupervisor, DockerSupervisorError  # noqa: E402


def _setup_faux_gateway(monkeypatch, pret_apres_s: float | None):
    """Configure une horloge simulee et un faux Gateway HTTP sans Docker reel."""
    fake_now = [0.0]

    monkeypatch.setattr(sup_mod.time, "monotonic", lambda: fake_now[0])

    async def fake_sleep(dt: float) -> None:
        fake_now[0] += dt

    monkeypatch.setattr(sup_mod.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(sup_mod, "_demarrer_service_gateway", lambda: None)
    monkeypatch.setattr(sup_mod, "_port_ouvert", lambda _port: True)
    monkeypatch.setattr(sup_mod, "_jeton_gateway", lambda: "tok-test")

    sup = DockerSupervisor()

    async def fake_ensure_daemon() -> None:
        return None

    monkeypatch.setattr(sup, "ensure_daemon", fake_ensure_daemon)

    def fake_post_http(_url, payload, _jeton, _sid=None, _timeout=15.0):
        method = payload.get("method")
        if method == "initialize":
            if pret_apres_s is None or fake_now[0] < pret_apres_s:
                raise ConnectionError("GATEWAY pas pret")
            return {"result": {"protocolVersion": "2025-03-26"}}, "sid-123"
        return {}, "sid-123"

    monkeypatch.setattr(sup_mod, "_post_http", fake_post_http)
    return sup, fake_now


def test_gateway_pret_avant_borne_reussit(monkeypatch):
    sup, fake_now = _setup_faux_gateway(monkeypatch, pret_apres_s=19.0)
    asyncio.run(sup._assurer_service_http())
    assert sup._session_http == "sid-123"
    assert 19.0 <= fake_now[0] < 30.0


def test_gateway_jamais_pret_refus_nomme_a_la_borne(monkeypatch):
    sup, fake_now = _setup_faux_gateway(monkeypatch, pret_apres_s=None)
    with pytest.raises(DockerSupervisorError) as exc_info:
        asyncio.run(sup._assurer_service_http())
    msg = str(exc_info.value)
    assert "TRANSPORT" in msg
    assert "APPLICATIF" in msg
    assert fake_now[0] >= 30.0


def test_delai_applicatif_gateway_min_30s(monkeypatch):
    monkeypatch.setenv("DOCKER_GATEWAY_TIMEOUT", "5")
    assert sup_mod._delai_applicatif_gateway_s() == 30.0
    monkeypatch.setenv("DOCKER_GATEWAY_TIMEOUT", "45")
    assert sup_mod._delai_applicatif_gateway_s() == 45.0

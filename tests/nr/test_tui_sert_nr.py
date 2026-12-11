# -*- coding: utf-8 -*-
"""NR — /tui/ et /service/tui servent ET RESTENT servis (consigne ui_lot_owner_20261123_soir, section D).

CAUSE MESUREE (23/11, ~21 h 55) :
  - `/supervisor/status` : NokidoTuiBridge `status: sleeping`, `restarts: 6`, port 7440 ferme (10061) ;
  - `logs/supervisor/NokidoTuiBridge.log` : le pont DEMARRE et repond 200 (21:52:31), sonde toutes les ~4 s
    (= HEARTBEAT_MS de `app/web_hub/static/service_demand.js:4`, page /service/tui), derniere sonde 21:52:55,
    puis endormi (heure superviseur 21:53:08), soit ~15 s = LEASE_TTL_S plus tard.
  - Chaine : /service/tui tient un bail de page (15 s) -> pret -> `window.location.replace('/tui/')`
    (`service_demand.js:252`, `markRedirecting` : pas de close, mais plus de heartbeat) -> la page textual-serve
    servie par le proxy /tui ne declare AUCUNE intention -> le balayeur (`app/web_hub/app.py:319-325`, 2 s)
    expire le bail -> `sleep_if_unused` -> `forge_supervisor_ctl sleep NokidoTuiBridge`. La TUI meurt sous l'oeil
    de l'owner ~15 s apres s'etre affichee : « /tui/ ne marche pas ».

REPARATION : le WebSocket proxifie (`app/web_hub/proxy.py`, `_handle_websocket`) EST le porteur tant qu'il est
ouvert : bail declare a l'ouverture, renouvele, laisse expirer (TTL) a la fermeture.

NR EXECUTE : vrai backend WebSocket sur port ephemere, vrai `ReverseProxy` monte dans Starlette, vrai
`ServiceIntentionManager` (seuls sonde et sommeil sont des enregistreurs : on ne touche pas au superviseur).
"""
from __future__ import annotations

import asyncio
import sys
import threading
import time
import tomllib
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

websockets = pytest.importorskip("websockets")
pytest.importorskip("starlette")


# ── backend WebSocket reel (echo) sur port ephemere ─────────────────────────────
class _EchoBackend:
    def __init__(self) -> None:
        self.port = 0
        self._ready = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Future | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        from websockets.asyncio.server import serve

        async def echo(ws):
            async for msg in ws:
                await ws.send(msg)

        async def main():
            self._loop = asyncio.get_running_loop()
            self._stop = self._loop.create_future()
            async with serve(echo, "127.0.0.1", 0) as server:
                self.port = list(server.sockets)[0].getsockname()[1]
                self._ready.set()
                await self._stop

        asyncio.run(main())

    def __enter__(self):
        self._thread.start()
        assert self._ready.wait(5), "backend WS non demarre"
        return self

    def __exit__(self, *exc):
        if self._loop and self._stop:
            self._loop.call_soon_threadsafe(self._stop.set_result, None)
        self._thread.join(5)


@pytest.fixture()
def manager(monkeypatch, tmp_path):
    from app.web_hub import proxy, service_intention as si

    sleeps: list[str] = []
    mgr = si.ServiceIntentionManager(
        sandbox_dir=tmp_path,
        probe_fn=lambda slug: True,
        wake_fn=lambda slug: {"ok": True},
        sleep_fn=lambda slug: (sleeps.append(slug), {"ok": True})[1],
        external_holders_fn=lambda slug: [],
        async_wake=False,
    )
    monkeypatch.setattr(si, "_MANAGER", mgr)
    # Bail WS court pour un NR rapide ; la logique est la meme qu'en production.
    monkeypatch.setattr(proxy, "_WS_BAIL_TTL_S", 1.0, raising=False)
    monkeypatch.setattr(proxy, "_WS_BAIL_RENOUVELLEMENT_S", 0.2, raising=False)
    mgr.sleeps = sleeps  # type: ignore[attr-defined]
    return mgr


def _client_pour(backend_port: int):
    from starlette.applications import Starlette
    from starlette.testclient import TestClient

    from app.web_hub.proxy import ReverseProxy

    app = Starlette()
    app.mount("/tui", ReverseProxy("http://127.0.0.1:%d" % backend_port, reveil="launcher:tui_bridge"))
    return TestClient(app)


class TestTuiResteServie:
    def test_websocket_tui_ouvert_tient_le_pont_eveille(self, manager):
        """Tant que la TUI est affichee (WS ouvert), le balayeur NE DOIT PAS endormir NokidoTuiBridge."""
        with _EchoBackend() as backend, _client_pour(backend.port) as client:
            with client.websocket_connect("/tui/ws") as ws:
                ws.send_text("ping")
                assert ws.receive_text() == "ping"
                assert any(h.startswith("ws:") for h in manager.active_holders_for("tui")), (
                    "le WebSocket /tui/ ne porte aucune intention : le pont sera endormi ~15 s apres l'affichage"
                )
                # Bien au-dela du TTL (1 s) : le balayage comme app.py:319-325.
                fin = time.monotonic() + 2.5
                while time.monotonic() < fin:
                    manager.expire_intentions()
                    time.sleep(0.1)
                assert manager.sleeps == [], f"pont endormi pendant l'usage : {manager.sleeps}"
                ws.send_text("toujours la")
                assert ws.receive_text() == "toujours la"

    def test_fermeture_du_websocket_relache_le_bail(self, manager):
        """Fermer la TUI cesse de renouveler le bail : il s'eteint apres le TTL (un rechargement de page
        se reconnecte avant) et le service retrouve le cycle « intention ou sommeil »."""
        with _EchoBackend() as backend, _client_pour(backend.port) as client:
            with client.websocket_connect("/tui/ws") as ws:
                ws.send_text("x")
                ws.receive_text()
            fin = time.monotonic() + 3.0
            while time.monotonic() < fin and manager.active_holders_for("tui"):
                time.sleep(0.05)
            assert manager.active_holders_for("tui") == []
            fin = time.monotonic() + 3.0
            while time.monotonic() < fin and "tui" not in manager.sleeps:
                manager.expire_intentions()
                time.sleep(0.05)
            assert "tui" in manager.sleeps

    def test_proxy_sans_service_a_la_demande_ne_declare_rien(self, manager):
        """Un proxy dont `reveil` ne designe aucun service a la demande ne fabrique pas de bail."""
        from app.web_hub.proxy import _slug_a_la_demande

        assert _slug_a_la_demande("launcher:tui_bridge") == "tui"
        assert _slug_a_la_demande("launcher:graph") == "graph"
        assert _slug_a_la_demande(None) is None
        assert _slug_a_la_demande("service:inexistant") is None


class TestCablageTui:
    def test_cible_tui_dans_on_demand_services(self):
        from app.web_hub.service_intention import ON_DEMAND_SERVICES

        spec = ON_DEMAND_SERVICES["tui"]
        assert spec["target"] == "/tui/" and spec["port"] == 7440 and spec["proxied"] is True
        assert spec["service_name"] == "NokidoTuiBridge"

    def test_service_declare_au_registre_sur_7440(self):
        data = tomllib.loads((_ROOT / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8"))
        svc = {s["name"]: s for s in data["service"]}
        assert svc["NokidoTuiBridge"]["port"] == 7440
        assert svc["NokidoTuiBridge"]["args"] == ["tools/nokido_tui_bridge.py"]

    def test_page_service_tui_mene_a_tui(self, manager):
        from app.web_hub.services_views import render_service_demand

        page = asyncio.run(render_service_demand("tui"))
        body = page.body.decode("utf-8")
        assert 'data-slug="tui"' in body and 'data-target="/tui/"' in body
        assert "/static/service_demand.js" in body

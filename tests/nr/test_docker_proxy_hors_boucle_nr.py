"""NR 21/11 (anti-embolie event_loop, 2e coupable) : un appel `docker_<outil>` ne doit pas bloquer la boucle du hub.

Mesure : pic de 3 089 ms a 10 h 59 (logs/loop_lag.log, pile LoopSentinel) =
nokido_hub.mcp_post -> _handle_docker_proxy -> DockerSupervisor.call_tool -> _jsonrpc_http -> _assurer_service_http ->
ensure_daemon -> _docker_info_ok -> subprocess.run(« docker info ») SYNCHRONE dans la boucle. Contrat : la sonde du
demon Docker tourne hors de la boucle ; un battement de 50 ms continue (pire ecart < 300 ms).
"""
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "app", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_docker_supervisor as fds  # noqa: E402

_APPELS = []


def _docker_info_lent():
    _APPELS.append(time.monotonic())
    time.sleep(0.5)  # « docker info » lent simule (hermetique : aucun Docker lance)
    return True


def test_sonde_du_demon_docker_ne_bloque_pas_la_boucle(monkeypatch):
    sup = fds.get_supervisor()
    monkeypatch.setattr(sup, "_docker_info_ok", _docker_info_lent)
    monkeypatch.setattr(sup, "_daemon_up", False, raising=False)

    async def scenario():
        battements = []

        async def battement():
            for _ in range(16):
                await asyncio.sleep(0.05)
                battements.append(time.monotonic())

        tache = asyncio.create_task(battement())
        await asyncio.sleep(0.15)
        await sup.ensure_daemon()
        await tache
        return max(b - a for a, b in zip(battements, battements[1:]))

    _APPELS.clear()
    pire = asyncio.run(scenario())
    assert _APPELS, "la sonde docker info n'a pas ete atteinte"
    assert pire < 0.3, "ensure_daemon a bloque la boucle %.2f s" % pire

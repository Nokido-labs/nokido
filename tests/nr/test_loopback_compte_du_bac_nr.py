"""NR EXG-C15 (12/12) -- les routes `run` du hub ne s'ouvrent plus au compte du bac par le loopback.

Mesure 12/12 (job_ede1e75ec4b4) : un code sous LaForgeSbxOffline joint 127.0.0.1:8766 (le loopback echappe au
pare-feu) ; /api/swarm/run, /api/recon/run et /api/ctf/run exemptaient tout appel local sans jeton -> fan-out LLM
distant (sortie de donnees malgre le blocage reseau) et exegol. L'exemption est desormais reservee aux processus d'un
compte de la LISTE BLANCHE (hub + session interactive), et tout ce qui n'est pas identifie est refuse."""
import asyncio
import importlib
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

ROUTES = ("/api/swarm/run", "/api/recon/run", "/api/ctf/run")


@pytest.fixture(scope="module")
def hub():
    import nokido_hub as _h  # noqa: PLC0415
    return _h


@pytest.fixture(scope="module")
def app(hub):
    return asyncio.run(hub._build_app())


@pytest.fixture()
def effets(hub, monkeypatch):
    etat = {"publish": 0, "tool_call": 0}
    bus = importlib.import_module("nokido_agent.app.forge_swarm_bus")
    monkeypatch.setattr(bus, "publish", lambda *a, **k: etat.__setitem__("publish", etat["publish"] + 1))

    async def _tool_call(*a, **k):
        etat["tool_call"] += 1
        return "{}"

    monkeypatch.setattr(hub, "_tool_call", _tool_call)
    return etat


@pytest.mark.parametrize("route", ROUTES)
def test_appel_local_sans_jeton_d_un_compte_du_bac_refuse_sans_effet(app, hub, effets, monkeypatch, route):
    monkeypatch.setattr(hub, "_appelant_loopback_du_proprietaire", lambda request: False)
    from starlette.testclient import TestClient  # noqa: PLC0415
    with TestClient(app, client=("127.0.0.1", 12345)) as c:
        r = c.post(route, json={"task": "x", "goal": "x", "target": "x"})
    assert r.status_code == 401, r.text
    assert effets == {"publish": 0, "tool_call": 0}


def _faux_psutil(monkeypatch, connexions, comptes_pid, leve=False):
    ps = types.ModuleType("psutil")

    def _net(kind="tcp"):
        if leve:
            raise PermissionError("acces refuse")
        return connexions

    class _Proc:
        def __init__(self, pid=None):
            self.pid = pid

        def username(self):
            return comptes_pid.get(self.pid, "DESKTOP\\Hub")

    ps.net_connections = _net
    ps.Process = _Proc
    ps.process_iter = lambda attrs=None: [types.SimpleNamespace(info={"name": "explorer.exe",
                                                                       "username": "DESKTOP\\user"}),
                                          types.SimpleNamespace(info={"name": "python.exe",
                                                                       "username": "DESKTOP\\LaForgeSbxExec"})]
    monkeypatch.setitem(sys.modules, "psutil", ps)


def _req(port_cli=12345, port_srv=8766):
    return types.SimpleNamespace(client=types.SimpleNamespace(host="127.0.0.1", port=port_cli),
                                 scope={"server": ("127.0.0.1", port_srv)})


def _cnx(port_cli, port_srv, pid):
    return types.SimpleNamespace(laddr=types.SimpleNamespace(port=port_cli), raddr=types.SimpleNamespace(port=port_srv),
                                 pid=pid)


@pytest.fixture()
def sans_cache(hub, monkeypatch):
    monkeypatch.setattr(hub, "_COMPTES_LOOPBACK_CACHE", [0.0, frozenset()])


def test_liste_blanche_hub_et_session_interactive_jamais_le_bac(hub, monkeypatch, sans_cache):
    _faux_psutil(monkeypatch, [], {})
    comptes = hub._comptes_loopback_autorises()
    assert "desktop\\user" in comptes and "desktop\\hub" in comptes
    assert "desktop\\laforgesbxexec" not in comptes


def test_processus_du_bac_refuse(hub, monkeypatch, sans_cache):
    _faux_psutil(monkeypatch, [_cnx(12345, 8766, 77)], {77: "DESKTOP\\LaForgeSbxOffline"})
    assert hub._appelant_loopback_du_proprietaire(_req()) is False


def test_processus_de_l_owner_accepte(hub, monkeypatch, sans_cache):
    _faux_psutil(monkeypatch, [_cnx(12345, 8766, 42)], {42: "DESKTOP\\user"})
    assert hub._appelant_loopback_du_proprietaire(_req()) is True


def test_connexion_introuvable_refusee(hub, monkeypatch, sans_cache):
    _faux_psutil(monkeypatch, [_cnx(55555, 8766, 42)], {42: "DESKTOP\\user"})
    assert hub._appelant_loopback_du_proprietaire(_req()) is False


def test_psutil_en_erreur_refuse(hub, monkeypatch, sans_cache):
    _faux_psutil(monkeypatch, [], {}, leve=True)
    assert hub._appelant_loopback_du_proprietaire(_req()) is False


def test_port_client_absent_refuse(hub, monkeypatch, sans_cache):
    _faux_psutil(monkeypatch, [_cnx(12345, 8766, 42)], {42: "DESKTOP\\user"})
    assert hub._appelant_loopback_du_proprietaire(_req(port_cli=0)) is False

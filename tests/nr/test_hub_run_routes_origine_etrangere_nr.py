"""NR 08/12 -- les trois routes `run` du hub refusent une page d'un AUTRE site, meme arrivee par le loopback.

Audit secu 08/12 (skill Cloudflare, quick), candidat `hub/anonymous-run-routes` CONFIRME par mesure : un POST
`text/plain` sans jeton, `Origin` etrangere, vers 127.0.0.1:8766/api/swarm/run, a lance un fan-out LLM REEL (la
tache demo par defaut, un corps illisible donnant `body={}`). Une page web quelconque ouverte chez l'owner pouvait
donc declencher swarm/recon/ctf (ctf = bridge exegol). Correctif accorde par l'owner :
  - `Origin` d'un autre hote ou `Sec-Fetch-Site` cross-site/same-site, sans porteur valide -> 401, AUCUN effet ;
  - corps illisible -> 400 (plus jamais la demo) ;
  - meme origine (pages du hub) et appel sans en-tete navigateur (curl, script) : inchanges.
Harnais repris de test_recon_run_consomme_le_scope_nr.py (`_build_app`, effets comptes).
"""
from __future__ import annotations

import asyncio
import importlib
import sys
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

    def _publish(*a, **k):
        etat["publish"] += 1

    async def _tool_call(*a, **k):
        etat["tool_call"] += 1
        return "{}"

    monkeypatch.setattr(bus, "publish", _publish)
    monkeypatch.setattr(hub, "_tool_call", _tool_call)
    # EXG-C15 (12/12) : l'exemption loopback exige un processus de l'owner ; ces cas simulent l'owner. Le compte du
    # bac est couvert par tests/nr/test_loopback_compte_du_bac_nr.py.
    monkeypatch.setattr(hub, "_appelant_loopback_du_proprietaire", lambda request: True)
    return etat


def _post(app, route, headers=None, json=None, content=None):
    from starlette.testclient import TestClient  # noqa: PLC0415
    # Hote REEL du hub (16/12) : la garde navigateur globale refuse un hote de navigateur nomme hors loopback
    # (DNS rebinding) ; le « testserver » par defaut de TestClient en est un. Voir test_hub_garde_navigateur_globale_nr.
    with TestClient(app, client=("127.0.0.1", 12345), base_url="http://127.0.0.1:8766") as c:
        return c.post(route, headers=headers or {}, json=json, content=content)


@pytest.mark.parametrize("route", ROUTES)
def test_origine_etrangere_refusee_sans_aucun_effet(app, effets, route):
    r = _post(app, route, headers={"Origin": "https://evil.example", "Content-Type": "text/plain"},
              content=b'{"task": "x"}')
    assert r.status_code == 401, (route, r.status_code, r.text[:200])
    assert effets == {"publish": 0, "tool_call": 0}, effets


@pytest.mark.parametrize("route", ROUTES)
def test_sec_fetch_site_cross_site_refuse(app, effets, route):
    r = _post(app, route, headers={"Sec-Fetch-Site": "cross-site"}, json={"task": "x"})
    assert r.status_code == 401, (route, r.status_code)
    assert effets["publish"] == 0 and effets["tool_call"] == 0


def test_origine_null_refusee(app, effets):
    r = _post(app, "/api/swarm/run", headers={"Origin": "null"}, json={"task": "x", "roles": []})
    assert r.status_code == 401 and effets["tool_call"] == 0


def test_corps_illisible_400_et_jamais_la_demo(app, effets):
    r = _post(app, "/api/swarm/run", headers={"Content-Type": "text/plain"}, content=b"pas-du-json")
    assert r.status_code == 400, (r.status_code, r.text[:200])
    assert effets == {"publish": 0, "tool_call": 0}, "un corps illisible a lance la demo"


def test_meme_origine_page_du_hub_inchangee(app, effets):
    r = _post(app, "/api/swarm/run", headers={"Origin": "http://127.0.0.1:8766", "Sec-Fetch-Site": "same-origin"},
              json={"task": "x", "roles": []})
    assert r.status_code not in (400, 401), (r.status_code, r.text[:200])


def test_appel_local_sans_en_tete_navigateur_inchange(app, effets):
    r = _post(app, "/api/swarm/run", json={"task": "x", "roles": []})
    assert r.status_code not in (400, 401), (r.status_code, r.text[:200])

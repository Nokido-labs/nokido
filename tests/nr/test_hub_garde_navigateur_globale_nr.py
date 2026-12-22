"""NR 16/12 -- garde navigateur GLOBALE du hub :8766 (temps 1 de la decision owner « 2 temps »).

Mesure reelle 16/12 (source, curl sans jeton) : 10 routes GET rendaient 200 -- /api/hormones/active,
/api/watch/jobs (themes de veille prives), /api/graph/proprioception?file= (voisinage d'appels du code), etc. -- et
le CORS du hub autorisait « * » et « null » : toute page web ouverte chez l'owner pouvait LIRE ces reponses. La garde
`_appel_navigateur_etranger` (audit 08/12) n'etait appliquee qu'a trois routes `run`.

Contrat (temps 1) :
  - requete de navigateur d'un AUTRE site (Origin etrangere, Origin « null », Sec-Fetch-Site cross-site/same-site)
    sans porteur valide -> 401 sur TOUTE route, avant tout travail ;
  - DNS rebinding : requete de navigateur dont l'hote n'est pas le loopback -> 401, meme si Origin == Host ;
  - CORS : plus jamais « * » ni « null » en Access-Control-Allow-Origin ;
  - appel sans en-tete navigateur (curl, demon local) et page du hub lui-meme (meme origine loopback) : inchanges
    (le temps 2, jeton par defaut, est mesure a part en observation).
Harnais repris de test_hub_run_routes_origine_etrangere_nr.py (`_build_app`, TestClient loopback).
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# Routes GET mesurees a 200 sans jeton le 16/12 (curl reel sur le hub vivant).
ROUTES_GET = (
    "/api/hormones/active",
    "/api/watch/jobs",
    "/api/graph/stats",
    "/api/resource/state",
    "/api/sandbox/runtimes",
    "/api/mcp/servers",
    "/api/network/organism",
    "/ui/components",
    "/gui/sidebar",
    "/api/graph/proprioception",
)


@pytest.fixture(scope="module")
def hub():
    import nokido_hub as _h  # noqa: PLC0415
    return _h


@pytest.fixture(scope="module")
def app(hub):
    return asyncio.run(hub._build_app())


def _get(app, route, headers=None):
    from starlette.testclient import TestClient  # noqa: PLC0415
    with TestClient(app, client=("127.0.0.1", 12345), base_url="http://127.0.0.1:8766") as c:
        return c.get(route, headers=headers or {})


@pytest.mark.parametrize("route", ROUTES_GET)
def test_origine_etrangere_refusee_partout(app, route):
    r = _get(app, route, headers={"Origin": "https://evil.example"})
    assert r.status_code == 401, (route, r.status_code, r.text[:200])


@pytest.mark.parametrize("route", ROUTES_GET)
def test_sec_fetch_site_cross_site_refuse_partout(app, route):
    r = _get(app, route, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 401, (route, r.status_code)


def test_origine_null_refusee(app):
    r = _get(app, "/api/hormones/active", headers={"Origin": "null"})
    assert r.status_code == 401, r.status_code


def test_dns_rebinding_hote_non_loopback_refuse(app):
    """Page d'un domaine resolu vers 127.0.0.1 : Origin == Host (meme origine apparente), hote non loopback."""
    r = _get(app, "/api/hormones/active",
             headers={"Origin": "http://evil.example:8766", "Host": "evil.example:8766"})
    assert r.status_code == 401, r.status_code


def test_cors_jamais_joker(app):
    r = _get(app, "/api/hormones/active", headers={"Origin": "https://evil.example"})
    acao = r.headers.get("access-control-allow-origin", "")
    assert acao not in ("*", "null", "https://evil.example"), acao


def test_preflight_etranger_sans_autorisation(app):
    from starlette.testclient import TestClient  # noqa: PLC0415
    with TestClient(app, client=("127.0.0.1", 12345), base_url="http://127.0.0.1:8766") as c:
        r = c.options("/api/hormones/active", headers={
            "Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin", "") not in ("*", "https://evil.example"), dict(r.headers)


def test_meme_origine_loopback_inchangee(app):
    """Page servie par le hub lui-meme : la garde navigateur ne la refuse pas (le temps 2 tranchera le jeton)."""
    r = _get(app, "/api/hormones/active", headers={"Origin": "http://127.0.0.1:8766"})
    assert r.status_code != 401 or "origine" not in r.text, (r.status_code, r.text[:200])


def test_page_servie_par_ip_lan_meme_origine_inchangee(app):
    """Page du hub ouverte par son IP LAN/Tailscale : IP litterale = pas un rebinding (qui exige un NOM)."""
    from starlette.testclient import TestClient  # noqa: PLC0415
    with TestClient(app, client=("127.0.0.1", 12345), base_url="http://localhost:8766") as c:
        r = c.get("/api/hormones/active", headers={"Origin": "http://localhost:8766"})
    assert "origine etrangere" not in r.text, (r.status_code, r.text[:200])


def test_appel_sans_entete_navigateur_inchange(app):
    """curl / demon local : aucun en-tete navigateur -> la garde du temps 1 ne s'applique pas."""
    r = _get(app, "/api/hormones/active")
    assert "origine etrangere" not in r.text, r.text[:200]


@pytest.mark.parametrize("route", ("/health", "/.well-known/oauth-protected-resource/mcp"))
def test_liste_blanche_publique_jamais_refusee_par_la_garde(app, route):
    r = _get(app, route, headers={"Origin": "https://evil.example"})
    assert "origine etrangere" not in r.text, (route, r.status_code)

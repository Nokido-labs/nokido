"""NR N2 : le hub :8766 est une entree Technique sans doublons du portail :7400."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
from starlette.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import nokido_hub  # noqa: E402


@pytest.fixture(scope="module")
def hub_client():
    app = asyncio.run(nokido_hub._build_app())
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("path", "expected_location"),
    [
        ("/forge/rag", "http://127.0.0.1:7400/rag"),
        ("/forge/debate", "http://127.0.0.1:7400/forge/debate"),
        ("/forge/graph", "http://127.0.0.1:7400/graph/"),
        ("/forge/swarm", "http://127.0.0.1:7400/swarm"),
        ("/forge/postal", "http://127.0.0.1:7400/postal"),
    ],
)
def test_doublons_redirigent_308_vers_portail(hub_client: TestClient, path: str, expected_location: str) -> None:
    resp = hub_client.get(path, follow_redirects=False)
    assert resp.status_code == 308
    assert resp.headers.get("location") == expected_location


def test_network_onglets_mail_et_dialogue_fusionnes(hub_client: TestClient) -> None:
    resp = hub_client.get("/forge/network")
    assert resp.status_code == 200
    html = resp.text
    assert "http://127.0.0.1:7400/postal" in html
    assert "Conversations" in html
    assert "st('mail'" not in html
    assert 'id="panel-mail"' not in html
    assert 'href="/forge/postal"' not in html
    assert "Dialogue LLM" in html
    assert "sendMsg()" in html
    assert "loadDialog()" in html


def test_accueil_hub_technique_et_lien_retour_portail(hub_client: TestClient) -> None:
    resp = hub_client.get("/")
    assert resp.status_code == 200
    html = resp.text
    assert "Portail Nokido (:7400)" in html
    assert "http://127.0.0.1:7400/" in html
    for tech_route in ("/forge/network", "/forge/rings", "/forge/watch", "/forge/recon", "/forge/rag-stream"):
        assert tech_route in html
    for portal_route in (
        'href="/forge/rag"',
        'href="/forge/debate"',
        'href="/forge/swarm"',
        'href="/forge/postal"',
        'href="/forge/graph"',
        "/forge/feed",
        'href="/providers"',  # la page en double du hub ; le lien vers celle du portail (:7400/providers) est voulu
    ):
        assert portal_route not in html

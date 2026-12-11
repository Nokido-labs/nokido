"""NR -- RFC 9207 sur le pont des pairs : `iss` rendu avec le code, annonce SEULEMENT si identique a l'issuer servi.

17/11 : ChatGPT (doc Apps SDK, « Protect callbacks with issuer identification ») n'utilise la redirection
stable `/connector_platform_oauth_redirect` que si le serveur annonce `authorization_response_iss_parameter_supported`
et rend `iss` = `issuer` des metadonnees, comparaison EXACTE (pas de normalisation du « / » final). Sans cela il
se rabat sur `/connector/oauth/{callback_id}` -- mesure : les 3 clients ChatGPT enregistres l'utilisent, le pont
n'annoncait rien et `url_de_retour` ne rendait pas `iss`. Piege : le SDK sert l'issuer via AnyHttpUrl, donc AVEC
« / » final alors que `issuer_url` est pose sans. Chemin reel : document du SDK (build_metadata) + poser_complements.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[2]
PUBLIQUE = "https://noeud-test.tailnet-test.ts.net"
STABLE = "https://chatgpt.com/connector_platform_oauth_redirect"


@pytest.fixture
def module():
    spec = importlib.util.spec_from_file_location("nr_bridge_oauth_iss", ROOT / "tools/forge_bridge_oauth.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.reglages(PUBLIQUE)
    return m


def _document_servi(m, issuer=None):
    from mcp.server.auth.routes import build_metadata
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    from starlette.testclient import TestClient

    r = m.reglages(PUBLIQUE)
    meta = build_metadata(r.issuer_url, None, r.client_registration_options, r.revocation_options)
    doc = meta.model_dump(exclude_none=True, mode="json")
    if issuer is not None:
        doc["issuer"] = issuer

    async def servir(_requete):
        return JSONResponse(doc)

    app = Starlette(routes=[Route(m.CHEMIN_AS, servir)])
    m.poser_complements(app)
    with TestClient(app) as client:
        return client.get(m.CHEMIN_AS).json()


def test_emetteur_annonce_est_l_issuer_tel_que_servi(module):
    assert module.emetteur_annonce() == _document_servi(module)["issuer"] == PUBLIQUE + "/"


def test_retour_du_code_porte_iss_exact(module):
    url = module.url_de_retour(STABLE, "c0de", "oauth_s_a+b/c=")
    q = parse_qs(urlsplit(url).query)
    assert q["iss"] == [PUBLIQUE + "/"]
    assert q["code"] == ["c0de"] and q["state"] == ["oauth_s_a+b/c="]


def test_metadonnees_annoncent_rfc9207(module):
    doc = _document_servi(module)
    assert doc["authorization_response_iss_parameter_supported"] is True
    assert "none" in doc["token_endpoint_auth_methods_supported"]


def test_pas_d_annonce_si_issuer_servi_diverge(module):
    doc = _document_servi(module, issuer="https://autre.tailnet-test.ts.net/")
    assert "authorization_response_iss_parameter_supported" not in doc

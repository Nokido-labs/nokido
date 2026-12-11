# -*- coding: utf-8 -*-
"""test_webhub_surface_publique_nr.py — NR surface publique Web Hub :7400.

Vérifie :
1. _PUBLIC_PREFIXES vaut exactement la liste fermée cible.
2. Chemin réel (requête ASGI ou TestClient sur l'app, authentification activée), sans session :
   - GET /api/events/history -> 401 ou redirection
   - GET /api/host-capabilities -> 401 ou redirection
   - POST /api/opsec/set -> 401 ou redirection
   - GET /api/opsec/status -> ni 401 ni redirection
   - POST /api/events/publish -> ni 401 ni redirection
   - GET /health -> 200
3. events_adapter envoie un en-tête Authorization quand un jeton est fourni (urlopen simulé).
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch
import pytest
from starlette.testclient import TestClient

from app.web_hub import auth
from app.web_hub.auth import _PUBLIC_PREFIXES, AuthConfig
from app.tui_adapters import events_adapter


CIBLE_PUBLIC_PREFIXES = {
    "/health",
    "/auth/login",
    "/auth/logout",
    "/static",
    "/api/events/publish",
    "/api/opsec/status",
    "/api/anatomy",
    "/anatomy",
    "/api/loops",
}


def test_public_prefixes_liste_fermee():
    """(1) _PUBLIC_PREFIXES vaut exactement la liste fermee cible (comparaison d'ensembles)."""
    assert set(_PUBLIC_PREFIXES) == CIBLE_PUBLIC_PREFIXES


def test_chemin_reel_surface_publique_sans_session(monkeypatch):
    """(2) Chemin reel (requete ASGI ou TestClient sur l'app, authentification activee), sans session :

    - GET /api/events/history -> 401 ou redirection vers la connexion
    - GET /api/host-capabilities -> 401 ou redirection vers la connexion
    - POST /api/opsec/set -> 401 ou redirection vers la connexion
    - GET /api/opsec/status -> ni 401 ni redirection
    - POST /api/events/publish -> ni 401 ni redirection
    - GET /health -> 200
    """
    # Active l'auth avec un token admin valide pour ne pas tomber en fail_closed (503)
    admin_tok = "test_admin_token_webhub_1234567890"
    test_cfg = AuthConfig(
        enabled=True,
        admin_token=admin_tok,
        jwt_secret=b"0" * 32,
        jwt_ttl_s=3600,
        fail_closed=False,
    )

    from app.web_hub.app import app
    import app.web_hub.app as app_module

    monkeypatch.setattr(app_module, "AUTH_CFG", test_cfg)

    # client=('127.0.0.1', 50000) simule un client local standard (localhost)
    client = TestClient(app, client=("127.0.0.1", 50000), raise_server_exceptions=False)

    # 1. GET /api/events/history -> 401 ou redirection
    r1 = client.get("/api/events/history", follow_redirects=False)
    assert r1.status_code in (401, 301, 302, 303, 307, 308)

    # 2. GET /api/host-capabilities -> 401 ou redirection
    r2 = client.get("/api/host-capabilities", follow_redirects=False)
    assert r2.status_code in (401, 301, 302, 303, 307, 308)

    # 3. POST /api/opsec/set -> 401 ou redirection
    r3 = client.post("/api/opsec/set", json={"level": "STANDARD"}, follow_redirects=False)
    assert r3.status_code in (401, 301, 302, 303, 307, 308)

    # 4. GET /api/opsec/status -> ni 401 ni redirection
    r4 = client.get("/api/opsec/status", follow_redirects=False)
    assert r4.status_code not in (401, 301, 302, 303, 307, 308)

    # 5. POST /api/events/publish -> ni 401 ni redirection
    r5 = client.post(
        "/api/events/publish",
        json={"topic": "test.topic", "data": {"hello": "world"}},
        follow_redirects=False,
    )
    assert r5.status_code not in (401, 301, 302, 303, 307, 308)

    # 6. GET /health -> 200
    r6 = client.get("/health", follow_redirects=False)
    assert r6.status_code == 200


def test_events_adapter_authorization_header():
    """(3) events_adapter envoie un en-tete Authorization quand une session du web hub est ouverte.

    13/11 : la session vient de session_webhub (POST /auth/login), plus du jeton d'admission en Bearer."""
    mock_response = MagicMock()
    mock_response.read.return_value = b"[]"
    mock_response.__enter__.return_value = mock_response

    captured_requests = []

    def fake_urlopen(req, timeout=4.0):
        captured_requests.append(req)
        return mock_response

    with patch("app.tui_adapters.events_adapter.session_webhub.entetes",
               return_value={"Authorization": "Bearer dummy_token_abc"}), \
         patch("urllib.request.urlopen", side_effect=fake_urlopen):
        events_adapter.fetch_events(topics="*", limit=10)
        events_adapter.event_stats()

    assert len(captured_requests) == 2
    for r in captured_requests:
        auth_hdr = r.get_header("Authorization") or r.get_header("authorization")
        assert auth_hdr == "Bearer dummy_token_abc"

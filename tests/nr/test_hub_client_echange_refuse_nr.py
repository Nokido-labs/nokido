# -*- coding: utf-8 -*-
"""NR — lot 2b : l'echange RFC 8693 d'un jeton de LANCEUR doit ABOUTIR, et son refus doit etre LISIBLE.

Mesure 02/12 (`run action=trusted_script tools/forge_supervisor_ctl.py "ensure NokidoWatchAgent"`, compte
LaForgeTrusted) : `[hub_client] agent=SUPERVISOR_CTL portee nokido_ensure_service:appel NON accordee par echange
RFC 8693`, alors que la portee EST dans POLITIQUE_DEFAUT["SUPERVISOR_CTL"]. Le client ne disait que le TYPE
d'exception : la cause etait illisible.

Cause MESUREE (job_3c02242d7d34, sandbox/logs/oauth_token_erreurs.jsonl) : /oauth/token rendait 500 `server_error`
(RuntimeError a forge_oauth_route.py:245, trames starlette `requests.py` body->stream = « Stream consumed »), pour
TOUT echange — jeton de job du hub compris. `forge_oauth_http.jeton` lisait `request.form()` (corps consomme) PUIS
deleguait le grant token-exchange au flot RFC 8693, qui relisait `request.body()`.

Ce fichier fige les deux exigences de la consigne :
  1. sur refus, le client journalise le CODE HTTP et `error` / `error_description` — jamais un jeton ;
  2. un jeton de sujet emis hors du hub (comme le fait un lanceur hote) traverse la couche HTTP REELLE
     (`forge_oauth_http.jeton` -> `forge_oauth_route.oauth_token`) et rend un jeton d'acces pour sa portee.
"""
import io
import json
import logging
import sys
import urllib.error
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE.parent), str(RACINE)]

from nokido_agent.app import forge_hub_client as HC  # noqa: E402
from app import forge_dpop as DP  # noqa: E402
from app import forge_oauth_http as H  # noqa: E402
from app import forge_oauth_route as OAR  # noqa: E402
from app import forge_token_exchange as TX  # noqa: E402
from app.forge_coffre_cloisonne import cle_ephemere  # noqa: E402

URL_TEST = "http://testserver/oauth/token"
SECRET_TEST = b"secret-de-test-lot2b-echange"   # jamais un secret reel  # gitleaks:allow
PORTEE = "nokido_ensure_service:appel"


@pytest.fixture
def client_lanceur(monkeypatch):
    """Un HubClient de LANCEUR : jeton de sujet present, aucun acces au coffre."""
    monkeypatch.setenv("NOKIDO_JOB_SUBJECT_TOKEN", "sujet-factice")
    monkeypatch.setenv("NOKIDO_JOB_ID", "sujet_supervisor_ctl_factice")
    monkeypatch.setattr(HC, "_echange_arme", lambda: True)
    monkeypatch.setattr(HC, "_resoudre_jeton",
                        lambda agent: pytest.fail("coffre lu : un jeton de sujet suffit"))
    return HC.HubClient(agent="SUPERVISOR_CTL")


def _refus(corps: bytes, code: int = 400):
    return urllib.error.HTTPError(URL_TEST, code, "Bad Request", {}, io.BytesIO(corps))


def test_refus_echange_dit_le_code_http_et_la_cause(monkeypatch, client_lanceur, caplog):
    """Exigence 1 de la consigne : code HTTP + `error` / `error_description`, la ou le client ne disait que le type."""
    def urlopen(req, timeout=None):
        raise _refus(b'{"error": "invalid_grant", '
                     b'"error_description": "subject_token invalide ou expire"}')

    monkeypatch.setattr(HC.urllib.request, "urlopen", urlopen)
    with caplog.at_level(logging.WARNING, logger=HC.__name__):
        assert client_lanceur._echanger_portee(PORTEE) is None
    dit = " | ".join(r.getMessage() for r in caplog.records)
    assert "400" in dit, dit
    assert "invalid_grant" in dit, dit
    assert "subject_token invalide ou expire" in dit, dit


def test_refus_echange_ne_reecrit_jamais_un_jeton(monkeypatch, client_lanceur, caplog):
    """La description rendue par le hub peut citer le jeton : le journal ne doit jamais le reprendre."""
    # chaines adjacentes : meme jeton factice a l'execution, aucun JWT en clair pour les scanners de secrets
    # (rapport codeclanker 13/12 ; NR tests/nr/test_leurres_sans_motif_de_secret_nr.py)
    faux = "eyJhbGciOiJIUzI1NiJ9" ".eyJqb2JfaWQiOiJ4eXoifQ.c2lnbmF0dXJlLWZhY3RpY2U"

    def urlopen(req, timeout=None):
        raise _refus(json.dumps({"error": "invalid_grant",
                                 "error_description": "jeton %s refuse" % faux}).encode())

    monkeypatch.setattr(HC.urllib.request, "urlopen", urlopen)
    with caplog.at_level(logging.WARNING, logger=HC.__name__):
        client_lanceur._echanger_portee(PORTEE)
    dit = " | ".join(r.getMessage() for r in caplog.records)
    assert faux not in dit, dit
    assert "invalid_grant" in dit, dit


def test_jeton_de_lanceur_emis_hors_hub_est_echangeable(monkeypatch):
    """Exigence 2 (echoue aujourd'hui en 500) : la couche HTTP REELLE du hub — `forge_oauth_http.jeton` arme
    delegue le grant token-exchange a `forge_oauth_route.oauth_token` — echange le jeton d'un lanceur."""
    monkeypatch.setenv("NOKIDO_OAUTH_CLIENTS", "1")
    monkeypatch.setattr(OAR, "_secret", lambda: SECRET_TEST)

    tc = TestClient(
        Starlette(routes=H.routes(lambda: None, "http://testserver", delegue_jeton=OAR.oauth_token)),
        raise_server_exceptions=False,
    )
    env = {}
    jid = OAR.preparer_env_jeton_sujet("SUPERVISOR_CTL", portees=[PORTEE], ttl=60, env=env)
    r = tc.post("/oauth/token",
                data={"grant_type": TX.GRANT_TYPE,
                      "subject_token": env["NOKIDO_JOB_SUBJECT_TOKEN"],
                      "subject_token_type": TX.TYPE_JOB,
                      "job_id": jid, "audience": "hub", "scope": PORTEE},
                headers={"DPoP": DP.creer_preuve("POST", URL_TEST, cle=cle_ephemere()),
                         "Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 200, "refus inattendu : %s %s" % (r.status_code, r.text[:300])
    corps = r.json()
    assert corps.get("access_token"), corps
    assert PORTEE in (corps.get("scope") or ""), corps

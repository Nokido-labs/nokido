"""NR 20/11 — appairement « OpenCode web -> hub » : l'URL d'autorisation rejouee sur la page du hub.

Constat par lecture (app/forge_oauth_http.py:128-147, forge_oauth_clients.py:132-143) : le hub sert un flot
authorization_code + PKCE (RFC 6749/7636), PAS un flot device : aucun `user_code`, `verification_uri` ni champ de
saisie n'existe cote hub. La page /oauth/authorize est une page d'attente qui porte l'identifiant de demande
(`demande`) ; la decision se prend au tray. Ces tests verrouillent ce que le hub PEUT garantir : l'identifiant
de la demande n'est pas perdu entre l'URL, la page, son rafraichissement et le suivi d'etat.
"""
import base64
import hashlib
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.testclient import TestClient

from app import forge_oauth_clients as C
from app import forge_oauth_http as H
from app import forge_signature_hub as S

ISS = "http://127.0.0.1:8766"
RES = ISS + "/mcp"
REDIR = "http://127.0.0.1:41111/cb"
VERIF = "y" * 60
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()


async def _delegue(request):
    return JSONResponse({"delegue": "rfc8693"})


@pytest.fixture
def banc(tmp_path, monkeypatch):
    coffre = {}
    sig = S.obtenir_signataire(nom_cle="t-appair", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    autorite = C.AutoriteClientsHub(tmp_path, sig, RES, ISS)
    monkeypatch.setenv("NOKIDO_OAUTH_CLIENTS", "1")
    notifies = []
    app = Starlette(routes=H.routes(lambda: autorite, ISS, delegue_jeton=_delegue,
                                    notifier=lambda ident, d: notifies.append(ident)))
    tc = TestClient(app, follow_redirects=False)
    cid = tc.post("/oauth/register", json={"redirect_uris": [REDIR], "client_name": "OpenCode"}).json()["client_id"]
    return tc, cid, notifies


def _url_client(cid):
    return {"response_type": "code", "client_id": cid, "redirect_uri": REDIR, "code_challenge": DEFI,
            "code_challenge_method": "S256", "resource": RES, "state": "s1"}


def test_decouverte_annonce_l_autorisation(banc):
    tc, _, _ = banc
    m = tc.get("/.well-known/oauth-authorization-server").json()
    assert m["authorization_endpoint"] == ISS + "/oauth/authorize"
    assert "device_authorization_endpoint" not in m          # pas de flot device : pas de user_code a prefiller
    assert tc.get("/.well-known/oauth-protected-resource").json()["authorization_servers"] == [ISS]


def test_identifiant_de_demande_porte_par_la_page_et_son_suivi(banc):
    tc, cid, notifies = banc
    r = tc.get("/oauth/authorize", params=_url_client(cid))
    assert r.status_code == 200 and len(notifies) == 1
    ident = notifies[0]
    assert ident in r.text                                    # visible sur la page
    suivi = re.search(r"url=(/oauth/authorize/etat\?demande=[^'\"]+)", r.text).group(1)
    assert parse_qs(urlsplit(suivi).query)["demande"] == [ident]   # non perdu dans le rafraichissement
    assert tc.get(suivi).status_code == 202                   # en attente, pas « inconnue »


def test_decision_rend_le_code_au_client_avec_state(banc):
    tc, cid, notifies = banc
    tc.get("/oauth/authorize", params=_url_client(cid))
    url = H.decider(notifies[0], accord=True, identite="OAUTH_test", ring=3)
    q = parse_qs(urlsplit(url).query)
    assert q["state"] == ["s1"] and q["code"] and q["iss"] == [ISS]

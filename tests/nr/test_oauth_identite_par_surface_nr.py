# -*- coding: utf-8 -*-
"""NR 21/11 — Consigne D : identite OAuth PAR SURFACE pour Antigravity App vs Antigravity IDE (provenance).

Couvre :
  - Observation pre-auth : `[mcp/initialize] clientInfo=<nom> version=<v> authentifie=<oui|non>` avant 401 ;
  - Clients publics pre-inscrits distincts (`nkc_agy_app` / `nkc_agy_ide`), redirect_uris HTTPS exacte dans
    `REDIRECTIONS_HTTPS_ADMISES` (toute autre HTTPS refusee en `invalid_request` sans divulguer l'URI) ;
  - Pre-liaison `surface_attendue` (motif exact ou liste de noms depuis `config/oauth_surfaces.json`) : mismatch ->
    401 + alerte owner ; absent sur client pre-inscrit -> liaison au 1er vu + alerte « confirmer » ;
  - Conformite RFC : 6749 §2.1-2.3, 8252 §8.4, 9700 §2.1/§4.1/§4.14.2, 7636 (S256 seul), 8707 + MCP 2025-06-18,
    compatibilite S2 DPoP (RFC 9449) et S3 (duree absolue de famille).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from starlette.testclient import TestClient

_RACINE = Path(__file__).resolve().parents[2]
for _p in (_RACINE, _RACINE / "app", _RACINE / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app import forge_dpop as D  # noqa: E402
from app import forge_oauth_clients as C  # noqa: E402
from app import forge_oauth_route as R  # noqa: E402
from app import forge_signature_hub as S  # noqa: E402

ISS = "http://127.0.0.1:8766"
RES = ISS + "/mcp"
AUTRE_RES = "http://127.0.0.1:9200/mcp"
REDIR_AGY = "https://antigravity.google/oauth-callback"
VERIF = "v" * 64
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()
STATE = "etat-test-surface-confidentiel"


class Horloge:
    def __init__(self, t0: float | None = None):
        self.t = float(int(time.time())) if t0 is None else float(t0)

    def __call__(self) -> float:
        return self.t


@pytest.fixture(autouse=True)
def _propre(monkeypatch, tmp_path):
    D._jti_vus.clear()
    monkeypatch.setenv("NOKIDO_OAUTH_CLIENTS", "1")
    monkeypatch.setattr(C, "CONFIG_SURFACES", tmp_path / "oauth_surfaces_absent.json")
    yield
    D._jti_vus.clear()


def _signataire():
    coffre: dict[str, str] = {}
    return S.obtenir_signataire(nom_cle="test-surface", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


def _autorite(tmp_path, horloge=None):
    return C.AutoriteClientsHub(
        tmp_path, _signataire(), RES, ISS,
        horloge=horloge or Horloge(),
        ressources_annexes={AUTRE_RES: {"pair:collaborer"}},
    )


def _params(cid="nkc_agy_app", **sur):
    p = {
        "response_type": "code",
        "client_id": cid,
        "redirect_uri": REDIR_AGY,
        "code_challenge": DEFI,
        "code_challenge_method": "S256",
        "resource": RES,
        "scope": "mcp:hub",
        "state": STATE,
    }
    p.update(sur)
    return {k: v for k, v in p.items() if v is not None}


def _preuve_dpop(methode: str, uri: str, cle, jeton: str | None = None, iat: float | None = None) -> str:
    entete = {"typ": "dpop+jwt", "alg": "ES256", "jwk": D.jwk_public(cle)}
    charge = {
        "jti": secrets.token_urlsafe(12),
        "htm": methode.upper(),
        "htu": uri.split("#", 1)[0].split("?", 1)[0],
        "iat": int(time.time() if iat is None else iat),
    }
    if jeton is not None:
        charge["ath"] = D.hacher_jeton(jeton)
    corps = "%s.%s" % (
        D.b64u(json.dumps(entete, separators=(",", ":")).encode()),
        D.b64u(json.dumps(charge, separators=(",", ":")).encode()),
    )
    sig = D._der_vers_jws(cle.sign(corps.encode("ascii"), ec.ECDSA(hashes.SHA256())))
    return "%s.%s" % (corps, D.b64u(sig))


@pytest.fixture()
def env_hub(tmp_path, monkeypatch):
    import app.forge_oauth_http as oh
    import nokido_agent.app.forge_audit_log as audit_log
    import nokido_agent.app.forge_authz_shadow as authz_shadow
    import nokido_agent.app.forge_mcp_elicitation as elic
    import nokido_agent.app.forge_ordres_bureau as ordres
    import nokido_hub as hub

    monkeypatch.setenv("NOKIDO_OAUTH_CLIENTS", "1")
    monkeypatch.setenv("NOKIDO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NOKIDO_HUB_EMETTEUR", ISS)
    monkeypatch.setattr(hub, "_SANDBOX", tmp_path / "sandbox")
    monkeypatch.setattr(hub, "DB", tmp_path / "embeddings.db")
    monkeypatch.setattr(hub, "_write_db", lambda _event: None)
    monkeypatch.setattr(hub, "_log_network", lambda *a, **k: {})
    monkeypatch.setattr(hub, "HUB_TOKEN", "")
    monkeypatch.setattr(hub, "_AGENT_TOKENS", {})
    monkeypatch.setattr(audit_log, "DB_PATH", tmp_path / "audit.db")
    monkeypatch.setattr(audit_log, "_INIT_DONE", False)
    monkeypatch.setattr(authz_shadow, "actif", lambda: False)
    monkeypatch.setattr(elic, "FICHIER_SESSIONS", tmp_path / "mcp_sessions.json")
    monkeypatch.setattr(elic, "JOURNAL_CLIENTS", tmp_path / "mcp_clients.jsonl")

    sig = _signataire()
    monkeypatch.setattr(S, "obtenir_signataire", lambda **_kw: sig)

    alertes: list[tuple[str, str, str, str]] = []
    monkeypatch.setattr(C, "_emettre_alerte", lambda s, g, d, e: alertes.append((s, g, d, e)) or "ok")

    ordres_deposes: list[dict] = []
    monkeypatch.setattr(
        ordres, "deposer",
        lambda genre, demandeur, resume, a_valider=True, cible="": ordres_deposes.append(
            {"genre": genre, "demandeur": demandeur, "resume": resume, "a_valider": a_valider, "cible": cible}
        ) or "ord-test",
    )

    app_starlette = asyncio.run(hub._build_app())
    tc = TestClient(app_starlette, follow_redirects=False)
    return tc, hub, oh, tmp_path, alertes, ordres_deposes


def _consentir_et_obtenir_jetons(tc: TestClient, oh, cid: str, ring: int = 3) -> tuple[str, dict]:
    r_auth = tc.get("/oauth/authorize", params=_params(cid=cid))
    assert r_auth.status_code == 200
    ident = oh.demandes_en_attente()[-1]
    identite = "OAUTH_" + cid[:40]
    oh.decider(ident, accord=True, identite=identite, ring=ring)
    r_etat = tc.get("/oauth/authorize/etat", params={"demande": ident})
    assert r_etat.status_code == 302
    code = parse_qs(urlsplit(r_etat.headers["location"]).query)["code"][0]
    r_tok = tc.post("/oauth/token", data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR_AGY,
        "client_id": cid,
        "code_verifier": VERIF,
        "resource": RES,
    })
    assert r_tok.status_code == 200
    return identite, r_tok.json()


def _init_payload(nom: str, version: str = "1.0", req_id: int = 1) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": nom, "version": version},
        },
    }


# ── Livrables D1-D3 : pre-inscrits, redirections HTTPS, identites, pre-liaison, observation ──────────────

def test_clients_preinscrits_agy_app_et_ide_valides():
    clients = C.clients_preinscrits()
    for cid, nom in (("nkc_agy_app", "Antigravity App"), ("nkc_agy_ide", "Antigravity IDE")):
        c = clients[cid]
        assert c["client_id"] == cid
        assert c["client_name"] == nom
        assert c["token_endpoint_auth_method"] == "none"
        assert "client_secret" not in c
        assert c["grant_types"] == ["authorization_code", "refresh_token"]
        assert c["response_types"] == ["code"]
        assert c["redirect_uris"] == [REDIR_AGY]
        assert c["preinscrit"] is True


@pytest.mark.parametrize("uri", [
    "https://evil.example/cb",
    "https://antigravity.google/oauth-callback/",
    "https://antigravity.google/oauth-callback?x=1",
    "https://ANTIGRAVITY.google/oauth-callback",
    "http://antigravity.google/oauth-callback",
    "https://antigravity.google.evil.example/oauth-callback",
])
def test_https_hors_liste_blanche_refusee_dans_clients_preinscrits(monkeypatch, uri):
    monkeypatch.setitem(C.CLIENTS_PREINSCRITS, "nkc_https_inconnu", {
        "client_name": "Inconnu",
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "redirect_uris": [uri],
    })
    with pytest.raises(ValueError, match="invalid_request") as exc:
        C.clients_preinscrits()
    assert uri not in str(exc.value)


@pytest.mark.parametrize("autre_uri", [
    "https://evil.example/cb",
    "https://antigravity.google/oauth-callback?suite=1",
    "https://antigravity.google/oauth-callback/",
    "https://claude.ai/api/mcp/auth_callback",
    "http://127.0.0.1:19876/mcp/oauth/callback",
])
def test_authorize_nkc_agy_app_autre_redirect_uri_refuse(tmp_path, autre_uri):
    a = _autorite(tmp_path)
    did, err, peut, url = a.demander_autorisation(_params(cid="nkc_agy_app", redirect_uri=autre_uri))
    assert did is None and err == "invalid_request" and peut is False and url is None


def test_deux_clients_donnent_deux_identites_distinctes_et_consentement_nomme_surface(env_hub):
    tc, _, oh, _, _, ordres_deposes = env_hub
    id_app, tok_app = _consentir_et_obtenir_jetons(tc, oh, "nkc_agy_app")
    id_ide, tok_ide = _consentir_et_obtenir_jetons(tc, oh, "nkc_agy_ide")

    assert id_app == "OAUTH_nkc_agy_app"
    assert id_ide == "OAUTH_nkc_agy_ide"
    assert id_app != id_ide
    assert len(ordres_deposes) == 2
    assert "Antigravity App" in ordres_deposes[0]["resume"]
    assert "Antigravity IDE" in ordres_deposes[1]["resume"]

    c_app, _ = oh.verifier_jeton_client(tok_app["access_token"])
    c_ide, _ = oh.verifier_jeton_client(tok_ide["access_token"])
    assert c_app["sub"] == "OAUTH_nkc_agy_app" and c_app["client_id"] == "nkc_agy_app"
    assert c_ide["sub"] == "OAUTH_nkc_agy_ide" and c_ide["client_id"] == "nkc_agy_ide"


def test_journal_observation_initialize_sans_jeton_ni_fuite(env_hub, caplog):
    tc, _, oh, _, _, _ = env_hub
    caplog.set_level(logging.INFO)

    r_401 = tc.post("/mcp", json=_init_payload("Antigravity IDE", "2.7.0"), headers={
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    })
    assert r_401.status_code == 401
    assert "WWW-Authenticate" in r_401.headers
    msgs_non = [r.getMessage() for r in caplog.records if "[mcp/initialize]" in r.getMessage()]
    assert any(
        "clientInfo=Antigravity IDE" in m and "version=2.7.0" in m and "authentifie=non" in m
        for m in msgs_non
    ), msgs_non

    caplog.clear()
    _, tok_app = _consentir_et_obtenir_jetons(tc, oh, "nkc_agy_app")
    secret_tok = tok_app["access_token"]
    r_200 = tc.post("/mcp", json=_init_payload("Antigravity App", "1.4.0", req_id=2), headers={
        "Authorization": "Bearer " + secret_tok,
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    })
    assert r_200.status_code == 200
    msgs_oui = [r.getMessage() for r in caplog.records if "[mcp/initialize]" in r.getMessage()]
    assert any(
        "clientInfo=Antigravity App" in m and "version=1.4.0" in m and "authentifie=oui" in m
        for m in msgs_oui
    ), msgs_oui
    corpus = "\n".join(r.getMessage() for r in caplog.records)
    assert secret_tok not in corpus and "Bearer " not in corpus


def test_sans_surface_attendue_liaison_premier_vu_et_alerte_confirmer(env_hub):
    tc, _, oh, tmp_path, alertes, _ = env_hub
    _, tok_app = _consentir_et_obtenir_jetons(tc, oh, "nkc_agy_app")
    hdrs = {
        "Authorization": "Bearer " + tok_app["access_token"],
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    r1 = tc.post("/mcp", json=_init_payload("Antigravity App Mesuree", "1.0", req_id=1), headers=hdrs)
    assert r1.status_code == 200
    assert len(alertes) == 1
    sujet, _grav, detail, _ = alertes[0]
    assert sujet == "oauth:liaison_initiale:OAUTH_NKC_AGY_APP"
    assert "liaison initiale de OAUTH_NKC_AGY_APP à Antigravity App Mesuree : confirmer" in detail

    r2 = tc.post("/mcp", json=_init_payload("Antigravity App Mesuree", "1.0", req_id=2), headers=hdrs)
    assert r2.status_code == 200
    assert len(alertes) == 1

    r3 = tc.post("/mcp", json=_init_payload("Antigravity IDE", "2.7.0", req_id=3), headers=hdrs)
    assert r3.status_code == 401
    assert r3.json()["error"]["code"] == -32001
    assert len(alertes) == 2 and alertes[1][1] == "high"
    assert tok_app["access_token"] not in r3.text and tok_app["access_token"] not in repr(alertes)
    assert (tmp_path / "sandbox" / "oauth_clients" / "identites_surfaces.json").is_file()


def test_avec_surface_attendue_refuse_401_et_alerte_sur_mauvaise_surface(env_hub, monkeypatch):
    tc, _, oh, tmp_path, alertes, _ = env_hub
    cfg = tmp_path / "oauth_surfaces.json"
    cfg.write_text(json.dumps({
        "nkc_agy_app": {"surface_attendue": "Antigravity App"},
        "nkc_agy_ide": {"surface_attendue": ["Antigravity IDE", "Antigravity IDE 2.7"]},
    }), encoding="utf-8")
    monkeypatch.setattr(C, "CONFIG_SURFACES", cfg)

    _, tok_app = _consentir_et_obtenir_jetons(tc, oh, "nkc_agy_app")
    hdrs_app = {
        "Authorization": "Bearer " + tok_app["access_token"],
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    r_bad = tc.post("/mcp", json=_init_payload("Antigravity IDE", "2.7.0", req_id=1), headers=hdrs_app)
    assert r_bad.status_code == 401
    assert r_bad.json()["error"]["code"] == -32001
    assert len(alertes) == 1 and alertes[0][1] == "high"
    assert tok_app["access_token"] not in r_bad.text and tok_app["access_token"] not in repr(alertes)

    r_ok = tc.post("/mcp", json=_init_payload("Antigravity App", "1.0", req_id=2), headers=hdrs_app)
    assert r_ok.status_code == 200
    assert len(alertes) == 1

    _, tok_ide = _consentir_et_obtenir_jetons(tc, oh, "nkc_agy_ide")
    hdrs_ide = {
        "Authorization": "Bearer " + tok_ide["access_token"],
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    assert tc.post("/mcp", json=_init_payload("Antigravity IDE 2.7", "2.7.0", req_id=3), headers=hdrs_ide).status_code == 200
    r_ide_bad = tc.post("/mcp", json=_init_payload("Antigravity App", "1.0", req_id=4), headers=hdrs_ide)
    assert r_ide_bad.status_code == 401
    assert len(alertes) == 2


# ── Conformite RFC (un test `test_rfc_<n>_...` par exigence) ───────────────────────────────────────────

def test_rfc_6749_2_1_client_public_preinscrit_sans_secret():
    clients = C.clients_preinscrits()
    for cid in ("nkc_agy_app", "nkc_agy_ide"):
        c = clients[cid]
        assert c["token_endpoint_auth_method"] == "none"
        assert "client_secret" not in c


def test_rfc_8252_8_4_clients_natifs_publics():
    clients = C.clients_preinscrits()
    assert clients["nkc_agy_app"]["client_id"] != clients["nkc_agy_ide"]["client_id"]
    for cid in ("nkc_agy_app", "nkc_agy_ide"):
        c = clients[cid]
        assert c["token_endpoint_auth_method"] == "none"
        assert c["redirect_uris"] == [REDIR_AGY]


def test_rfc_9700_2_1_et_4_1_pkce_obligatoire_et_redirect_exact(tmp_path):
    a = _autorite(tmp_path)
    for mauvais in (
        {"code_challenge": None},
        {"code_challenge": ""},
        {"code_challenge": "trop-court"},
        {"code_challenge_method": None},
    ):
        did, err, peut, url = a.demander_autorisation(_params(cid="nkc_agy_app", **mauvais))
        assert did is None and err == "invalid_request" and peut is True and url is not None

    did_ok, err_ok, _, _ = a.demander_autorisation(_params(cid="nkc_agy_app"))
    assert err_ok is None
    code = parse_qs(urlsplit(a.accorder(did_ok, identite="OAUTH_nkc_agy_app", ring=3)).query)["code"][0]
    st, corps = a.jeton({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR_AGY,
        "client_id": "nkc_agy_app",
        "resource": RES,
    })
    assert st == 400 and corps["error"] == "invalid_request"

    did2, err2, peut2, url2 = a.demander_autorisation(_params(
        cid="nkc_agy_app", redirect_uri="https://antigravity.google/oauth-callback?extra=1"
    ))
    assert did2 is None and err2 == "invalid_request" and peut2 is False and url2 is None


def test_rfc_7636_pkce_s256_seul(tmp_path):
    a = _autorite(tmp_path)
    did, err, peut, _ = a.demander_autorisation(_params(
        cid="nkc_agy_ide", code_challenge=VERIF, code_challenge_method="plain"
    ))
    assert did is None and err == "invalid_request" and peut is True

    did_ok, err_ok, _, _ = a.demander_autorisation(_params(cid="nkc_agy_ide"))
    assert err_ok is None
    code = parse_qs(urlsplit(a.accorder(did_ok, identite="OAUTH_nkc_agy_ide", ring=3)).query)["code"][0]
    st, corps = a.jeton({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR_AGY,
        "client_id": "nkc_agy_ide",
        "code_verifier": "x" * 64,
        "resource": RES,
    })
    assert st == 400 and corps["error"] == "invalid_grant"


def test_rfc_8707_et_mcp_resource_audience_exacte(tmp_path):
    a = _autorite(tmp_path)
    did, err, peut, _ = a.demander_autorisation(_params(cid="nkc_agy_app", resource="http://autre.example/mcp"))
    assert did is None and err == "invalid_target" and peut is True

    did_ok, err_ok, _, _ = a.demander_autorisation(_params(cid="nkc_agy_app", resource=RES))
    assert err_ok is None
    code = parse_qs(urlsplit(a.accorder(did_ok, identite="OAUTH_nkc_agy_app", ring=3)).query)["code"][0]
    st, corps = a.jeton({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR_AGY,
        "client_id": "nkc_agy_app",
        "code_verifier": VERIF,
        "resource": AUTRE_RES,
    })
    assert st == 400 and corps["error"] == "invalid_target"

    did_pont, err_pont, _, _ = a.demander_autorisation(_params(
        cid="nkc_agy_app", resource=AUTRE_RES, scope="pair:collaborer"
    ))
    assert err_pont is None
    code_pont = parse_qs(urlsplit(a.accorder(did_pont, identite="OAUTH_nkc_agy_app", ring=3)).query)["code"][0]
    st_ok, j_pont = a.jeton({
        "grant_type": "authorization_code",
        "code": code_pont,
        "redirect_uri": REDIR_AGY,
        "client_id": "nkc_agy_app",
        "code_verifier": VERIF,
        "resource": AUTRE_RES,
    })
    assert st_ok == 200
    charge, motif = a.verifier_acces(j_pont["access_token"])
    assert charge is None and motif == "audience hors ressource (RFC 8707)"


def test_rfc_9700_4_14_2_rotation_et_reutilisation_inchanges(tmp_path):
    a = _autorite(tmp_path)
    did, err, _, _ = a.demander_autorisation(_params(cid="nkc_agy_app"))
    assert err is None
    code = parse_qs(urlsplit(a.accorder(did, identite="OAUTH_nkc_agy_app", ring=3)).query)["code"][0]
    st1, j1 = a.jeton({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR_AGY,
        "client_id": "nkc_agy_app",
        "code_verifier": VERIF,
        "resource": RES,
    })
    assert st1 == 200
    st2, j2 = a.jeton({
        "grant_type": "refresh_token",
        "refresh_token": j1["refresh_token"],
        "client_id": "nkc_agy_app",
    })
    assert st2 == 200 and j2["refresh_token"] != j1["refresh_token"]

    # Reutilisation de l'ancien refresh token -> invalid_grant + toute la famille revoquee
    st_rejeu, err_rejeu = a.jeton({
        "grant_type": "refresh_token",
        "refresh_token": j1["refresh_token"],
        "client_id": "nkc_agy_app",
    })
    assert st_rejeu == 400 and err_rejeu["error"] == "invalid_grant"
    st_suite, err_suite = a.jeton({
        "grant_type": "refresh_token",
        "refresh_token": j2["refresh_token"],
        "client_id": "nkc_agy_app",
    })
    assert st_suite == 400 and err_suite["error"] == "invalid_grant"
    charge, motif = a.verifier_acces(j2["access_token"])
    assert charge is None and motif == "octroi revoque"


def test_rfc_9449_et_s3_compatibilite_dpop_et_duree_absolue(tmp_path, monkeypatch):
    monkeypatch.setenv("NOKIDO_OAUTH_FAMILLE_MAX_S", "3600")
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())
    autre_cle = ec.generate_private_key(ec.SECP256R1())

    did, err, _, _ = a.demander_autorisation(_params(cid="nkc_agy_app"))
    assert err is None
    code = parse_qs(urlsplit(a.accorder(did, identite="OAUTH_nkc_agy_app", ring=3)).query)["code"][0]
    st, j = a.jeton(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIR_AGY,
            "client_id": "nkc_agy_app",
            "code_verifier": VERIF,
            "resource": RES,
        },
        dpop_preuve=_preuve_dpop("POST", ISS + "/oauth/token", cle, iat=h()),
        methode="POST",
        url=ISS + "/oauth/token",
    )
    assert st == 200 and j["token_type"] == "DPoP"

    # Acces /mcp : DPoP valide accepte, Bearer seul refuse
    charge_ok, motif_ok = a.verifier_acces(
        j["access_token"],
        dpop_preuve=_preuve_dpop("POST", RES, cle, jeton=j["access_token"], iat=h()),
        methode="POST",
        uri=RES,
        schema="DPoP",
    )
    assert charge_ok is not None and motif_ok is None
    charge_ko, _ = a.verifier_acces(j["access_token"], methode="POST", uri=RES, schema="Bearer")
    assert charge_ko is None

    # Refresh lie (client public RFC 9449 §5) refuse avec autre cle
    st_bad, err_bad = a.jeton(
        {"grant_type": "refresh_token", "refresh_token": j["refresh_token"], "client_id": "nkc_agy_app"},
        dpop_preuve=_preuve_dpop("POST", ISS + "/oauth/token", autre_cle, iat=h()),
        methode="POST",
        url=ISS + "/oauth/token",
    )
    assert st_bad == 400 and err_bad["error"] == "invalid_grant"

    # Renouvellement valide avant expiration absolue S3
    h.t += 1800
    st_r, j_r = a.jeton(
        {"grant_type": "refresh_token", "refresh_token": j["refresh_token"], "client_id": "nkc_agy_app"},
        dpop_preuve=_preuve_dpop("POST", ISS + "/oauth/token", cle, iat=h()),
        methode="POST",
        url=ISS + "/oauth/token",
    )
    assert st_r == 200 and j_r["token_type"] == "DPoP"

    # Au-dela de la duree absolue S3 (3600 s) -> invalid_grant meme avec DPoP valide
    h.t += 2000
    st_exp, err_exp = a.jeton(
        {"grant_type": "refresh_token", "refresh_token": j_r["refresh_token"], "client_id": "nkc_agy_app"},
        dpop_preuve=_preuve_dpop("POST", ISS + "/oauth/token", cle, iat=h()),
        methode="POST",
        url=ISS + "/oauth/token",
    )
    assert st_exp == 400 and err_exp["error"] == "invalid_grant"

# -*- coding: utf-8 -*-
"""NR 21/11 — S1 sur le chemin REEL du hub (Streamable HTTP /mcp, lot JSON) et audit WARNING /oauth/authorize."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.testclient import TestClient

_RACINE = Path(__file__).resolve().parents[2]
for _p in (_RACINE, _RACINE / "app", _RACINE / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

ISS = "http://127.0.0.1:8766"
RES = ISS + "/mcp"
REDIR = "http://127.0.0.1:43210/callback"
VERIF = "v" * 64
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()
STATE = "etat-confidentiel-ne-doit-pas-fuiter"


@pytest.fixture()
def env_hub(tmp_path, monkeypatch):
    """Monte la VRAIE application Starlette du hub (`_build_app`), isolee en `tmp_path`."""
    import app.forge_oauth_clients as oc
    import app.forge_oauth_http as oh
    import app.forge_signature_hub as sig_hub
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

    coffre: dict[str, str] = {}
    sig = sig_hub.obtenir_signataire(nom_cle="test-s1-reel", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    monkeypatch.setattr(sig_hub, "obtenir_signataire", lambda **_kw: sig)

    alertes: list[tuple[str, str, str, str]] = []
    monkeypatch.setattr(oc, "_emettre_alerte", lambda s, g, d, e: alertes.append((s, g, d, e)) or "ok")

    ordres_deposes: list[dict] = []
    monkeypatch.setattr(
        ordres, "deposer",
        lambda genre, demandeur, resume, a_valider=True, cible="": ordres_deposes.append(
            {"genre": genre, "demandeur": demandeur, "resume": resume, "a_valider": a_valider, "cible": cible}
        ) or "ord-test",
    )

    app_starlette = asyncio.run(hub._build_app())
    tc = TestClient(app_starlette, follow_redirects=False)
    return tc, hub, oh, oc, tmp_path, alertes, ordres_deposes


def _obtenir_jeton_oauth(tc: TestClient, oh, nom_client: str = "antigravity-cli", accord: bool = True):
    reg = tc.post("/oauth/register", json={"redirect_uris": [REDIR], "client_name": nom_client})
    assert reg.status_code == 201
    cid = reg.json()["client_id"]
    r_auth = tc.get("/oauth/authorize", params={
        "response_type": "code",
        "client_id": cid,
        "redirect_uri": REDIR,
        "code_challenge": DEFI,
        "code_challenge_method": "S256",
        "resource": RES,
        "scope": "mcp:hub",
        "state": STATE,
    })
    assert r_auth.status_code == 200
    ident = oh.demandes_en_attente()[-1]
    identite = "OAUTH_" + cid[:40]
    url = oh.decider(ident, accord=accord, identite=identite, ring=3)
    if not accord:
        return cid, identite, None, url
    r_etat = tc.get("/oauth/authorize/etat", params={"demande": ident})
    assert r_etat.status_code == 302
    code = parse_qs(urlsplit(r_etat.headers["location"]).query)["code"][0]
    r_tok = tc.post("/oauth/token", data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR,
        "client_id": cid,
        "code_verifier": VERIF,
        "resource": RES,
    })
    assert r_tok.status_code == 200
    return cid, identite, r_tok.json(), code


def test_authorize_et_consentement_visibles_en_warning_sans_secret(env_hub, caplog):
    tc, _, oh, _, _, _, ordres_deposes = env_hub
    caplog.set_level(logging.WARNING)
    _, identite, jetons, code = _obtenir_jeton_oauth(tc, oh, nom_client="AGY Desktop", accord=True)
    assert jetons is not None and len(ordres_deposes) == 1

    msgs = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING and "[oauth]" in r.getMessage()]
    assert any("OUVERTE" in m and "AGY Desktop" in m and f"state_len={len(STATE)}" in m for m in msgs), msgs
    assert any("ACCORDEE" in m and identite in m for m in msgs), msgs

    caplog.clear()
    _obtenir_jeton_oauth(tc, oh, nom_client="AGY Refus", accord=False)
    msgs_refus = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING and "[oauth]" in r.getMessage()]
    assert any("OUVERTE" in m and "AGY Refus" in m for m in msgs_refus), msgs_refus
    assert any("REFUSEE" in m for m in msgs_refus), msgs_refus

    corpus = "\n".join(msgs + msgs_refus)
    for secret in (STATE, DEFI, code, jetons["access_token"], jetons["refresh_token"]):
        assert secret not in corpus


def test_initialize_streamable_http_lie_surface_et_bloque_autre_surface(env_hub):
    tc, _, oh, oc, tmp_path, alertes, _ = env_hub
    _, identite, jetons, _ = _obtenir_jeton_oauth(tc, oh, nom_client="antigravity-cli", accord=True)
    tok = jetons["access_token"]
    headers = {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "antigravity-cli", "version": "1.0"},
        },
    }
    r1 = tc.post("/mcp", json=init_body, headers=headers)
    assert r1.status_code == 200, r1.text
    assert r1.headers.get("mcp-session-id")

    fichier_s1 = tmp_path / "sandbox" / "oauth_clients" / "identites_surfaces.json"
    assert fichier_s1.is_file()
    liens = json.loads(fichier_s1.read_text(encoding="utf-8"))
    assert liens[identite.upper()]["_client_info"] == "antigravity-cli"

    # Meme identite + meme clientInfo.name -> 200
    r2 = tc.post("/mcp", json=init_body, headers={**headers, "Mcp-Session-Id": r1.headers["mcp-session-id"]})
    assert r2.status_code == 200
    assert alertes == []

    # Meme identite + autre clientInfo.name -> 401 + alerte owner sans fuite de jeton
    autre_body = {
        **init_body,
        "id": 2,
        "params": {**init_body["params"], "clientInfo": {"name": "Antigravity Desktop", "version": "2.0"}},
    }
    r3 = tc.post("/mcp", json=autre_body, headers=headers)
    assert r3.status_code == 401
    assert r3.json()["error"]["code"] == -32001
    assert len(alertes) == 1
    sujet, gravite, detail, _ = alertes[0]
    assert sujet == "oauth:identite_deux_surfaces:" + identite.upper()
    assert gravite == "high"
    assert tok not in detail and tok not in r3.text and tok not in fichier_s1.read_text(encoding="utf-8")


def test_initialize_lot_json_streamable_http_lie_et_bloque(env_hub, monkeypatch):
    tc, hub, oh, _, tmp_path, alertes, _ = env_hub
    monkeypatch.setattr(hub, "HUB_TOKEN", "test-hub-master-token")
    _, identite, jetons, _ = _obtenir_jeton_oauth(tc, oh, nom_client="agy-batch", accord=True)
    tok = jetons["access_token"]
    headers = {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    lot = [
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "agy-batch", "version": "1.0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
    ]
    r1 = tc.post("/mcp", json=lot, headers=headers)
    assert r1.status_code == 200, r1.text
    assert r1.headers.get("mcp-session-id")
    rep = r1.json()
    assert isinstance(rep, list) and len(rep) == 1 and rep[0]["id"] == 10

    fichier_s1 = tmp_path / "sandbox" / "oauth_clients" / "identites_surfaces.json"
    liens = json.loads(fichier_s1.read_text(encoding="utf-8"))
    assert liens[identite.upper()]["_client_info"] == "agy-batch"

    lot_autre = [
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "Autre Surface", "version": "1.0"},
            },
        }
    ]
    r2 = tc.post("/mcp", json=lot_autre, headers=headers)
    assert r2.status_code == 401
    assert len(alertes) == 1
    assert tok not in repr(alertes) and tok not in r2.text

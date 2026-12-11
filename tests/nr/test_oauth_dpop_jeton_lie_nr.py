"""NR S2 (21/11) — jetons OAuth lies a la surface (DPoP, RFC 9449) + refresh lie pour clients publics.

Couvre :
  - RFC 9449 §4.2-4.3 : preuve dpop+jwt, alg ES256, jwk publique seule, jti/htm/htu normalisee/iat ;
  - RFC 9449 §11.1    : anti-rejeu jti sur la fenetre (cache borne en temps et taille) ;
  - RFC 9449 §5-6     : /oauth/token -> token_type=DPoP, cnf.jkt RFC 7638, refresh lie (public = invalid_grant) ;
  - RFC 9449 §7.1     : /mcp Authorization: DPoP + ath, Bearer refuse pour jeton lie, WWW-Authenticate: DPoP ;
  - Mode observation  : jeton non lie accepte et journalise `[dpop] jeton non lie client=<nom>` ;
  - Bascule client    : `exiger_dpop` refuse le jeton non lie pour ce client seul (aucune bascule globale) ;
  - RFC 9449 §8-9     : nonce serveur (`DPoP-Nonce`, `use_dpop_nonce`) activable, non obligatoire par defaut ;
  - RFC 9700 / 8707 / 8414 : rotation + famille revoquee, PKCE S256, redirect exact, audience, metadonnees.
  - S2 x S3 (rebase sur alpha) : duree absolue de famille ET refresh lie DPoP tiennent ensemble.

Cles ephemeres uniquement : aucune valeur de jeton ni cle privee ecrite en clair.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app import forge_dpop as D
from app import forge_oauth_clients as C
from app import forge_oauth_http as H
from app import forge_oauth_route as R
from app import forge_signature_hub as S

RES = "http://127.0.0.1:8766/mcp"
AUTRE_RES = "http://127.0.0.1:9200/mcp"
ISS = "http://127.0.0.1:8766"
REDIR = "http://127.0.0.1:41234/callback"
VERIF = "v" * 50
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()


class Horloge:
    def __init__(self, t: float | None = None):
        self.t = float(int(time.time())) if t is None else float(t)

    def __call__(self) -> float:
        return self.t


@pytest.fixture(autouse=True)
def _propre(monkeypatch):
    D._jti_vus.clear()
    monkeypatch.setenv("NOKIDO_OAUTH_CLIENTS", "1")
    yield
    D._jti_vus.clear()


def _signataire():
    coffre = {}
    return S.obtenir_signataire(nom_cle="test-dpop", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


def _preuve_brute(entete: dict, charge: dict, cle=None) -> str:
    cle = cle or ec.generate_private_key(ec.SECP256R1())
    corps = "%s.%s" % (
        D.b64u(json.dumps(entete, separators=(",", ":")).encode()),
        D.b64u(json.dumps(charge, separators=(",", ":")).encode()),
    )
    sig = D._der_vers_jws(cle.sign(corps.encode("ascii"), ec.ECDSA(hashes.SHA256())))
    return "%s.%s" % (corps, D.b64u(sig))


def _preuve(methode: str, uri: str, cle, jeton: str | None = None,
            iat: float | None = None, nonce: str | None = None,
            jti: str | None = None) -> str:
    entete = {"typ": "dpop+jwt", "alg": "ES256", "jwk": D.jwk_public(cle)}
    charge = {
        "jti": jti or secrets.token_urlsafe(12),
        "htm": methode.upper(),
        "htu": uri.split("#", 1)[0].split("?", 1)[0],
        "iat": int(time.time() if iat is None else iat),
    }
    if jeton is not None:
        charge["ath"] = D.hacher_jeton(jeton)
    if nonce is not None:
        charge["nonce"] = nonce
    return _preuve_brute(entete, charge, cle=cle)


def _construire_pile(tmp_path, horloge=None, use_dpop_nonce=False):
    h = horloge or Horloge()
    sig = _signataire()
    autorite = C.AutoriteClientsHub(
        tmp_path, sig, RES, ISS, horloge=h,
        ressources_annexes={AUTRE_RES: {"autre:outil"}},
        use_dpop_nonce=use_dpop_nonce,
    )

    async def _delegue(request):
        return JSONResponse({"delegue": "rfc8693"})

    async def _mcp_post(request: Request):
        auth = request.headers.get("Authorization", "")
        if not auth.lower().startswith("bearer "):
            return JSONResponse({"error": "Unauthorized"}, status_code=401,
                                headers=H.entetes_defi_401(ISS, bool(auth)))
        jeton = auth.split(" ", 1)[1].strip()
        # Simule le hub qui appelle verifier_jeton_client plus d'une fois dans une requete
        c1, m1 = H.verifier_jeton_client(jeton)
        c2, m2 = H.verifier_jeton_client(jeton)
        if c1 is None or c2 is None:
            return JSONResponse({"error": "Unauthorized", "motif": m1 or m2}, status_code=401,
                                headers=H.entetes_defi_401(ISS, True))
        return JSONResponse({"ok": True, "sub": c1["sub"], "cnf": c1.get("cnf")})

    routes = H.routes(lambda: autorite, ISS, delegue_jeton=_delegue) + [
        Route("/mcp", _mcp_post, methods=["POST"]),
    ]
    app = R.ObservationASGI(Starlette(routes=routes), ring_de=lambda _scope: 3)
    tc = TestClient(app, base_url=ISS, follow_redirects=False)
    return tc, autorite, h, tmp_path


def _inscrire_et_autoriser(tc, nom="VS Code", resource=RES):
    r = tc.post("/oauth/register", json={"redirect_uris": [REDIR], "client_name": nom})
    assert r.status_code == 201
    cid = r.json()["client_id"]
    ra = tc.get("/oauth/authorize", params={
        "response_type": "code", "client_id": cid, "redirect_uri": REDIR,
        "code_challenge": DEFI, "code_challenge_method": "S256",
        "resource": resource, "state": "s1",
    })
    assert ra.status_code == 200
    ident = H.demandes_en_attente()[-1]
    H.decider(ident, accord=True, identite="OAUTH_" + cid[:12], ring=3)
    ret = tc.get("/oauth/authorize/etat", params={"demande": ident})
    q = parse_qs(urlsplit(ret.headers["location"]).query)
    return cid, q["code"][0]


def _echanger_code(tc, cid, code, cle=None, dpop_header=None, nonce=None, horloge=None):
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR,
        "client_id": cid,
        "code_verifier": VERIF,
        "resource": RES,
    }
    headers = {}
    if dpop_header is not None:
        headers["DPoP"] = dpop_header
    elif cle is not None:
        iat = horloge.t if horloge is not None else None
        headers["DPoP"] = _preuve("POST", ISS + "/oauth/token", cle, iat=iat, nonce=nonce)
    return tc.post("/oauth/token", data=data, headers=headers)


# ── RFC 9449 §4.2-4.3 : format et verification de la preuve ──────────────────────────────────────────────────

def test_rfc9449_4_2_preuve_typ_alg_et_jwk_publique_seule(tmp_path):
    h = Horloge()
    tc, autorite, _, _ = _construire_pile(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())
    jwk_pub = D.jwk_public(cle)
    base_charge = {"jti": "j1", "htm": "POST", "htu": ISS + "/oauth/token", "iat": int(h.t)}

    # typ invalide
    cid, code = _inscrire_et_autoriser(tc)
    bad_typ = _preuve_brute({"typ": "JWT", "alg": "ES256", "jwk": jwk_pub}, base_charge, cle=cle)
    r = _echanger_code(tc, cid, code, dpop_header=bad_typ)
    assert r.status_code == 400 and r.json()["error"] == "invalid_dpop_proof"

    # alg interdit / non supporte (none, MAC, RS256, ES384)
    for alg in ("none", "HS256", "HS384", "HS512", "RS256", "ES384"):
        bad_alg = _preuve_brute({"typ": "dpop+jwt", "alg": alg, "jwk": jwk_pub},
                                dict(base_charge, jti="j-alg-" + alg), cle=cle)
        r = _echanger_code(tc, cid, code, dpop_header=bad_alg)
        assert r.status_code == 400 and r.json()["error"] == "invalid_dpop_proof", alg

    # jwk contenant une partie privee (d, k, p)
    for priv in ("d", "k", "p"):
        jwk_priv = dict(jwk_pub, **{priv: "valeur-privee"})
        bad_priv = _preuve_brute({"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk_priv},
                                 dict(base_charge, jti="j-priv-" + priv), cle=cle)
        r = _echanger_code(tc, cid, code, dpop_header=bad_priv)
        assert r.status_code == 400 and r.json()["error"] == "invalid_dpop_proof", priv

    # jwk non EC P-256 (ex: crv=P-384 ou kty=RSA avec coordonnees factices)
    bad_crv = _preuve_brute({"typ": "dpop+jwt", "alg": "ES256", "jwk": dict(jwk_pub, crv="P-384")},
                            dict(base_charge, jti="j-crv"), cle=cle)
    r = _echanger_code(tc, cid, code, dpop_header=bad_crv)
    assert r.status_code == 400 and r.json()["error"] == "invalid_dpop_proof"

    # signature alteree
    bon = _preuve("POST", ISS + "/oauth/token", cle, iat=h.t)
    tete, corps, sig = bon.split(".")
    sig_alt = D.b64u(bytes([D.b64u_decode(sig)[0] ^ 0xFF]) + D.b64u_decode(sig)[1:])
    r = _echanger_code(tc, cid, code, dpop_header="%s.%s.%s" % (tete, corps, sig_alt))
    assert r.status_code == 400 and r.json()["error"] == "invalid_dpop_proof"


def test_rfc9449_4_3_claims_htm_htu_normalisee_et_iat_fenetre(tmp_path):
    h = Horloge()
    tc, _, _, _ = _construire_pile(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())
    jwk_pub = D.jwk_public(cle)
    cid, code = _inscrire_et_autoriser(tc)

    # Champs requis manquants
    for absent in ("jti", "htm", "htu", "iat"):
        ch = {"jti": "j-manq-" + absent, "htm": "POST", "htu": ISS + "/oauth/token", "iat": int(h.t)}
        del ch[absent]
        p = _preuve_brute({"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk_pub}, ch, cle=cle)
        r = _echanger_code(tc, cid, code, dpop_header=p)
        assert r.status_code == 400 and r.json()["error"] == "invalid_dpop_proof", absent

    # jti vide ou non-chaine
    for jti_bad in ("", ["liste"]):
        ch = {"jti": jti_bad, "htm": "POST", "htu": ISS + "/oauth/token", "iat": int(h.t)}
        p = _preuve_brute({"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk_pub}, ch, cle=cle)
        r = _echanger_code(tc, cid, code, dpop_header=p)
        assert r.status_code == 400 and r.json()["error"] == "invalid_dpop_proof"

    # Mauvaise methode htm
    p_get = _preuve("GET", ISS + "/oauth/token", cle, iat=h.t)
    assert _echanger_code(tc, cid, code, dpop_header=p_get).status_code == 400

    # htu portant query ou fragment -> refuse
    for htu_bad in (ISS + "/oauth/token?a=1", ISS + "/oauth/token#frag", ISS + "/autre"):
        ch = {"jti": secrets.token_urlsafe(8), "htm": "POST", "htu": htu_bad, "iat": int(h.t)}
        p = _preuve_brute({"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk_pub}, ch, cle=cle)
        assert _echanger_code(tc, cid, code, dpop_header=p).status_code == 400, htu_bad

    # iat hors fenetre (passee et future)
    for delta in (-400, 400):
        p_iat = _preuve("POST", ISS + "/oauth/token", cle, iat=h.t + delta)
        assert _echanger_code(tc, cid, code, dpop_header=p_iat).status_code == 400

    # Plusieurs en-tetes DPoP -> refuse
    p1 = _preuve("POST", ISS + "/oauth/token", cle, iat=h.t)
    p2 = _preuve("POST", ISS + "/oauth/token", cle, iat=h.t)
    r_multi = tc.post("/oauth/token", data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": REDIR,
        "client_id": cid, "code_verifier": VERIF, "resource": RES,
    }, headers=[("DPoP", p1), ("DPoP", p2)])
    assert r_multi.status_code == 400 and r_multi.json()["error"] == "invalid_dpop_proof"

    # htu normalisee (scheme en majuscules, query sur la requete HTTP ignoree) -> acceptee
    ch_norm = {"jti": secrets.token_urlsafe(8), "htm": "POST", "htu": "HTTP://127.0.0.1:8766/oauth/token", "iat": int(h.t)}
    p_norm = _preuve_brute({"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk_pub}, ch_norm, cle=cle)
    r_ok = tc.post("/oauth/token?ignored=1", data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": REDIR,
        "client_id": cid, "code_verifier": VERIF, "resource": RES,
    }, headers={"DPoP": p_norm})
    assert r_ok.status_code == 200 and r_ok.json()["token_type"] == "DPoP"


# ── RFC 9449 §11.1 : anti-rejeu jti borne ─────────────────────────────────────────────────────────────────────

def test_rfc9449_11_1_jti_usage_unique_et_cache_borne(tmp_path):
    h = Horloge()
    tc, _, _, _ = _construire_pile(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())
    cid, code = _inscrire_et_autoriser(tc)
    preuve = _preuve("POST", ISS + "/oauth/token", cle, iat=h.t, jti="jti-unique-1")
    r1 = _echanger_code(tc, cid, code, dpop_header=preuve)
    assert r1.status_code == 200

    # Rejeu du meme jti sur un second code -> refuse
    cid2, code2 = _inscrire_et_autoriser(tc)
    r2 = _echanger_code(tc, cid2, code2, dpop_header=preuve)
    assert r2.status_code == 400 and r2.json()["error"] == "invalid_dpop_proof"

    # Cache borne en memoire et en taille
    for i in range(D._MAX_JTI + 50):
        D._jti_vus[f"remplissage-{i}"] = h.t
    with D._verrou:
        D._oublier_vieux_jti(h.t)
    assert len(D._jti_vus) <= D._MAX_JTI
    with D._verrou:
        D._oublier_vieux_jti(h.t + D._FENETRE_IAT_S + 10)
    assert len(D._jti_vus) == 0


# ── RFC 9449 §5 / §6 : cnf.jkt + refresh lie pour clients publics ─────────────────────────────────────────────

def test_rfc9449_5_6_token_lie_cnf_jkt_et_refresh_lie_client_public(tmp_path):
    h = Horloge()
    tc, autorite, _, _ = _construire_pile(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())
    autre = ec.generate_private_key(ec.SECP256R1())
    jkt_attendu = D.thumbprint(D.jwk_public(cle))

    cid, code = _inscrire_et_autoriser(tc)
    r = _echanger_code(tc, cid, code, cle=cle, horloge=h)
    assert r.status_code == 200
    corps = r.json()
    assert corps["token_type"] == "DPoP"
    charge_b64 = corps["access_token"].split(".")[1]
    charge = json.loads(D.b64u_decode(charge_b64))
    assert charge["cnf"] == {"jkt": jkt_attendu}

    # Renouvellement SANS preuve DPoP -> invalid_grant
    r_sans = tc.post("/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": corps["refresh_token"], "client_id": cid,
    })
    assert r_sans.status_code == 400 and r_sans.json()["error"] == "invalid_grant"

    # Renouvellement avec une AUTRE cle -> invalid_grant
    p_autre = _preuve("POST", ISS + "/oauth/token", autre, iat=h.t)
    r_autre = tc.post("/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": corps["refresh_token"], "client_id": cid,
    }, headers={"DPoP": p_autre})
    assert r_autre.status_code == 400 and r_autre.json()["error"] == "invalid_grant"

    # Renouvellement avec LA MEME cle -> 200, token_type=DPoP, meme cnf.jkt
    p_meme = _preuve("POST", ISS + "/oauth/token", cle, iat=h.t)
    r_ok = tc.post("/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": corps["refresh_token"], "client_id": cid,
    }, headers={"DPoP": p_meme})
    assert r_ok.status_code == 200
    c2 = r_ok.json()
    assert c2["token_type"] == "DPoP" and c2["refresh_token"] != corps["refresh_token"]
    ch2 = json.loads(D.b64u_decode(c2["access_token"].split(".")[1]))
    assert ch2["cnf"] == {"jkt": jkt_attendu}


# ── RFC 9449 §7.1 : /mcp + refus copie / Bearer / rejeu ───────────────────────────────────────────────────────

def test_rfc9449_7_1_mcp_accepte_dpop_valide_refuse_copie_et_bearer(tmp_path):
    h = Horloge()
    tc, _, _, _ = _construire_pile(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())
    autre = ec.generate_private_key(ec.SECP256R1())

    cid, code = _inscrire_et_autoriser(tc)
    tok = _echanger_code(tc, cid, code, cle=cle, horloge=h).json()["access_token"]

    # 1. Presentation valide : Authorization: DPoP <tok> + DPoP: <preuve avec ath>
    p_ok = _preuve("POST", ISS + "/mcp", cle, jeton=tok, iat=h.t, jti="mcp-jti-1")
    r_ok = tc.post("/mcp", json={"jsonrpc": "2.0", "id": 1}, headers={
        "Authorization": "DPoP " + tok, "DPoP": p_ok,
    })
    assert r_ok.status_code == 200 and r_ok.json()["ok"] is True

    # 2. Rejeu du meme jti sur /mcp -> 401 + WWW-Authenticate: DPoP error="invalid_dpop_proof", algs="ES256"
    r_rejeu = tc.post("/mcp", json={"jsonrpc": "2.0", "id": 2}, headers={
        "Authorization": "DPoP " + tok, "DPoP": p_ok,
    })
    assert r_rejeu.status_code == 401
    www = r_rejeu.headers.get("www-authenticate", "")
    assert www.startswith("DPoP ") and 'error="invalid_dpop_proof"' in www and 'algs="ES256"' in www

    # 3. Jeton copie et presente en Bearer -> 401 + WWW-Authenticate: DPoP
    r_bearer = tc.post("/mcp", json={"jsonrpc": "2.0", "id": 3}, headers={
        "Authorization": "Bearer " + tok,
    })
    assert r_bearer.status_code == 401
    www_b = r_bearer.headers.get("www-authenticate", "")
    assert www_b.startswith("DPoP ") and 'error="invalid_dpop_proof"' in www_b and 'algs="ES256"' in www_b

    # 4. Jeton copie et presente en DPoP sans preuve -> 401
    r_sans = tc.post("/mcp", json={"jsonrpc": "2.0", "id": 4}, headers={
        "Authorization": "DPoP " + tok,
    })
    assert r_sans.status_code == 401 and 'error="invalid_dpop_proof"' in r_sans.headers.get("www-authenticate", "")

    # 5. Jeton copie et presente avec preuve d'une AUTRE cle -> 401
    p_autre = _preuve("POST", ISS + "/mcp", autre, jeton=tok, iat=h.t)
    r_autre = tc.post("/mcp", json={"jsonrpc": "2.0", "id": 5}, headers={
        "Authorization": "DPoP " + tok, "DPoP": p_autre,
    })
    assert r_autre.status_code == 401 and 'error="invalid_dpop_proof"' in r_autre.headers.get("www-authenticate", "")

    # 6. Preuve sans ath ou avec mauvais ath -> 401
    p_sans_ath = _preuve("POST", ISS + "/mcp", cle, jeton=None, iat=h.t)
    assert tc.post("/mcp", json={}, headers={"Authorization": "DPoP " + tok, "DPoP": p_sans_ath}).status_code == 401
    p_mauvais_ath = _preuve("POST", ISS + "/mcp", cle, jeton="autre-jeton", iat=h.t)
    assert tc.post("/mcp", json={}, headers={"Authorization": "DPoP " + tok, "DPoP": p_mauvais_ath}).status_code == 401


# ── Mode OBSERVATION + bascule par client exiger_dpop ─────────────────────────────────────────────────────────

def test_observation_jeton_non_lie_accepte_et_journalise(tmp_path, caplog):
    h = Horloge()
    tc, _, _, _ = _construire_pile(tmp_path, horloge=h)
    cid, code = _inscrire_et_autoriser(tc, nom="ClientObservation")
    r_tok = _echanger_code(tc, cid, code)
    assert r_tok.status_code == 200 and r_tok.json()["token_type"] == "Bearer"
    tok = r_tok.json()["access_token"]

    with caplog.at_level(logging.INFO, logger="Nokido.OAuthHttp"):
        r_mcp = tc.post("/mcp", json={"id": 1}, headers={"Authorization": "Bearer " + tok})
    assert r_mcp.status_code == 200
    assert "[dpop] jeton non lie client=ClientObservation" in caplog.text
    assert tok not in caplog.text


def test_bascule_client_exiger_dpop_refuse_jeton_non_lie(tmp_path):
    h = Horloge()
    tc, autorite, _, dossier = _construire_pile(tmp_path, horloge=h)
    cid_strict, code_s1 = _inscrire_et_autoriser(tc, nom="AgyStrict")
    cid_libre, code_l1 = _inscrire_et_autoriser(tc, nom="ClientLibre")

    # Emettre un jeton non lie AVANT la bascule pour verifier le refus cote /mcp apres bascule
    tok_non_lie = _echanger_code(tc, cid_strict, code_s1).json()["access_token"]
    tok_libre = _echanger_code(tc, cid_libre, code_l1).json()["access_token"]

    # L'owner pose exiger_dpop=True dans sandbox/oauth_clients/clients.json pour cid_strict uniquement
    clients_path = dossier / "clients.json"
    data = json.loads(clients_path.read_text(encoding="utf-8"))
    data[cid_strict]["exiger_dpop"] = True
    clients_path.write_text(json.dumps(data), encoding="utf-8")

    # Jeton non lie du client strict REFUSE sur /mcp ; l'autre client reste ACCEPTE (pas de bascule globale)
    assert tc.post("/mcp", json={}, headers={"Authorization": "Bearer " + tok_non_lie}).status_code == 401
    assert tc.post("/mcp", json={}, headers={"Authorization": "Bearer " + tok_libre}).status_code == 200

    # /oauth/token sans preuve DPoP refuse pour le client strict
    ra = tc.get("/oauth/authorize", params={
        "response_type": "code", "client_id": cid_strict, "redirect_uri": REDIR,
        "code_challenge": DEFI, "code_challenge_method": "S256", "resource": RES, "state": "s2",
    })
    assert ra.status_code == 200
    ident = H.demandes_en_attente()[-1]
    H.decider(ident, accord=True, identite="OAUTH_" + cid_strict[:12], ring=3)
    code_strict2 = parse_qs(urlsplit(tc.get("/oauth/authorize/etat", params={"demande": ident}).headers["location"]).query)["code"][0]

    r_sans = _echanger_code(tc, cid_strict, code_strict2)
    assert r_sans.status_code == 400 and r_sans.json()["error"] == "invalid_dpop_proof"

    # Avec preuve DPoP -> 200 et accepte sur /mcp
    cle = ec.generate_private_key(ec.SECP256R1())
    r_avec = _echanger_code(tc, cid_strict, code_strict2, cle=cle, horloge=h)
    assert r_avec.status_code == 200 and r_avec.json()["token_type"] == "DPoP"
    tok_lie = r_avec.json()["access_token"]
    p_mcp = _preuve("POST", ISS + "/mcp", cle, jeton=tok_lie, iat=h.t)
    assert tc.post("/mcp", json={}, headers={"Authorization": "DPoP " + tok_lie, "DPoP": p_mcp}).status_code == 200


# ── RFC 9449 §8 / §9 : nonce serveur activable ────────────────────────────────────────────────────────────────

def test_rfc9449_8_9_nonce_serveur_activable_non_obligatoire(tmp_path):
    h = Horloge()
    tc, _, _, _ = _construire_pile(tmp_path, horloge=h, use_dpop_nonce=True)
    cle = ec.generate_private_key(ec.SECP256R1())
    cid, code = _inscrire_et_autoriser(tc)

    # 1. /oauth/token sans nonce -> 400 use_dpop_nonce + en-tete DPoP-Nonce (code non brule)
    r_no_nonce = _echanger_code(tc, cid, code, cle=cle, horloge=h)
    assert r_no_nonce.status_code == 400 and r_no_nonce.json()["error"] == "use_dpop_nonce"
    nonce_tok = r_no_nonce.headers.get("dpop-nonce")
    assert nonce_tok

    # 2. Retry avec ce nonce -> 200 + token_type=DPoP
    r_tok = _echanger_code(tc, cid, code, cle=cle, nonce=nonce_tok, horloge=h)
    assert r_tok.status_code == 200 and r_tok.json()["token_type"] == "DPoP"
    tok = r_tok.json()["access_token"]

    # 3. /mcp sans nonce -> 401 use_dpop_nonce + DPoP-Nonce
    p_mcp_no_nonce = _preuve("POST", ISS + "/mcp", cle, jeton=tok, iat=h.t)
    r_mcp1 = tc.post("/mcp", json={}, headers={"Authorization": "DPoP " + tok, "DPoP": p_mcp_no_nonce})
    assert r_mcp1.status_code == 401
    assert 'error="use_dpop_nonce"' in r_mcp1.headers.get("www-authenticate", "")
    nonce_mcp = r_mcp1.headers.get("dpop-nonce")
    assert nonce_mcp

    # 4. Retry /mcp avec ce nonce -> 200
    p_mcp_ok = _preuve("POST", ISS + "/mcp", cle, jeton=tok, nonce=nonce_mcp, iat=h.t)
    r_mcp2 = tc.post("/mcp", json={}, headers={"Authorization": "DPoP " + tok, "DPoP": p_mcp_ok})
    assert r_mcp2.status_code == 200


# ── RFC 9700 / RFC 8707 / RFC 8414 : non-regression securite ──────────────────────────────────────────────────

def test_rfc9700_et_rfc8707_et_rfc8414_conformite_conservee(tmp_path):
    h = Horloge()
    tc, autorite, _, _ = _construire_pile(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())

    # RFC 8414 : metadonnees refletent exactement les algos verifies
    meta = tc.get("/.well-known/oauth-authorization-server").json()
    assert meta["dpop_signing_alg_values_supported"] == list(R.DPOP_ALGS_SUPPORTES) == ["ES256"]

    # RFC 9700 §2.1.1 / §4.1 : PKCE S256 obligatoire + redirect_uri exacte
    cid, code = _inscrire_et_autoriser(tc)
    assert tc.get("/oauth/authorize", params={
        "response_type": "code", "client_id": cid, "redirect_uri": REDIR,
        "code_challenge": DEFI, "code_challenge_method": "plain", "resource": RES,
    }).status_code == 302  # redirige avec error=invalid_request
    assert tc.get("/oauth/authorize", params={
        "response_type": "code", "client_id": cid, "redirect_uri": "https://evil.example/cb",
        "code_challenge": DEFI, "code_challenge_method": "S256", "resource": RES,
    }).status_code == 400  # jamais redirige

    # RFC 9700 §4.14.2 : rotation + detection de reutilisation meme avec DPoP lie
    c1 = _echanger_code(tc, cid, code, cle=cle, horloge=h).json()
    r2 = tc.post("/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": c1["refresh_token"], "client_id": cid,
    }, headers={"DPoP": _preuve("POST", ISS + "/oauth/token", cle, iat=h.t)})
    assert r2.status_code == 200
    c2 = r2.json()
    # Ancien refresh rejoue -> invalid_grant et toute la famille tombe
    r3 = tc.post("/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": c1["refresh_token"], "client_id": cid,
    }, headers={"DPoP": _preuve("POST", ISS + "/oauth/token", cle, iat=h.t)})
    assert r3.status_code == 400 and r3.json()["error"] == "invalid_grant"
    r4 = tc.post("/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": c2["refresh_token"], "client_id": cid,
    }, headers={"DPoP": _preuve("POST", ISS + "/oauth/token", cle, iat=h.t)})
    assert r4.status_code == 400 and r4.json()["error"] == "invalid_grant"

    # RFC 8707 : jeton lie pour AUTRE_RES refuse sur RES meme avec preuve DPoP valide
    cid_autre, code_autre = _inscrire_et_autoriser(tc, resource=AUTRE_RES)
    r_autre_tok = tc.post("/oauth/token", data={
        "grant_type": "authorization_code", "code": code_autre, "redirect_uri": REDIR,
        "client_id": cid_autre, "code_verifier": VERIF, "resource": AUTRE_RES,
    }, headers={"DPoP": _preuve("POST", ISS + "/oauth/token", cle, iat=h.t)})
    assert r_autre_tok.status_code == 200
    tok_autre = r_autre_tok.json()["access_token"]
    p_mcp = _preuve("POST", ISS + "/mcp", cle, jeton=tok_autre, iat=h.t)
    assert tc.post("/mcp", json={}, headers={"Authorization": "DPoP " + tok_autre, "DPoP": p_mcp}).status_code == 401


# ── S2 x S3 (rebase sur alpha) : duree absolue de famille + refresh lie DPoP ─────────────────────────────────

def test_s2_s3_famille_expiree_et_refresh_lie(tmp_path, monkeypatch):
    monkeypatch.setenv("NOKIDO_OAUTH_FAMILLE_MAX_S", "100")
    h = Horloge()
    tc, _, _, _ = _construire_pile(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())
    autre = ec.generate_private_key(ec.SECP256R1())
    jkt = D.thumbprint(D.jwk_public(cle))

    def _renouveler(refresh, cid, preuve_cle=None):
        entetes = {}
        if preuve_cle is not None:
            entetes["DPoP"] = _preuve("POST", ISS + "/oauth/token", preuve_cle, iat=h.t)
        return tc.post("/oauth/token", data={
            "grant_type": "refresh_token", "refresh_token": refresh, "client_id": cid,
        }, headers=entetes)

    cid, code = _inscrire_et_autoriser(tc)
    c1 = _echanger_code(tc, cid, code, cle=cle, horloge=h).json()
    assert c1["token_type"] == "DPoP"

    # Famille VALIDE (50 s < 100 s) : refresh lie sans preuve ou avec une autre cle -> refuse (S2 tient)
    h.t += 50
    r_sans = _renouveler(c1["refresh_token"], cid)
    assert r_sans.status_code == 400 and r_sans.json()["error"] == "invalid_grant"
    r_autre = _renouveler(c1["refresh_token"], cid, preuve_cle=autre)
    assert r_autre.status_code == 400 and r_autre.json()["error"] == "invalid_grant"

    # Famille VALIDE + preuve VALIDE de la bonne cle -> accepte, reste lie
    r_ok = _renouveler(c1["refresh_token"], cid, preuve_cle=cle)
    assert r_ok.status_code == 200
    c2 = r_ok.json()
    assert c2["token_type"] == "DPoP"
    assert json.loads(D.b64u_decode(c2["access_token"].split(".")[1]))["cnf"] == {"jkt": jkt}

    # Famille EXPIREE (150 s > 100 s) : meme avec preuve VALIDE de la bonne cle -> refuse (S3 tient)
    h.t += 100
    r_exp = _renouveler(c2["refresh_token"], cid, preuve_cle=cle)
    assert r_exp.status_code == 400 and r_exp.json()["error"] == "invalid_grant"
    assert "re-autorisation" in r_exp.json().get("error_description", "")
    # ... et la famille reste close (sans preuve non plus)
    r_exp_sans = _renouveler(c2["refresh_token"], cid)
    assert r_exp_sans.status_code == 400 and r_exp_sans.json()["error"] == "invalid_grant"


def test_s2_s3_naissance_et_liaison_survivent_au_redemarrage(tmp_path, monkeypatch):
    """La naissance de famille (epoch float, sans fuseau) et le jkt du refresh lie sont relus a l'identique par une
    nouvelle autorite sur le meme dossier : ni remise a zero de la duree absolue, ni perte de la liaison DPoP."""
    monkeypatch.setenv("NOKIDO_OAUTH_FAMILLE_MAX_S", "100")
    h = Horloge()
    tc, a1, _, _ = _construire_pile(tmp_path, horloge=h)
    cle = ec.generate_private_key(ec.SECP256R1())
    autre = ec.generate_private_key(ec.SECP256R1())
    cid, code = _inscrire_et_autoriser(tc)
    c1 = _echanger_code(tc, cid, code, cle=cle, horloge=h).json()
    fam = next(iter(a1._familles_nees))
    nee = a1._familles_nees[fam]
    assert isinstance(nee, float)

    a2 = C.AutoriteClientsHub(tmp_path, _signataire(), RES, ISS, horloge=h,
                              ressources_annexes={AUTRE_RES: {"autre:outil"}})
    assert a2._familles_nees[fam] == nee and isinstance(a2._familles_nees[fam], float)
    url = ISS + "/oauth/token"

    def _renouveler(autorite, refresh, preuve_cle=None):
        preuve = _preuve("POST", url, preuve_cle, iat=h.t) if preuve_cle is not None else None
        return autorite.jeton({"grant_type": "refresh_token", "refresh_token": refresh, "client_id": cid},
                              dpop_preuve=preuve, methode="POST", url=url)

    h.t += 50
    # Liaison relue : sans preuve ou avec une autre cle -> refuse
    assert _renouveler(a2, c1["refresh_token"])[1]["error"] == "invalid_grant"
    assert _renouveler(a2, c1["refresh_token"], preuve_cle=autre)[1]["error"] == "invalid_grant"
    st, c2 = _renouveler(a2, c1["refresh_token"], preuve_cle=cle)
    assert st == 200 and c2["token_type"] == "DPoP"

    # Naissance relue (non re-datee au redemarrage) : 150 s apres le consentement -> famille expiree
    a3 = C.AutoriteClientsHub(tmp_path, _signataire(), RES, ISS, horloge=h,
                              ressources_annexes={AUTRE_RES: {"autre:outil"}})
    assert a3._familles_nees[fam] == nee
    h.t += 100
    st, corps = _renouveler(a3, c2["refresh_token"], preuve_cle=cle)
    assert st == 400 and corps["error"] == "invalid_grant"

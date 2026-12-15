"""NR IDN-PAGE-001 a IDN-PAGE-008 : lot A de la page locale « Clients OAuth » (logique + routes + garde).

Couvre les exigences §3 bis de docs/gouvernance/MATRICE_CONFORMITE_IDENTITE_2026-12-13.md sur le CHEMIN REEL :
  - AutoriteClientsHub (dossier tmp_path, horloge injectee, signataire ES256) ;
  - routes Starlette reelles (`forge_oauth_http.routes` + `routes_admin_clients`) via TestClient ;
  - consentement tray reel (`forge_ordres_bureau`) ;
  - ecriture `ring` + `write_paths` via `forge_ring_admin` (copie tmp_path) et lecture `forge_mcp_security` ;
  - garde `forge_hub_gate._check_portee` pour les outils autorises.
Aucun fichier reel (`sandbox/oauth_clients/`, `config/agent_identities.json`, `logs/`) n'est lu ni modifie.
"""
from __future__ import annotations

import ast
import asyncio
import base64
import hashlib
import json
import sys
import types
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.testclient import TestClient

from app import forge_hub_gate as G
from app import forge_mcp_security as SEC
from app import forge_oauth_clients as C
from app import forge_oauth_http as H
from app import forge_ordres_bureau as OB
from app import forge_ring_admin as RA
from app import forge_signature_hub as S

RES = "http://127.0.0.1:8766/mcp"
ISS = "http://127.0.0.1:8766"
VERIF = "v" * 52
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()
REDIR = "http://127.0.0.1:42111/callback"
HUB_SRC = (Path(__file__).resolve().parents[2] / "tools" / "nokido_hub.py").read_text(encoding="utf-8")


class Horloge:
    def __init__(self, debut: float = 1_800_000_000.0):
        self.t = debut

    def __call__(self) -> float:
        return self.t


async def _delegue_factice(request):
    return JSONResponse({"delegue": "rfc8693"})


def _extraire_fonction_hub(nom: str, globales: dict):
    noeud = next(
        n for n in ast.walk(ast.parse(HUB_SRC))
        if isinstance(n, ast.FunctionDef) and n.name == nom
    )
    mod = compile(ast.Module(body=[noeud], type_ignores=[]), "nokido_hub.py", "exec")
    code = next(c for c in mod.co_consts if isinstance(c, types.CodeType) and c.co_name == nom)
    globales.setdefault("__builtins__", __builtins__)
    return types.FunctionType(code, globales, nom)


@pytest.fixture
def env(tmp_path, monkeypatch):
    # Isoler entierement les etats sur disque dans tmp_path
    oauth_dir = tmp_path / "oauth_clients"
    ids_file = tmp_path / "agent_identities.json"
    ids_file.write_text(json.dumps({"version": 1, "agents": {"CLAUDE": {"ring": 1}}}), encoding="utf-8")
    audit_ring = tmp_path / "ring_admin_audit.log"

    monkeypatch.setattr(RA, "_STORE", ids_file)
    monkeypatch.setattr(RA, "_AUDIT", audit_ring)
    monkeypatch.setattr(SEC, "_IDENTITIES_FILE", ids_file)
    monkeypatch.setitem(SEC._WPATHS_CACHE, "mtime", 0.0)
    monkeypatch.setitem(SEC._WPATHS_CACHE, "paths", {})
    monkeypatch.setattr(OB, "JOURNAL", tmp_path / "ordres_bureau.jsonl")
    monkeypatch.setattr(OB, "COMMANDES", tmp_path / "commandes_owner.jsonl")
    monkeypatch.setattr(OB, "_notifier_demandeur", lambda *_a, **_k: None)

    # Purger la file en memoire d'ordres_bureau entre tests
    with OB._VERROU:
        OB._ORDRES.clear()
        OB._A_DECIDER.clear()
        OB._EMPREINTES_ORDRES.clear()
    H._ADMIN_ORDRES_ETAT.clear()
    C.OUTILS_OAUTH_REQUETE.set(None)

    horloge = Horloge()
    coffre = {}
    sig = S.obtenir_signataire(nom_cle="test-page-oauth", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    autorite = C.AutoriteClientsHub(oauth_dir, sig, RES, ISS, horloge=horloge)
    monkeypatch.setenv("NOKIDO_OAUTH_CLIENTS", "1")

    etat_prop = {"autorise": True}
    routes = (
        H.routes(lambda: autorite, ISS, delegue_jeton=_delegue_factice)
        + H.routes_admin_clients(
            lambda: autorite,
            lambda _req: etat_prop["autorise"],
            ordres_bureau=OB,
            ring_admin=RA,
            emetteur=ISS,
        )
    )
    app = Starlette(routes=routes)
    # Lot C A2 : « testclient » n'est plus un hote loopback admis ; le NR se presente depuis 127.0.0.1.
    tc = TestClient(app, follow_redirects=False, client=("127.0.0.1", 50000))
    return {
        "tc": tc,
        "autorite": autorite,
        "horloge": horloge,
        "oauth_dir": oauth_dir,
        "ids_file": ids_file,
        "audit_ring": audit_ring,
        "etat_prop": etat_prop,
    }


def _approuver_au_tray(ordre_id: str, oui: bool = True):
    pris = OB.prendre("TRAY")
    assert pris["etat"] == OB.ORDRE
    assert pris["ordre"]["id"] == ordre_id
    return OB.decider("TRAY", ordre_id, oui)


def _inscrire_via_page(env, client_id="nkc_codex_cli_oauth_page1", perimetre=None, extra_meta=None):
    tc = env["tc"]
    meta = {
        "client_id": client_id,
        "client_name": "Codex Page",
        "redirect_uris": [REDIR],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
    }
    if extra_meta:
        meta.update(extra_meta)
    corps = {
        "meta": meta,
        "perimetre": perimetre if perimetre is not None else {
            "ring": 2,
            "outils": ["rag", "read"],
            "write_paths": ["sandbox/"],
            "expire_le": None,
        },
    }
    r = tc.post("/admin/clients/inscrire", json=corps)
    assert r.status_code == 202
    oid = r.json()["ordre_id"]
    dec = _approuver_au_tray(oid, True)
    assert dec["etat"] == "DECIDE" and dec["retour"]["ok"] is True
    return oid


def _obtenir_jetons(tc, client_id, scope=None):
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIR,
        "code_challenge": DEFI,
        "code_challenge_method": "S256",
        "resource": RES,
        "state": "st1",
    }
    if scope is not None:
        params["scope"] = scope
    r = tc.get("/oauth/authorize", params=params)
    assert r.status_code == 200
    did = H.demandes_en_attente()[-1]
    H.decider(did, accord=True, identite="OAUTH_" + client_id, ring=2)
    r_etat = tc.get("/oauth/authorize/etat", params={"demande": did})
    assert r_etat.status_code == 302
    code = parse_qs(urlsplit(r_etat.headers["location"]).query)["code"][0]
    t = tc.post("/oauth/token", data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR,
        "client_id": client_id,
        "code_verifier": VERIF,
        "resource": RES,
    })
    return t


# ── IDN-PAGE-001 : owner seul en local (403 hors owner/loopback/origine) ──────────────────────────────────

def test_idn_page_001_routes_montees_et_garde_hub():
    import ast

    tree = ast.parse(HUB_SRC)
    has_routes_call = any(   # appel nu ou par attribut (le hub appelle `_oh.routes_admin_clients(...)`)
        isinstance(n, ast.Call) and (
            (isinstance(n.func, ast.Name) and n.func.id == "routes_admin_clients")
            or (isinstance(n.func, ast.Attribute) and n.func.attr == "routes_admin_clients"))
        for n in ast.walk(tree)
    )
    has_garde_def = any(
        isinstance(n, ast.FunctionDef) and n.name == "_appelant_loopback_du_proprietaire"
        for n in ast.walk(tree)
    )
    assert has_routes_call
    assert has_garde_def
    # Verifier la vraie logique de `_appelant_loopback_du_proprietaire` extraite du hub
    conn = types.SimpleNamespace(
        laddr=types.SimpleNamespace(port=55555),
        raddr=types.SimpleNamespace(port=8766),
        pid=4242,
    )
    fake_ps_sbx = types.SimpleNamespace(
        net_connections=lambda _kind: [conn],
        Process=lambda _pid: types.SimpleNamespace(username=lambda: "DESKTOP\\LaForgeSbxExec"),
    )
    fake_ps_owner = types.SimpleNamespace(
        net_connections=lambda _kind: [conn],
        Process=lambda _pid: types.SimpleNamespace(username=lambda: "DESKTOP\\Owner"),
    )
    logger_f = types.SimpleNamespace(warning=lambda *a, **k: None)
    fn_sbx = _extraire_fonction_hub(
        "_appelant_loopback_du_proprietaire",
        {"_comptes_loopback_autorises": lambda: frozenset({"desktop\\owner"}), "logger": logger_f},
    )
    req_loop = Request({
        "type": "http", "method": "GET", "path": "/admin/clients", "headers": [],
        "client": ("127.0.0.1", 55555), "server": ("127.0.0.1", 8766),
    })
    sys_ps_orig = sys.modules.get("psutil")
    try:
        sys.modules["psutil"] = fake_ps_sbx
        assert fn_sbx(req_loop) is False
        sys.modules["psutil"] = fake_ps_owner
        assert fn_sbx(req_loop) is True
    finally:
        if sys_ps_orig is not None:
            sys.modules["psutil"] = sys_ps_orig
        else:
            sys.modules.pop("psutil", None)


def test_idn_page_001_refus_403_sandbox_origine_etrangere_hors_loopback(env):
    tc = env["tc"]
    # Positif : owner en local sans origine etrangere
    r_ok = tc.get("/admin/clients")
    assert r_ok.status_code == 200 and r_ok.json()["ok"] is True

    # Negatif 1 : compte de bac (_appelant_loopback_du_proprietaire == False) -> 403 GET et POST
    env["etat_prop"]["autorise"] = False
    assert tc.get("/admin/clients").status_code == 403
    assert tc.post("/admin/clients/inscrire", json={"client_id": "nkc_a_b_oauth_c",
                                                    "redirect_uris": [REDIR]}).status_code == 403
    assert tc.post("/admin/clients/modifier", json={"client_id": "nkc_a_b_oauth_c",
                                                    "ring": 2}).status_code == 403
    assert tc.post("/admin/clients/revoquer", json={"client_id": "nkc_a_b_oauth_c"}).status_code == 403

    # Negatif 2 : origine etrangere -> 403 GET et POST meme si owner local
    env["etat_prop"]["autorise"] = True
    assert tc.get("/admin/clients", headers={"Origin": "https://evil.example"}).status_code == 403
    assert tc.post(
        "/admin/clients/inscrire",
        headers={"Origin": "https://evil.example"},
        json={"client_id": "nkc_a_b_oauth_c", "redirect_uris": [REDIR]},
    ).status_code == 403
    assert tc.post(
        "/admin/clients/revoquer",
        headers={"Referer": "https://evil.example/page"},
        json={"client_id": "nkc_a_b_oauth_c"},
    ).status_code == 403

    # Negatif 3 : client hors loopback (203.0.113.9) -> 403 meme si etat_prop autorise
    tc_dist = TestClient(tc.app, client=("203.0.113.9", 45000))
    assert tc_dist.get("/admin/clients").status_code == 403
    assert tc_dist.post("/admin/clients/inscrire", json={"client_id": "nkc_a_b_oauth_c",
                                                         "redirect_uris": [REDIR]}).status_code == 403


# ── IDN-PAGE-002 : accord tray obligatoire avant toute ecriture ───────────────────────────────────────────

def test_idn_page_002_ecriture_sans_accord_ou_refusee_aucun_effet(env):
    tc = env["tc"]
    ids_avant = env["ids_file"].read_text(encoding="utf-8")
    clients_path = env["oauth_dir"] / "clients.json"

    # 1. POST inscrire sans accord tray : rien n'est ecrit
    r = tc.post("/admin/clients/inscrire", json={
        "meta": {"client_id": "nkc_codex_cli_oauth_sansaccord", "redirect_uris": [REDIR], "client_name": "Test"},
        "perimetre": {"ring": 2, "outils": ["rag"], "write_paths": ["sandbox/"]},
    })
    assert r.status_code == 202 and r.json()["statut"] == "en_attente_tray"
    oid = r.json()["ordre_id"]
    assert env["autorite"].client("nkc_codex_cli_oauth_sansaccord") is None
    assert not clients_path.exists()
    assert env["ids_file"].read_text(encoding="utf-8") == ids_avant

    # 2. Accord refuse au tray : aucun fichier modifie
    dec = _approuver_au_tray(oid, False)
    assert dec["etat"] == "DECIDE" and dec["retour"]["applique"] is False
    assert env["autorite"].client("nkc_codex_cli_oauth_sansaccord") is None
    assert not clients_path.exists()
    assert env["ids_file"].read_text(encoding="utf-8") == ids_avant
    assert tc.get(f"/admin/clients/ordre/{oid}").json()["etat"] == "refuse"

    # 3. Accord accepte au tray : inscription + agent_identities ecrits
    _inscrire_via_page(env, "nkc_codex_cli_oauth_accorde")
    assert env["autorite"].client("nkc_codex_cli_oauth_accorde") is not None
    assert "nkc_codex_cli_oauth_accorde" in json.loads(clients_path.read_text(encoding="utf-8"))
    assert "OAUTH_NKC_CODEX_CLI_OAUTH_ACCORDE" in json.loads(env["ids_file"].read_text(encoding="utf-8"))["agents"]

    # 4. POST modifier refuse au tray : perimetre inchange
    clients_avant = clients_path.read_text(encoding="utf-8")
    ids_avant2 = env["ids_file"].read_text(encoding="utf-8")
    r_mod = tc.post("/admin/clients/modifier", json={
        "client_id": "nkc_codex_cli_oauth_accorde",
        "perimetre": {"ring": 1, "outils": ["read"], "write_paths": ["docs/"]},
    })
    assert r_mod.status_code == 202
    _approuver_au_tray(r_mod.json()["ordre_id"], False)
    assert clients_path.read_text(encoding="utf-8") == clients_avant
    assert env["ids_file"].read_text(encoding="utf-8") == ids_avant2


# ── IDN-PAGE-003 : validation RFC 7591 + client_id_conforme + origine owner_page ─────────────────────────

def test_idn_page_003_validation_rfc7591_et_gabarit(env):
    tc = env["tc"]
    _inscrire_via_page(env, "nkc_agy_ide_oauth_lot1")
    cli = env["autorite"].client("nkc_agy_ide_oauth_lot1")
    assert cli is not None
    assert cli["origine"] == "owner_page"
    assert isinstance(cli["client_id_issued_at"], int) and cli["client_id_issued_at"] > 0

    # Negatifs RFC 7591
    cas_invalides = [
        ({"client_id": "nkc_agy_cli_oauth_joker1", "redirect_uris": ["https://*.example.com/cb"]},
         "invalid_redirect_uri"),
        ({"client_id": "nkc_agy_cli_oauth_joker2", "redirect_uris": ["http://127.0.0.1:8080/*"]},
         "invalid_redirect_uri"),
        ({"client_id": "nkc_agy_cli_oauth_impl", "redirect_uris": [REDIR], "grant_types": ["implicit"]},
         "invalid_client_metadata"),
        ({"client_id": "nkc_agy_cli_oauth_sec1", "redirect_uris": [REDIR],
          "token_endpoint_auth_method": "client_secret_basic"}, "invalid_client_metadata"),
        ({"client_id": "nkc_agy_cli_oauth_sec2", "redirect_uris": [REDIR], "client_secret": "monsecret"},
         "invalid_client_metadata"),
        ({"client_id": "hors_gabarit", "redirect_uris": [REDIR]}, "invalid_client_id"),
        ({"client_id": "nkc_agy_cli_oauth_a@b.fr", "redirect_uris": [REDIR]}, "invalid_client_id"),
        ({"client_id": "nkc_agy_cli_oauth_S-1-5-21", "redirect_uris": [REDIR]}, "invalid_client_id"),
        ({"client_id": "nkc_agy_cli_oauth_interactif", "redirect_uris": [REDIR]}, "client_id_reserve"),
    ]
    for meta, code_err in cas_invalides:
        r = tc.post("/admin/clients/inscrire", json={"meta": meta, "perimetre": {"ring": 3}})
        assert r.status_code == 400 and r.json()["error"] == code_err


# ── IDN-PAGE-004 : perimetre -> organes existants + scope RFC 6749 + outils autorises ────────────────────

def test_idn_page_004_perimetre_vers_scope_et_organes(env):
    tc = env["tc"]
    cid = "nkc_codex_cli_oauth_scope1"
    _inscrire_via_page(env, cid, perimetre={
        "ring": 2,
        "outils": ["rag", "read"],
        "write_paths": ["sandbox/"],
        "expire_le": None,
    })

    # Verifier ring & write_paths via agent_identities + forge_mcp_security
    agents = json.loads(env["ids_file"].read_text(encoding="utf-8"))["agents"]
    assert agents["OAUTH_" + cid.upper()]["ring"] == 2
    assert SEC.get_agent_write_paths("OAUTH_" + cid) == ["sandbox/"]

    # Scope RFC 6749 du client
    cli = env["autorite"].client(cid)
    assert {"mcp:hub", "ring:2", "mcp:tools_scoped", "tool:rag", "tool:read", "mcp:write", "write:sandbox/"} <= set(
        cli["scope"].split()
    )

    # RFC 8414 / RFC 9728 coherence scopes_supported
    meta_as = tc.get("/.well-known/oauth-authorization-server").json()
    assert "tool:rag" in meta_as["scopes_supported"]

    # Negatif : demande d'autorisation hors perimetre -> invalid_scope
    r_bad = tc.get("/oauth/authorize", params={
        "response_type": "code",
        "client_id": cid,
        "redirect_uri": REDIR,
        "code_challenge": DEFI,
        "code_challenge_method": "S256",
        "resource": RES,
        "scope": "mcp:hub tool:run",
    })
    assert r_bad.status_code == 302
    assert parse_qs(urlsplit(r_bad.headers["location"]).query)["error"] == ["invalid_scope"]

    # Positif : demande dans le perimetre -> jeton emis avec scope <= perimetre
    t = _obtenir_jetons(tc, cid, scope="mcp:hub mcp:tools_scoped tool:rag")
    assert t.status_code == 200
    corps = t.json()
    assert set(corps["scope"].split()) == {"mcp:hub", "mcp:tools_scoped", "tool:rag"}
    charge, motif = env["autorite"].verifier_acces(corps["access_token"])
    assert motif is None and set(charge["scope"].split()) <= set(cli["scope"].split())

    # Controle effectif des outils via forge_hub_gate._check_portee
    H._AUTORITE[0] = lambda: env["autorite"]
    outils_eff = H.outils_autorises_client(cid, charge)
    assert outils_eff == frozenset({"rag"})
    tok_ctx = C.OUTILS_OAUTH_REQUETE.set(outils_eff)
    try:
        ok_rag, _ = asyncio.run(G._check_portee("rag", {}, "OAUTH_" + cid.upper(), 2, ""))
        ok_run, detail_run = asyncio.run(G._check_portee("run", {}, "OAUTH_" + cid.upper(), 2, ""))
        assert ok_rag is True
        assert ok_run is False and "insufficient_scope" in detail_run
    finally:
        C.OUTILS_OAUTH_REQUETE.reset(tok_ctx)


# ── IDN-PAGE-005 : revocation conservee unitaire et par lot (RFC 7009) ────────────────────────────────────

def test_idn_page_005_revocation_conservee_unitaire_et_lot(env):
    tc = env["tc"]
    c1 = "nkc_codex_cli_oauth_rev1"
    c2 = "nkc_codex_cli_oauth_rev2"
    c3 = "nkc_codex_cli_oauth_rev3"
    for c in (c1, c2, c3):
        _inscrire_via_page(env, c)

    j1 = _obtenir_jetons(tc, c1).json()
    j2 = _obtenir_jetons(tc, c2).json()
    assert env["autorite"].verifier_acces(j1["access_token"])[1] is None

    # Revocation unitaire via route + tray
    r_u = tc.post("/admin/clients/revoquer", json={"client_id": c1, "motif": "obsolete"})
    assert r_u.status_code == 202
    _approuver_au_tray(r_u.json()["ordre_id"], True)

    # Acces (401 cote /mcp via verifier_requete_client) et refresh coupes
    ch, motif, hdrs = H.verifier_requete_client(j1["access_token"], "Bearer", [], "POST", RES, ISS)
    assert ch is None and motif == "client revoque" and 'error="invalid_token"' in hdrs["WWW-Authenticate"]
    st_r, e_r = env["autorite"].jeton({"grant_type": "refresh_token", "refresh_token": j1["refresh_token"],
                                        "client_id": c1})
    assert st_r == 400 and e_r["error"] == "invalid_grant"

    # Toujours visible dans la liste et conserve sur disque (aucune suppression)
    clients_disque = json.loads((env["oauth_dir"] / "clients.json").read_text(encoding="utf-8"))
    assert c1 in clients_disque and clients_disque[c1]["statut"] == "revoque"
    assert clients_disque[c1]["revoque_par"] == "owner" and isinstance(clients_disque[c1]["revoque_le"], int)
    assert env["autorite"].client(c1) is None
    assert env["autorite"].client(c1, inclure_revoques=True)["statut"] == "revoque"

    # Revocation par lot de N clients
    r_lot = tc.post("/admin/clients/revoquer", json={"client_ids": [c2, c3], "motif": "nettoyage lot"})
    assert r_lot.status_code == 202
    dec = _approuver_au_tray(r_lot.json()["ordre_id"], True)
    assert dec["retour"]["resultat"]["total_revoques"] == 2
    assert dec["retour"]["resultat"]["supprimes"] == 0
    assert env["autorite"].verifier_acces(j2["access_token"])[0] is None
    liste = {x["client_id"]: x for x in tc.get("/admin/clients").json()["clients"]}
    assert liste[c1]["etat"] == "revoque" and liste[c2]["etat"] == "revoque" and liste[c3]["etat"] == "revoque"


# ── IDN-PAGE-006 : liste (origine, etat, derniere emission, aucun secret) ────────────────────────────────

def test_idn_page_006_liste_origines_etats_et_sans_secret(env):
    tc = env["tc"]
    # 1. Client DCR (sans emission de jeton)
    r_dcr = tc.post("/oauth/register", json={"redirect_uris": [REDIR], "client_name": "DCR Muette"})
    assert r_dcr.status_code == 201
    cid_dcr = r_dcr.json()["client_id"]

    # 2. Client owner_page avec emission de jeton
    cid_page = "nkc_codex_cli_oauth_list1"
    _inscrire_via_page(env, cid_page)
    jetons = _obtenir_jetons(tc, cid_page).json()

    # 3. Client au statut INCONNU (entree incomplete sans client_id_issued_at ni statut)
    env["autorite"]._clients["nkc_corrompu"] = {"client_id": "nkc_corrompu", "redirect_uris": [REDIR]}

    rep = tc.get("/admin/clients")
    assert rep.status_code == 200
    texte_brut = rep.text
    par_id = {x["client_id"]: x for x in rep.json()["clients"]}

    assert par_id["nkc_agy_cli_oauth_interactif"]["origine"] == "code"
    assert par_id["nkc_agy_cli_oauth_interactif"]["etat"] == "actif"
    assert par_id["nkc_agy_cli_oauth_interactif"]["derniere_emission"] == "INCONNU"

    assert par_id[cid_dcr]["origine"] == "dcr"
    assert par_id[cid_dcr]["etat"] == "actif"
    assert par_id[cid_dcr]["derniere_emission"] == "INCONNU"
    assert par_id[cid_dcr]["derniere_emission"] != "jamais"

    assert par_id[cid_page]["origine"] == "owner_page"
    assert par_id[cid_page]["etat"] == "actif"
    assert isinstance(par_id[cid_page]["derniere_emission"], (int, float))

    assert par_id["nkc_corrompu"]["etat"] == "INCONNU"

    # Aucun secret ni jeton dans la reponse
    assert jetons["access_token"] not in texte_brut
    assert jetons["refresh_token"] not in texte_brut
    assert "client_secret" not in texte_brut


# ── IDN-PAGE-007 : expiration paresseuse a horloge injectee ───────────────────────────────────────────────

def test_idn_page_007_expiration_au_premier_controle(env):
    tc = env["tc"]
    h = env["horloge"]
    cid = "nkc_codex_cli_oauth_exp1"
    _inscrire_via_page(env, cid, perimetre={
        "ring": 2,
        "outils": ["rag"],
        "write_paths": ["sandbox/"],
        "expire_le": h.t + 100,
    })
    jetons = _obtenir_jetons(tc, cid).json()
    assert env["autorite"].verifier_acces(jetons["access_token"])[1] is None

    # Avancer l'horloge au-dela de expire_le (aucune tache planifiee)
    h.t += 101
    charge, motif = env["autorite"].verifier_acces(jetons["access_token"])
    assert charge is None and motif == "client expire"

    st_r, e_r = env["autorite"].jeton({"grant_type": "refresh_token", "refresh_token": jetons["refresh_token"],
                                        "client_id": cid})
    assert st_r == 400 and e_r["error"] == "invalid_grant"

    # Conserve au registre avec statut expire
    clients_disque = json.loads((env["oauth_dir"] / "clients.json").read_text(encoding="utf-8"))
    assert cid in clients_disque and clients_disque[cid]["statut"] == "expire"
    par_id = {x["client_id"]: x for x in tc.get("/admin/clients").json()["clients"]}
    assert par_id[cid]["etat"] == "expire"


# ── IDN-PAGE-008 : une ligne d'audit par ecriture, sans valeur secrete ────────────────────────────────────

def test_idn_page_008_audit_ecritures_sans_secret(env):
    tc = env["tc"]
    cid = "nkc_codex_cli_oauth_aud1"
    oid_ins = _inscrire_via_page(env, cid)
    jetons = _obtenir_jetons(tc, cid).json()

    r_rev = tc.post("/admin/clients/revoquer", json={"client_id": cid, "motif": "fin_mission"})
    assert r_rev.status_code == 202
    oid_rev = r_rev.json()["ordre_id"]
    _approuver_au_tray(oid_rev, True)

    lignes_oauth = (env["oauth_dir"] / "oauth_clients_audit.log").read_text(encoding="utf-8").splitlines()
    lignes_ring = env["audit_ring"].read_text(encoding="utf-8").splitlines()
    assert len(lignes_oauth) == 2
    assert len(lignes_ring) == 2

    e1 = json.loads(lignes_oauth[0])
    e2 = json.loads(lignes_oauth[1])
    assert e1["quoi"] == "inscrire_owner_page" and e1["qui"] == "owner" and e1["accord_tray"] == oid_ins
    assert e1["avant"] is None and e1["apres"]["statut"] == "actif"
    assert e2["quoi"] == "revoquer_client" and e2["qui"] == "owner" and e2["accord_tray"] == oid_rev
    assert e2["avant"]["statut"] == "actif" and e2["apres"]["statut"] == "revoque"

    tout_audit = "\n".join(lignes_oauth + lignes_ring)
    assert jetons["access_token"] not in tout_audit
    assert jetons["refresh_token"] not in tout_audit
    assert VERIF not in tout_audit

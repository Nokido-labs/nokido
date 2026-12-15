"""NR lot C : gestion RFC 7592 sous gardes IDN-RAT-001..005, contrat unique page/serveur, A1/A2.

Spec : docs/gouvernance/MATRICE_CONFORMITE_IDENTITE_2026-12-13.md (§3 bis, « Gestion RFC 7592 complète — gardes »).
Chemin REEL : AutoriteClientsHub (tmp_path), routes Starlette `forge_oauth_http.routes` + `routes_admin_clients`,
tray reel `forge_ordres_bureau`. Le fixture `env` est celui du NR de la page (aucun fichier reel touche).
Chaque assertion echoue si le code qu'elle garde est retire.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import logging
from pathlib import Path

from starlette.testclient import TestClient

_PAGE = Path(__file__).resolve().parent / "test_page_clients_oauth_nr.py"
_spec = importlib.util.spec_from_file_location("_nr_page_clients_oauth", _PAGE)
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

env = P.env  # fixture partage (isolation complete sous tmp_path)
C, H, OB, ISS, REDIR = P.C, P.H, P.OB, P.ISS, P.REDIR
REDIR_LOOP2 = "http://127.0.0.1:42112/cb2"
REDIR_DISTANTE = "https://client.example.org/cb"


def _dcr(tc, client_name="DCR NR", redirs=None):
    r = tc.post("/oauth/register", json={
        "client_name": client_name, "redirect_uris": list(redirs or [REDIR]),
        "token_endpoint_auth_method": "none", "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
    })
    assert r.status_code == 201, r.text
    return r.json()


def _bearer(rat):
    return {"Authorization": "Bearer " + rat}


def _tout_le_disque(dossier: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in dossier.rglob("*") if p.is_file())


# ── Inscription : RAT rendu une fois, seule son empreinte est stockee ─────────────────────────────────────────

def test_dcr_rend_rat_et_uri_empreinte_seule_sur_disque(env):
    reg = _dcr(env["tc"])
    cid, rat = reg["client_id"], reg["registration_access_token"]
    assert reg["registration_client_uri"] == ISS + "/oauth/register/" + cid
    disque = _tout_le_disque(env["oauth_dir"])
    assert rat not in disque
    assert hashlib.sha256(rat.encode()).hexdigest() in disque
    assert "registration_access_token_hash" not in reg


# ── RAT absent, faux, client non DCR -> 401 invalid_token ──────────────────────────────────────────────────

def test_rat_absent_ou_faux_401_invalid_token(env):
    tc = env["tc"]
    reg = _dcr(tc)
    uri = "/oauth/register/" + reg["client_id"]
    r_sans = tc.get(uri)
    r_faux = tc.get(uri, headers=_bearer("faux-" + reg["registration_access_token"]))
    for r in (r_sans, r_faux):
        assert r.status_code == 401
        assert 'error="invalid_token"' in r.headers.get("www-authenticate", "")
    assert tc.get(uri, headers=_bearer(reg["registration_access_token"])).status_code == 200


def test_client_page_owner_hors_rfc7592_meme_avec_empreinte_plantee(env):
    cid = "nkc_codex_cli_oauth_rat1"
    P._inscrire_via_page(env, cid)
    aut = env["autorite"]
    aut._rats[cid] = hashlib.sha256(b"jeton-plante").hexdigest()
    assert env["tc"].get("/oauth/register/" + cid, headers=_bearer("jeton-plante")).status_code == 401


# ── IDN-RAT-003 : rotation a chaque usage reussi ───────────────────────────────────────────────────────────

def test_idn_rat_003_rotation_ancien_rat_refuse(env):
    tc = env["tc"]
    reg = _dcr(tc)
    uri = "/oauth/register/" + reg["client_id"]
    r1 = tc.get(uri, headers=_bearer(reg["registration_access_token"]))
    assert r1.status_code == 200
    nouveau = r1.json()["registration_access_token"]
    assert nouveau and nouveau != reg["registration_access_token"]
    assert tc.get(uri, headers=_bearer(reg["registration_access_token"])).status_code == 401
    assert tc.get(uri, headers=_bearer(nouveau)).status_code == 200


# ── IDN-RAT-001 : PUT ne touche que les metadonnees RFC 7591 ───────────────────────────────────────────────

def test_idn_rat_001_put_perimetre_ou_scope_refuse_registre_inchange(env):
    tc = env["tc"]
    reg = _dcr(tc)
    cid, uri = reg["client_id"], "/oauth/register/" + reg["client_id"]
    registre_avant = env["ids_file"].read_text(encoding="utf-8")
    r_ring = tc.put(uri, headers=_bearer(reg["registration_access_token"]), json={"client_id": cid, "ring": 1})
    assert r_ring.status_code == 400 and r_ring.json()["error"] == "invalid_client_metadata"
    # le refus ne consomme pas le RAT (aucun usage reussi)
    r_scope = tc.put(uri, headers=_bearer(reg["registration_access_token"]),
                     json={"client_id": cid, "scope": "mcp:admin"})
    assert r_scope.status_code == 400
    assert env["ids_file"].read_text(encoding="utf-8") == registre_avant
    rec = env["autorite"].client(cid)
    assert "ring" not in rec and rec.get("scope") != "mcp:admin"


def test_idn_rat_001_put_client_name_et_loopback_applique(env):
    tc = env["tc"]
    reg = _dcr(tc)
    cid, uri = reg["client_id"], "/oauth/register/" + reg["client_id"]
    r = tc.put(uri, headers=_bearer(reg["registration_access_token"]),
               json={"client_id": cid, "client_name": "Nouveau nom", "redirect_uris": [REDIR, REDIR_LOOP2]})
    assert r.status_code == 200, r.text
    rec = env["autorite"].client(cid)
    assert rec["client_name"] == "Nouveau nom" and REDIR_LOOP2 in rec["redirect_uris"]
    assert r.json()["registration_access_token"] != reg["registration_access_token"]


# ── IDN-RAT-002 : redirect_uris hors loopback -> ordre tray, rien avant le Oui ─────────────────────────────

def test_idn_rat_002_redirect_distante_attend_le_tray(env, monkeypatch):
    tc = env["tc"]
    reg = _dcr(tc)
    cid, uri = reg["client_id"], "/oauth/register/" + reg["client_id"]
    # hors liste blanche HTTPS (forge_oauth_route.REDIRECTIONS_HTTPS_ADMISES) : refus net, RAT non consomme
    r_hors = tc.put(uri, headers=_bearer(reg["registration_access_token"]),
                    json={"client_id": cid, "redirect_uris": [REDIR_DISTANTE]})
    assert r_hors.status_code == 400 and r_hors.json()["error"] == "invalid_redirect_uri"
    from app import forge_oauth_route as R
    monkeypatch.setattr(R, "REDIRECTIONS_HTTPS_ADMISES", frozenset({REDIR_DISTANTE}))
    r = tc.put(uri, headers=_bearer(reg["registration_access_token"]),
               json={"client_id": cid, "redirect_uris": [REDIR_DISTANTE]})
    assert r.status_code == 202, r.text
    oid = r.json()["ordre_id"]
    assert env["autorite"].client(cid)["redirect_uris"] == [REDIR]  # rien d'applique avant le Oui
    P._approuver_au_tray(oid, False)
    assert env["autorite"].client(cid)["redirect_uris"] == [REDIR]  # Non -> inchange

    r2 = tc.put(uri, headers=_bearer(r.json()["registration_access_token"]),
                json={"client_id": cid, "redirect_uris": [REDIR_DISTANTE]})
    assert r2.status_code == 202
    P._approuver_au_tray(r2.json()["ordre_id"], True)
    assert env["autorite"].client(cid)["redirect_uris"] == [REDIR_DISTANTE]


# ── IDN-RAT-004 : DELETE -> 204, revocation conservee ──────────────────────────────────────────────────────

def test_idn_rat_004_delete_revoque_et_conserve(env):
    tc = env["tc"]
    reg = _dcr(tc)
    cid, uri = reg["client_id"], "/oauth/register/" + reg["client_id"]
    r = tc.delete(uri, headers=_bearer(reg["registration_access_token"]))
    assert r.status_code == 204
    rec = env["autorite"].client(cid, inclure_revoques=True)
    assert rec is not None and rec["statut"] == "revoque"
    assert cid in json.loads((env["oauth_dir"] / "clients.json").read_text(encoding="utf-8"))
    assert tc.get(uri, headers=_bearer(reg["registration_access_token"])).status_code == 401


# ── IDN-RAT-005 : revocation ou modification owner invalide le RAT ─────────────────────────────────────────

def test_idn_rat_005_revocation_owner_invalide_le_rat(env):
    tc = env["tc"]
    reg = _dcr(tc)
    uri = "/oauth/register/" + reg["client_id"]
    env["autorite"].revoquer_client(reg["client_id"], auteur="owner", motif="nr")
    assert tc.get(uri, headers=_bearer(reg["registration_access_token"])).status_code == 401


def test_idn_rat_005_modification_owner_invalide_le_rat(env):
    tc = env["tc"]
    reg = _dcr(tc)
    uri = "/oauth/register/" + reg["client_id"]
    _, err = env["autorite"].modifier_perimetre(reg["client_id"], {"ring": 3}, auteur="owner")
    assert err is None
    assert tc.get(uri, headers=_bearer(reg["registration_access_token"])).status_code == 401


# ── Contrat unique page/serveur : POST /admin/clients reparti selon action ────────────────────────────────

def test_post_admin_clients_par_action(env):
    tc = env["tc"]
    r_ins = tc.post("/admin/clients", json={
        "action": "inscrire", "client_id": "nkc_codex_cli_oauth_act1", "client_name": "Action",
        "redirect_uris": [REDIR], "perimetre": {"ring": "3", "outils": [], "write_paths": [],
                                                 "expire_le": 1_900_000_000}})
    assert r_ins.status_code == 202 and r_ins.json()["ordre_id"], r_ins.text
    P._approuver_au_tray(r_ins.json()["ordre_id"], True)
    r_mod = tc.post("/admin/clients", json={"action": "modifier", "client_id": "nkc_codex_cli_oauth_act1",
                                            "perimetre": {"ring": 2}})
    assert r_mod.status_code == 202 and r_mod.json()["ordre_id"]
    P._approuver_au_tray(r_mod.json()["ordre_id"], True)
    r_rev = tc.post("/admin/clients", json={"action": "revoquer", "client_ids": ["nkc_codex_cli_oauth_act1"]})
    assert r_rev.status_code == 202 and r_rev.json()["ordre_id"]
    r_inc = tc.post("/admin/clients", json={"action": "supprimer", "client_id": "nkc_codex_cli_oauth_act1"})
    assert r_inc.status_code == 400 and r_inc.json()["error"] == "invalid_request"


# ── A2 : « testclient » n'est plus un hote loopback ────────────────────────────────────────────────────────

def test_a2_hote_testclient_refuse_loopback_reel_admis(env):
    tc_defaut = TestClient(env["tc"].app)  # hote « testclient »
    assert tc_defaut.get("/admin/clients").status_code == 403
    assert env["tc"].get("/admin/clients").status_code == 200


# ── Page servie sous la garde owner loopback, CSP stricte ─────────────────────────────────────────────────

def test_page_servie_owner_loopback_seulement(env):
    r = env["tc"].get("/admin/clients/page")
    assert r.status_code == 200 and "/static/clients_oauth.js" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    distant = TestClient(env["tc"].app, client=("203.0.113.9", 45000))
    r_d = distant.get("/admin/clients/page")
    assert r_d.status_code == 403 and "clients_oauth.js" not in r_d.text
    env["etat_prop"]["autorise"] = False  # loopback mais pas l'owner (compte bac)
    assert env["tc"].get("/admin/clients/page").status_code == 403


# ── A1 : outils OAuth FAIL-CLOSED dans le hub ──────────────────────────────────────────────────────────────

def _jeton_rfc9068():
    def seg(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return [seg({"typ": "at+jwt", "alg": "ES256"}), seg({"sub": "OAUTH_x"}), "sig"]


def _resoudre(monkeypatch, outils):
    """Execute la VRAIE _resoudre_jwt_standard du hub (extraite du source, chemin reel des imports app.*)."""
    monkeypatch.setattr(H, "verifier_jeton_client",
                        lambda _j: ({"sub": "OAUTH_nkc_a1", "client_id": "nkc_a1", "ring": 3}, None))
    monkeypatch.setattr(H, "outils_autorises_client", outils, raising=False)
    C.OUTILS_OAUTH_REQUETE.set(None)
    fn = P._extraire_fonction_hub("_resoudre_jwt_standard", {
        "logger": logging.getLogger("nr_a1"), "_agent_ring": lambda _s, d=3: d})
    return fn(_jeton_rfc9068())


def test_a1_echec_des_outils_pose_l_ensemble_vide(monkeypatch):
    def _casse(_cid, _charge):
        raise RuntimeError("registre illisible")
    ring, sujet = _resoudre(monkeypatch, _casse)
    assert sujet == "OAUTH_nkc_a1" and ring >= 3
    assert C.OUTILS_OAUTH_REQUETE.get() == frozenset()        # fail-closed : AUCUN outil, pas « tous »


def test_a1_outils_resolus_poses_tels_quels(monkeypatch):
    _resoudre(monkeypatch, lambda _cid, _charge: frozenset({"read", "rag"}))
    assert C.OUTILS_OAUTH_REQUETE.get() == frozenset({"read", "rag"})

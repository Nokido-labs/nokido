"""NR 20/11 — Mammouth Code (fork d'OpenCode) relie au hub en OAuth, identite propre au ring 1.

Ce que le client attend (depot ingere `mammouth_ai_code`, packages/opencode/src/mcp/oauth-provider.ts) :
  * redirection de bouclage FIXE `http://127.0.0.1:19876/mcp/oauth/callback` (OAUTH_CALLBACK_PORT / _PATH) ;
  * `token_endpoint_auth_method: none` sans secret (client public, PKCE) ;
  * `oauth.clientId` dans la config = client PRE-INSCRIT (sinon inscription dynamique RFC 7591, nouvel id a chaque
    re-authentification -- le ring inscrit au registre ne tiendrait pas).
Contrat :
  * le client `nkc_mammouth_code` est declare dans le code (pas dans un fichier ecrivable par un agent) et VALIDE par
    le MEME validateur que l'inscription dynamique : bouclage seulement, client public, flots bornes ;
  * une demande valide (PKCE S256, resource du hub) part en consentement ; une redirection etrangere, un PKCE absent
    ou `plain` sont refuses ; une entree disque au meme identifiant ne peut pas elargir ses redirections ;
  * l'identite emise est OAUTH_nkc_mammouth_code, ring 1 par le REGISTRE (voie des clients OAuth existants), nom
    distinct de MAMMOUTH (qui reste ring 3) ;
  * config/clients/mammouth : serveur MCP en OAuth, aucun jeton statique, bash/edit refuses, outils du hub autorises.
"""
import base64
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from app import forge_oauth_clients as C
from app import forge_signature_hub as S

RACINE = Path(__file__).resolve().parents[2]
ID = "nkc_mammouth_code"
REDIR = "http://127.0.0.1:19876/mcp/oauth/callback"
RES = "http://127.0.0.1:8766/mcp"
ISS = "http://127.0.0.1:8766"
VERIF = "m" * 64
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()
CONFIG = RACINE / "config" / "clients" / "mammouth" / "mammouth.jsonc"
SERVEUR = "nokido-oauth"


@pytest.fixture
def autorite(tmp_path):
    coffre = {}
    sig = S.obtenir_signataire(nom_cle="test-mammouth", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    return C.AutoriteClientsHub(tmp_path, sig, RES, ISS, horloge=lambda: 1_800_000_000.0), tmp_path


def _params(**sur):
    p = {"response_type": "code", "client_id": ID, "redirect_uri": REDIR, "code_challenge": DEFI,
         "code_challenge_method": "S256", "resource": RES, "scope": "mcp:hub", "state": "st"}
    p.update(sur)
    return {k: v for k, v in p.items() if v is not None}


def _registre():
    return json.loads((RACINE / "config" / "agent_identities.json").read_text(encoding="utf-8"))["agents"]


def _jsonc(texte: str):
    """JSONC -> objet : retire les commentaires // et /* */ HORS chaines (une URL porte `//`)."""
    sortie, i, n, chaine = [], 0, len(texte), False
    while i < n:
        c = texte[i]
        if chaine:
            sortie.append(c)
            if c == "\\":
                sortie.append(texte[i + 1])
                i += 1
            elif c == '"':
                chaine = False
        elif c == '"':
            chaine = True
            sortie.append(c)
        elif texte.startswith("//", i):
            while i < n and texte[i] != "\n":
                i += 1
            continue
        elif texte.startswith("/*", i):
            i = texte.index("*/", i) + 2
            continue
        else:
            sortie.append(c)
        i += 1
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", "".join(sortie)))


# ── 1. client declare et borne ────────────────────────────────────────────────────────────────────────────────────
def test_client_mammouth_declare_et_borne():
    clients = C.clients_preinscrits()
    c = clients[ID]
    assert c["client_id"] == ID and c["redirect_uris"] == [REDIR]
    assert c["token_endpoint_auth_method"] == "none" and "client_secret" not in c
    assert set(c["grant_types"]) <= {"authorization_code", "refresh_token"} and c["response_types"] == ["code"]
    assert c["client_name"] == "Mammouth Code"


def test_slot_headless_mammouth_preinscrit_distinct_du_client_interactif():
    """21/11 (owner OK, lot P job_075f9630) : chaque slot headless a SON client pre-inscrit, jamais nkc_mammouth_code
    (le client interactif de l'owner). Meme bornes : bouclage local, client public, flots code + refresh."""
    clients = C.clients_preinscrits()
    s = clients["nkc_mammouth_headless_1"]
    assert s["client_id"] == "nkc_mammouth_headless_1" and s["client_id"] != ID
    assert s["redirect_uris"] == [REDIR]
    assert s["token_endpoint_auth_method"] == "none" and "client_secret" not in s
    assert set(s["grant_types"]) <= {"authorization_code", "refresh_token"} and s["response_types"] == ["code"]
    assert s["client_name"] != clients[ID]["client_name"]


def test_declaration_hors_bouclage_refusee(monkeypatch):
    monkeypatch.setitem(C.CLIENTS_PREINSCRITS, "nkc_etranger",
                        {"client_name": "x", "redirect_uris": ["https://evil.example/cb"]})
    with pytest.raises(ValueError):
        C.clients_preinscrits()


def test_autorite_connait_mammouth_sans_inscription(autorite):
    a, _ = autorite
    assert a.client(ID)["redirect_uris"] == [REDIR]


# ── 2. autorisation : valide acceptee, etrangere refusee ──────────────────────────────────────────────────────────
def test_demande_valide_part_en_consentement(autorite):
    a, _ = autorite
    did, err, peut, url = a.demander_autorisation(_params())
    assert err is None and peut is True and url is None
    assert a.demande(did)["etat"] == "en_attente_consentement" and a.demande(did)["client_id"] == ID


@pytest.mark.parametrize("redirection", ["https://evil.example/mcp/oauth/callback",
                                         "http://127.0.0.1:19876/autre/callback",
                                         "http://localhost:19876/mcp/oauth/callback"])
def test_redirection_etrangere_refusee_sans_rediriger(autorite, redirection):
    a, _ = autorite
    did, err, peut, url = a.demander_autorisation(_params(redirect_uri=redirection))
    assert did is None and err and peut is False and url is None


@pytest.mark.parametrize("sur", [{"code_challenge": None}, {"code_challenge_method": "plain"},
                                 {"resource": "http://127.0.0.1:9999/mcp"}])
def test_pkce_et_ressource_exiges(autorite, sur):
    a, _ = autorite
    did, err, _, _ = a.demander_autorisation(_params(**sur))
    assert did is None and err


def test_disque_ne_peut_pas_elargir_la_declaration(tmp_path):
    (tmp_path / "clients.json").write_text(json.dumps({ID: {
        "client_id": ID, "redirect_uris": ["https://evil.example/cb"], "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code"], "response_types": ["code"], "client_name": "Mammouth Code"}}),
        encoding="utf-8")
    coffre = {}
    sig = S.obtenir_signataire(nom_cle="test-mammouth-2", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    a = C.AutoriteClientsHub(tmp_path, sig, RES, ISS)
    assert a.client(ID)["redirect_uris"] == [REDIR]
    did, err, peut, _ = a.demander_autorisation(_params(redirect_uri="https://evil.example/cb"))
    assert did is None and err and peut is False


def test_declaration_jamais_recopiee_sur_disque(autorite):
    a, d = autorite
    _, err = a.inscrire({"redirect_uris": ["http://127.0.0.1:1/callback"], "client_name": "autre"})
    assert err is None
    assert ID not in json.loads((d / "clients.json").read_text(encoding="utf-8"))


# ── 3. identite : nom distinct, ring 1 par le registre ────────────────────────────────────────────────────────────
def test_identite_ring1_au_registre_et_distincte():
    agents = _registre()
    ident = ("OAUTH_" + ID[:40]).upper()                 # formule du decideur (tools/nokido_hub.py _decideur)
    e = agents[ident]
    assert e["ring"] == 1 and e["kind"] == "oauth_client" and e["actor"] == ident
    assert not e.get("aliases")                          # un client = une identite, aucun autre nom ne la porte
    for nom, autre in agents.items():
        if nom != ident and isinstance(autre, dict):
            assert ident.casefold() not in [str(x).casefold() for x in autre.get("aliases") or []]
    assert agents["MAMMOUTH"]["ring"] == 3               # l'identite a jeton de Mammouth n'est PAS elevee


def test_slot_headless_mammouth_ring1_au_registre_identite_propre():
    """21/11 (owner : « ring 1, comme Mammouth Code ») : le slot headless 1 a SA ligne au registre, ring 1, surface
    headless, sans alias -- jamais la ligne du client interactif."""
    agents = _registre()
    ident = ("OAUTH_" + "nkc_mammouth_headless_1"[:40]).upper()
    e = agents[ident]
    assert e["ring"] == 1 and e["kind"] == "oauth_client" and e["actor"] == ident
    assert e["surface"] == "headless" and not e.get("aliases")
    assert ident != ("OAUTH_" + ID[:40]).upper()


def test_flot_complet_emet_l_identite_mammouth(autorite):
    a, _ = autorite
    did, _, _, _ = a.demander_autorisation(_params())
    ident = "OAUTH_" + ID[:40]
    ring = _registre()[ident.upper()]["ring"]
    q = parse_qs(urlsplit(a.accorder(did, identite=ident, ring=ring)).query)
    statut, corps = a.jeton({"grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": REDIR,
                             "client_id": ID, "code_verifier": VERIF, "resource": RES})
    assert statut == 200
    charge, motif = a.verifier_acces(corps["access_token"])
    assert motif is None and charge["sub"] == ident and charge["ring"] == 1 and charge["client_id"] == ID


# ── 4. config client : OAuth, aucun jeton statique, outils natifs refuses, outils du hub autorises ───────────────
def test_config_client_en_oauth_sans_jeton():
    texte = CONFIG.read_text(encoding="utf-8")
    assert "{env:" not in texte and "Bearer" not in texte and "FORGE_MCP_TOKEN" not in texte
    cfg = _jsonc(texte)
    serveurs = cfg["mcp"]
    assert list(serveurs) == [SERVEUR]
    s = serveurs[SERVEUR]
    assert s["type"] == "remote" and s["url"] == RES and s.get("enabled", True) is True
    assert "headers" not in s
    assert s["oauth"]["clientId"] == ID and s["oauth"]["redirectUri"] == REDIR
    assert "clientSecret" not in s["oauth"]
    p = cfg["permission"]
    assert p["bash"] == "deny" and p["edit"] == "deny"
    assert p[SERVEUR + "_*"] == "allow"


def test_lanceur_n_injecte_plus_de_jeton_mammouth():
    from tools import forge_cli_route as R
    assert "mammouth" not in R.SECRET_ENV
    assert R.ALWAYS_ENV["mammouth"]["OPENCODE_CONFIG_DIR"].endswith("mammouth")

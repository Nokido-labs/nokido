"""09/12 (owner : « tu peux pas l'enregistrer comme LMStudio ? »). LM Studio (client MCP) rejouait un client_id issu
d'une inscription dynamique que le hub ne connait plus (absent de sandbox/oauth_clients/clients.json) :
/oauth/authorize -> 400 invalid_request (forge_oauth_route.valider_autorisation, client inconnu), consentement jamais
atteint. Le client est desormais PRE-INSCRIT sous son identifiant en cache, nomme « LM Studio », public (PKCE S256),
redirection en bouclage local /mcp-oauth-callback (port libre, RFC 8252 §7.3).
Ce NR casse si l'inscription disparait (positif) ou si une redirection hors bouclage etait admise (negatif).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import forge_oauth_clients as C  # noqa: E402
from app import forge_oauth_route as R  # noqa: E402

CID = "nkc_DeLuKKmiJwqLrEI6t-HmeQMC"
RESSOURCE = "http://127.0.0.1:8766/mcp"


def _params(redirect: str) -> dict:
    # Forme exacte de la demande observee le 09/12 (seuls state et code_challenge changent d'un essai a l'autre).
    return {
        "response_type": "code",
        "client_id": CID,
        "code_challenge": "UDT8Gxj7rAbHanIXt86Elp0z-4r5zB3OMgCVIgFCZas",
        "code_challenge_method": "S256",
        "redirect_uri": redirect,
        "state": "0264c63d25799b6df62012d578a519e3",
        "resource": RESSOURCE,
    }


def test_lmstudio_preinscrit_public_et_nomme():
    c = C.clients_preinscrits(config_surfaces={})
    assert CID in c, "client LM Studio absent de CLIENTS_PREINSCRITS : /oauth/authorize retombe en invalid_request"
    assert c[CID]["preinscrit"] is True
    assert c[CID]["client_name"] == "LM Studio"
    assert c[CID].get("token_endpoint_auth_method") == "none"


def test_lmstudio_demande_reelle_acceptee_port_libre():
    clients = C.clients_preinscrits(config_surfaces={})
    for port in (33389, 40123):
        demande, err, _ = R.valider_autorisation(
            _params("http://127.0.0.1:%d/mcp-oauth-callback" % port), clients, RESSOURCE)
        assert err is None, "demande LM Studio refusee (%s) sur le port %d" % (err, port)
        assert demande["client_id"] == CID


def test_lmstudio_redirection_hors_bouclage_refusee():
    clients = C.clients_preinscrits(config_surfaces={})
    for redirect in ("http://evil.example/mcp-oauth-callback", "http://127.0.0.1:33389/autre-chemin"):
        demande, err, peut = R.valider_autorisation(_params(redirect), clients, RESSOURCE)
        assert demande is None and err == "invalid_request" and peut is False, redirect

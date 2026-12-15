"""NR IDN-SIG-001 & IDN-AUTHZ-001 — signal clientInfo/PID jamais un droit, client sans ring au registre.

Exigences (MATRICE_CONFORMITE_IDENTITE_2026-12-13.md §3) :
- IDN-SIG-001 : `clientInfo.name` falsifié (autre surface, vide, surface ring 0) et PID quelconque
  ne donnent jamais un ring plus fort que celui du client_id du jeton (refus permis, élévation jamais).
- IDN-AUTHZ-001 : un jeton valide dont le client n'a aucune entrée de ring au registre n'obtient
  pas d'écriture (ring de lecture >= 3 ou refus), mesuré sur le chemin réel de `verifier_acces`.
"""
import base64
import hashlib
import inspect
from urllib.parse import parse_qs, urlsplit

import pytest

from app import forge_auth_tokens as T
from app import forge_oauth_clients as C
from app import forge_signature_hub as S

RES, ISS = "http://127.0.0.1:8766/mcp", "http://127.0.0.1:8766"
VERIF = "r" * 50
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()
REDIR = "http://localhost:40999/callback"


@pytest.fixture
def autorite(tmp_path):
    coffre = {}
    sig = S.obtenir_signataire(nom_cle="t-idn", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    return C.AutoriteClientsHub(tmp_path, sig, RES, ISS)


def _emettre_jeton(autorite, ring=3):
    c, _ = autorite.inscrire({"redirect_uris": ["http://localhost:1/callback"], "client_name": "AGY"})
    did, _, _, _ = autorite.demander_autorisation({
        "response_type": "code",
        "client_id": c["client_id"],
        "redirect_uri": REDIR,
        "code_challenge": DEFI,
        "code_challenge_method": "S256",
        "resource": RES,
    })
    identite = "OAUTH_" + c["client_id"]
    code = parse_qs(urlsplit(autorite.accorder(did, identite=identite, ring=ring)).query)["code"][0]
    _, j = autorite.jeton({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIR,
        "client_id": c["client_id"],
        "code_verifier": VERIF,
        "resource": RES,
    })
    return c, j, identite


def test_idn_sig_001_signal_falsifie_ne_change_pas_la_decision(autorite, tmp_path):
    """IDN-SIG-001 : un clientInfo.name falsifié est refusé à la liaison et ne modifie JAMAIS ce que le
    jeton accorde (13/12 : remplace une assertion tautologique `x = y ; assert x >= y`)."""
    _, j, identite = _emettre_jeton(autorite, ring=3)
    avant, motif = autorite.verifier_acces(j["access_token"])
    assert motif is None and avant is not None
    dossier_surfaces = tmp_path / "surfaces"
    alerter = lambda *args, **kwargs: "ok"

    ok, motif = C.lier_identite_surface(identite, "antigravity-cli", dossier=dossier_surfaces, alerter=alerter)
    assert ok is True and motif == "lie"

    # autre surface, nom vide, surface d'owner, client d'une autre famille
    for nom_falsifie in ("claude-code", "", "   ", "nokido-owner-tray", "claude-desktop"):
        ok_f, _ = C.lier_identite_surface(identite, nom_falsifie, dossier=dossier_surfaces, alerter=alerter)
        if nom_falsifie.strip():
            assert ok_f is False, nom_falsifie
        apres, motif_f = autorite.verifier_acces(j["access_token"])
        assert motif_f is None
        assert apres == avant, "la decision d'acces a change apres un signal falsifie : %r" % nom_falsifie


def test_idn_sig_001_aucun_signal_de_processus_n_entre_dans_la_decision(autorite):
    """IDN-SIG-001 : ni PID, ni clientInfo, ni ligne de commande ne sont des ENTRÉES de verifier_acces ;
    un futur paramètre de ce genre doit faire tomber ce NR (et passer par une revue de la matrice)."""
    params = {p.lower() for p in inspect.signature(autorite.verifier_acces).parameters}
    interdits = {"pid", "client_info", "clientinfo", "nom_client", "client_name", "cmdline", "ligne_commande", "exe"}
    assert not params & interdits, params & interdits


def test_idn_authz_001(autorite):
    """IDN-AUTHZ-001 : un jeton valide sans entrée de ring au registre n'obtient pas d'écriture."""
    _, j, identite = _emettre_jeton(autorite, ring=3)
    charge, motif = autorite.verifier_acces(j["access_token"])
    assert motif is None and charge is not None
    assert charge.get("sub") == identite

    # Registre sans entrée pour ce client : ring_de renvoie le défaut (3 = lecture seule)
    registre_vide = {}
    ring_de = lambda nom, defaut=3: registre_vide.get(nom, {}).get("ring", defaut)
    plancher = lambda: (3, "local_plancher")

    ring_local, _ = T.ring_sans_maitre(
        "Bearer " + j["access_token"],
        local=True,
        jetons_agents={identite: j["access_token"]},
        ring_de=ring_de,
        plancher=plancher,
    )
    assert ring_local >= 3  # lecture seule (jamais <= 2 écriture)

    ring_distant, _ = T.ring_sans_maitre(
        "Bearer " + j["access_token"],
        local=False,
        jetons_agents={},
        ring_de=ring_de,
        plancher=plancher,
    )
    assert ring_distant == -1  # refus à distance

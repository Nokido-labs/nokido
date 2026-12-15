"""NR 13/12 (revue Copilot CLI, constat fail-open confirme dans le code) : `verifier_acces` ne controlait l'etat du
client que `if cid_jeton in self._clients`. Le jeton d'un client ABSENT du registre ou d'etat INCONNU passait sans
controle, puis obtenait tous les outils de son ring (outils_autorises -> None). INCONNU n'est pas actif : refus.

Mesure avant fermeture : 246 clients au registre, 0 INCONNU (job_6ea4292d6a02) -- aucun client legitime coupe."""
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest

from app import forge_oauth_clients as C
from app import forge_signature_hub as S

RES, ISS = "http://127.0.0.1:8766/mcp", "http://127.0.0.1:8766"
VERIF = "i" * 50
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()
REDIR = "http://localhost:40999/callback"


@pytest.fixture
def autorite(tmp_path):
    coffre = {}
    sig = S.obtenir_signataire(nom_cle="t-inconnu", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    return C.AutoriteClientsHub(tmp_path, sig, RES, ISS)


def _client_avec_jeton(a):
    c, _ = a.inscrire({"redirect_uris": ["http://localhost:1/callback"], "client_name": "CC"})
    did, _, _, _ = a.demander_autorisation({"response_type": "code", "client_id": c["client_id"], "redirect_uri": REDIR,
                                            "code_challenge": DEFI, "code_challenge_method": "S256", "resource": RES})
    code = parse_qs(urlsplit(a.accorder(did, identite="OAUTH_" + c["client_id"], ring=1)).query)["code"][0]
    _, j = a.jeton({"grant_type": "authorization_code", "code": code, "redirect_uri": REDIR,
                    "client_id": c["client_id"], "code_verifier": VERIF, "resource": RES})
    return c, j


def test_client_actif_accepte(autorite):
    _, j = _client_avec_jeton(autorite)
    charge, motif = autorite.verifier_acces(j["access_token"])
    assert motif is None and charge is not None


def test_client_absent_du_registre_refuse(autorite):
    c, j = _client_avec_jeton(autorite)
    autorite._clients.pop(c["client_id"])          # retire hors revocation (fichier edite, registre perdu...)
    charge, motif = autorite.verifier_acces(j["access_token"])
    assert charge is None and motif == "client inconnu"


def test_client_d_etat_inconnu_refuse(autorite):
    c, j = _client_avec_jeton(autorite)
    rec = autorite._clients[c["client_id"]]
    for k in ("statut", "client_id_issued_at", "expire_le"):
        rec.pop(k, None)
    autorite._preinscrits.discard(c["client_id"]) if hasattr(autorite._preinscrits, "discard") else None
    charge, motif = autorite.verifier_acces(j["access_token"])
    assert charge is None and motif == "client inconnu"

"""NR 21/11 -- duree de vie ABSOLUE des familles de renouvellement (consigne S3, re-consentement periodique).

Constat : un renouvellement ne perissait jamais (chaque rotation repart a 30 jours) ; un client consenti le 3/11 se
reconnectait le 21/11 sans nouvelle fenetre. Regle : au-dela de NOKIDO_OAUTH_FAMILLE_MAX_S (defaut 7 jours), le
renouvellement d'une famille repond invalid_grant et la famille est close ; le client repasse par /oauth/authorize.

Conformite : RFC 9700 §4.14.2 (duree bornee des refresh tokens d'un client public) ; RFC 6749 §5.2 (invalid_grant,
HTTP 400) ; RFC 7009 (une famille close n'emet plus ; revocation idempotente).
"""
import base64
import hashlib
import json
import logging
from urllib.parse import parse_qs, urlsplit

import pytest

from app import forge_oauth_clients as C
from app import forge_signature_hub as S

RES, ISS = "http://127.0.0.1:8766/mcp", "http://127.0.0.1:8766"
VERIF = "d" * 50
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIF.encode()).digest()).rstrip(b"=").decode()
REDIR = "http://localhost:40999/callback"
JOUR = 86400


class Horloge:
    def __init__(self, t0):
        self.t = float(t0)

    def __call__(self):
        return self.t


@pytest.fixture(autouse=True)
def _sans_env(monkeypatch):
    monkeypatch.delenv("NOKIDO_OAUTH_FAMILLE_MAX_S", raising=False)


def _autorite(tmp_path, horloge):
    coffre = {}
    sig = S.obtenir_signataire(nom_cle="t-fam-duree", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    return C.AutoriteClientsHub(tmp_path, sig, RES, ISS, horloge=horloge)


def _connexion(a):
    """Consentement initial : code -> premier jeton (naissance de la famille)."""
    c, _ = a.inscrire({"redirect_uris": ["http://localhost:1/callback"], "client_name": "CC"})
    did, _, _, _ = a.demander_autorisation({"response_type": "code", "client_id": c["client_id"], "redirect_uri": REDIR,
                                            "code_challenge": DEFI, "code_challenge_method": "S256", "resource": RES})
    code = parse_qs(urlsplit(a.accorder(did, identite="OAUTH_" + c["client_id"], ring=1)).query)["code"][0]
    _, j = a.jeton({"grant_type": "authorization_code", "code": code, "redirect_uri": REDIR,
                    "client_id": c["client_id"], "code_verifier": VERIF, "resource": RES})
    return c, j


def _renouveler(a, c, jeton):
    return a.jeton({"grant_type": "refresh_token", "refresh_token": jeton, "client_id": c["client_id"]})


def test_renouvellement_a_j6_accepte(tmp_path):
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, h)
    c, j = _connexion(a)
    h.t += 6 * JOUR
    st, r = _renouveler(a, c, j["refresh_token"])
    assert st == 200 and "access_token" in r and "refresh_token" in r


def test_renouvellement_a_j8_refuse_et_famille_close(tmp_path):
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, h)
    c, j = _connexion(a)
    h.t += 6 * JOUR
    st, r = _renouveler(a, c, j["refresh_token"])
    assert st == 200
    suivant = r["refresh_token"]
    h.t += 2 * JOUR                                                    # J+8 depuis la naissance
    st, e = _renouveler(a, c, suivant)
    assert st == 400 and e["error"] == "invalid_grant"                 # RFC 6749 §5.2 : 400, pas 401
    assert set(e) <= {"error", "error_description"}
    assert "re-autorisation" in e.get("error_description", "")
    # famille close : le dernier renouvellement ne ressuscite plus, meme dans la fenetre
    st2, e2 = _renouveler(a, c, suivant)
    assert st2 == 400 and e2["error"] == "invalid_grant"


def test_famille_close_n_emet_plus_et_acces_refuse(tmp_path):
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, h)
    c, j = _connexion(a)
    h.t += 8 * JOUR
    assert _renouveler(a, c, j["refresh_token"])[0] == 400
    assert a.verifier_acces(j["access_token"])[0] is None              # l'octroi est revoque (fam)


def test_revocation_d_une_famille_close_reste_idempotente(tmp_path):
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, h)
    c, j = _connexion(a)
    h.t += 8 * JOUR
    _renouveler(a, c, j["refresh_token"])
    assert a.revoquer({"token": j["refresh_token"], "client_id": c["client_id"]}) == (200, {})
    assert a.revoquer({"token": j["refresh_token"], "client_id": c["client_id"]}) == (200, {})


def test_famille_heritee_sans_date_est_datee_a_la_premiere_vue(tmp_path):
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, h)
    c, j = _connexion(a)
    # simule un etat d'avant la regle : aucune date de naissance persistee pour cette famille
    fichier = tmp_path / "familles_nees.json"
    if fichier.exists():
        fichier.unlink()
    a._familles_nees.clear()
    h.t += 3 * JOUR
    st, r = _renouveler(a, c, j["refresh_token"])                      # premiere vue : datee a J+3, pas refusee
    assert st == 200
    h.t += 6 * JOUR                                                    # J+9 absolu, J+6 depuis la premiere vue
    assert _renouveler(a, c, r["refresh_token"])[0] == 200
    h.t += 2 * JOUR                                                    # J+8 depuis la premiere vue
    assert _renouveler(a, c, r["refresh_token"])[0] == 400


def test_variable_d_environnement_respectee(tmp_path, monkeypatch):
    monkeypatch.setenv("NOKIDO_OAUTH_FAMILLE_MAX_S", str(2 * JOUR))
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, h)
    c, j = _connexion(a)
    h.t += 3 * JOUR
    assert _renouveler(a, c, j["refresh_token"])[0] == 400


def test_journal_une_ligne_sans_valeur_de_jeton(tmp_path, caplog):
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, h)
    c, j = _connexion(a)
    h.t += 8 * JOUR
    with caplog.at_level(logging.WARNING):
        _renouveler(a, c, j["refresh_token"])
    lignes = [r.getMessage() for r in caplog.records if "famille" in r.getMessage()]
    assert len(lignes) == 1
    assert j["refresh_token"] not in lignes[0] and j["access_token"] not in lignes[0]


def test_jetons_d_acces_inchanges(tmp_path):
    h = Horloge(1_000_000)
    a = _autorite(tmp_path, h)
    c, j = _connexion(a)
    assert j["expires_in"] == C.DUREE_ACCES_S
    assert C.DUREE_ACCES_S == 3600

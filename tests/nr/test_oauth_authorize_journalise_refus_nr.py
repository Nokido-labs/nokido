"""NR : /oauth/authorize journalise chaque demande et chaque refus, sans secret (code_challenge, state complet)."""
import base64
import hashlib
import logging

import pytest

from app import forge_oauth_clients as C
from app import forge_oauth_route as R
from app import forge_signature_hub as S

ID = "nkc_mammouth_code"
REDIR = "http://127.0.0.1:19876/mcp/oauth/callback"
RES = "http://127.0.0.1:8766/mcp"
ISS = "http://127.0.0.1:8766"
DEFI = base64.urlsafe_b64encode(hashlib.sha256(b"j" * 64).digest()).rstrip(b"=").decode()
STATE = "etat-secret-xyz-123"


@pytest.fixture
def autorite(tmp_path):
    coffre = {}
    sig = S.obtenir_signataire(nom_cle="test-journal", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    return C.AutoriteClientsHub(tmp_path, sig, RES, ISS, horloge=lambda: 1_800_000_000.0)


def _p(**sur):
    p = {"response_type": "code", "client_id": ID, "redirect_uri": REDIR, "code_challenge": DEFI,
         "code_challenge_method": "S256", "resource": RES, "scope": "mcp:hub", "state": STATE}
    p.update(sur)
    return p


def _lignes(caplog):
    return [r for r in caplog.records if "[oauth-authorize]" in r.getMessage()]


def test_demande_valide_journalisee(autorite, caplog):
    caplog.set_level(logging.INFO)
    ident, err, _, _ = autorite.demander_autorisation(_p())
    assert err is None and ident
    l = _lignes(caplog)
    assert len(l) == 1 and l[0].levelno == logging.INFO
    m = l[0].getMessage()
    assert "resultat=DEMANDE_OUVERTE" in m and "client=Mammouth Code" in m and "redirect=" + REDIR in m


def test_resource_differente_refus(autorite, caplog):
    caplog.set_level(logging.INFO)
    _, err, _, _ = autorite.demander_autorisation(_p(resource="http://autre.example/mcp"))
    assert err
    l = _lignes(caplog)
    assert len(l) == 1 and l[0].levelno == logging.WARNING
    assert "resultat=refus:%s" % err in l[0].getMessage()
    assert "resource=http://autre.example/mcp" in l[0].getMessage()


def test_redirect_non_inscrite_refus(autorite, caplog):
    caplog.set_level(logging.INFO)
    _, err, _, _ = autorite.demander_autorisation(_p(redirect_uri="http://127.0.0.1:1/x"))
    assert err
    l = _lignes(caplog)
    assert len(l) == 1 and "resultat=refus:%s" % err in l[0].getMessage()


def test_aucun_secret(autorite, caplog):
    caplog.set_level(logging.INFO)
    autorite.demander_autorisation(_p())
    autorite.demander_autorisation(_p(resource="http://autre.example/mcp"))
    l = _lignes(caplog)
    assert len(l) == 2
    for r in l:
        assert DEFI not in r.getMessage() and STATE not in r.getMessage()

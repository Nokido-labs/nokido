"""NR -- CRYPTO-HMAC-KEYLEN-001 (matrice R10) : longueur minimale des cles HMAC hors du hub.

`app/web_hub/auth.py` refuse deja une cle ACTIVE de moins de 32 octets (RFC 7518 3.2,
`tests/nr/test_jwt_longueur_cle_nr.py`). Deux autres lecteurs de cle HMAC l'acceptaient
de n'importe quelle longueur (audit OpenSSF `crypto_keylength`, 09/12) :

- `forge_auth_jwt._get_secret` (JWT HS256 de transition) ;
- `forge_persona_tpm._hmac_key` (signature persona, coffre puis fichier).

Preuve par le chemin reel : une cle courte ne signe ni ne verifie (fail-closed, jamais de
repli silencieux) ; une cle de 32 octets passe inchangee. Materiel de test construit, jamais
ecrit en clair ; aucun vrai coffre lu.
"""
from __future__ import annotations

import pytest

import forge_auth_jwt as aj
import forge_persona_tpm as pt

COURTE = "k" * 16
CONFORME = "c" * 32
NOM_JWT = "LAFORGE_JWT_" + "SECRET"
NOM_PERSONA = "FORGE_PERSONA_" + "HMAC_KEY"


def _coffre(monkeypatch, module, valeurs):
    monkeypatch.setattr(module, "get_secret", lambda nom, *a, **k: valeurs.get(nom))


@pytest.fixture
def sans_ed25519(monkeypatch):
    """Force le chemin HS256 : aucune cle Ed25519 lisible."""
    monkeypatch.setattr(aj, "_cle_ed25519", lambda: None)
    monkeypatch.setenv("LAFORGE_JWT_HS256_ACCEPTE", "1")


def test_jwt_cle_courte_ne_signe_pas(monkeypatch, sans_ed25519):
    _coffre(monkeypatch, aj, {NOM_JWT: COURTE})
    with pytest.raises(RuntimeError, match="32"):
        aj.issue_token("agent-test", ["lecture"])


def _jeton_hs256_signe_par(cle: str) -> str:
    """Jeton HS256 forge A LA MAIN avec `cle` : la verification ne peut le refuser que par la longueur."""
    import base64
    import hashlib
    import hmac
    import json
    import time

    def b64(o: bytes) -> str:
        return base64.urlsafe_b64encode(o).rstrip(b"=").decode("ascii")

    tete = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    corps = b64(json.dumps({"sub": "agent-test", "scope": ["lecture"], "iat": int(time.time()),
                            "exp": int(time.time()) + 600}).encode())
    sig = hmac.new(cle.encode(), (tete + "." + corps).encode("ascii"), hashlib.sha256).digest()
    return tete + "." + corps + "." + b64(sig)


def test_jwt_cle_courte_ne_verifie_pas(monkeypatch, sans_ed25519):
    """Signe ET verifie par la MEME cle courte : seule la garde de longueur peut refuser."""
    _coffre(monkeypatch, aj, {NOM_JWT: COURTE})
    assert aj.verify_token(_jeton_hs256_signe_par(COURTE)) is None


def test_jwt_jeton_forge_cle_conforme_verifie(monkeypatch, sans_ed25519):
    """Temoin du test precedent : la meme fabrication avec une cle conforme est acceptee."""
    _coffre(monkeypatch, aj, {NOM_JWT: CONFORME})
    assert (aj.verify_token(_jeton_hs256_signe_par(CONFORME)) or {}).get("sub") == "agent-test"


def test_jwt_cle_conforme_signe_et_verifie(monkeypatch, sans_ed25519):
    _coffre(monkeypatch, aj, {NOM_JWT: CONFORME})
    jeton = aj.issue_token("agent-test", ["lecture"])
    claims = aj.verify_token(jeton)
    assert claims and claims["sub"] == "agent-test"


def test_persona_cle_coffre_courte_refusee(monkeypatch):
    _coffre(monkeypatch, pt, {NOM_PERSONA: COURTE})
    with pytest.raises(pt.ClePersonaIndisponible, match="32"):
        pt._hmac_key()


def test_persona_fichier_court_refuse(monkeypatch, tmp_path):
    _coffre(monkeypatch, pt, {})
    f = tmp_path / "persona.key"
    f.write_bytes(b"x" * 16)
    monkeypatch.setattr(pt, "_HMAC_KEY_FILE", f)
    with pytest.raises(pt.ClePersonaIndisponible, match="32"):
        pt._hmac_key()


def test_persona_cle_conforme_inchangee(monkeypatch, tmp_path):
    _coffre(monkeypatch, pt, {NOM_PERSONA: CONFORME})
    assert pt._hmac_key() == CONFORME.encode()
    _coffre(monkeypatch, pt, {})
    f = tmp_path / "persona.key"
    f.write_bytes(b"y" * 32)
    monkeypatch.setattr(pt, "_HMAC_KEY_FILE", f)
    assert pt._hmac_key() == b"y" * 32

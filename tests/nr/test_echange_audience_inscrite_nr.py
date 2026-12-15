"""NR IDN-DELEG-001 (13/12) : l'audience controlee par l'echange RFC 8693 est inscrite dans le jeton emis.
Avant : `echanger` verifiait `audience` contre la politique puis `emettre_jeton_lie` l'oubliait (jeton sans `aud`,
rejouable aupres de tout service qui accepte le type). Passe par `echanger`, le vrai point d'entree."""
from cryptography.hazmat.primitives.asymmetric import ec

from app import forge_dpop
from app import forge_token_exchange as tx

SECRET = b"s" * 32
NOW = 1_797_140_000.0
POLITIQUE = {"JOB_ID": {"ring": 3, "audiences": ["nokido-hub"], "scopes": ["task:status"]}}


def _echange(audience):
    sujet = tx.emettre_jeton_job("j1", "JOB_ID", 300, SECRET, NOW, ["task:status"])
    jwk = forge_dpop.jwk_public(ec.generate_private_key(ec.SECP256R1()))
    return tx.echanger(tx.GRANT_TYPE, sujet, tx.TYPE_JOB, "j1", audience, "task:status", jwk, POLITIQUE,
                       SECRET, mode="enforce", now=NOW)


def test_audience_autorisee_inscrite_dans_le_jeton():
    r = _echange("nokido-hub")
    assert r["ok"] is True, r
    charge = tx.lire_jeton(r["corps"]["access_token"], SECRET, NOW)
    assert charge is not None, "jeton emis illisible"
    assert charge.get("aud") == "nokido-hub"


def test_audience_hors_politique_refusee_sans_jeton():
    r = _echange("autre-service")
    assert r["ok"] is False
    assert r["corps"]["error"] == "invalid_target"
    assert "access_token" not in r["corps"]

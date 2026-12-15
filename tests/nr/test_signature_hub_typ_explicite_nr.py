"""NR 13/12 -- PRV-001-TYP (docs/ci/SPEC_PROVENANCE_BOUT_EN_BOUT_2026-12-13.md §3 bis) : `typ` JWS explicite, EXIGE.

RFC 8725 §3.11 : deux sortes de JWT signes par la MEME cle (jeton d'acces OAuth `at+jwt`, preuve CI
`nokido-ci-proof+jwt`) doivent etre distinguables, sinon l'une se presente comme l'autre. Avant ce correctif,
`verifier_jws` ne lisait pas `typ` : une preuve CI signee par l'identite HUB passait pour un jeton d'acces.
Les appelants existants (forge_oauth_clients : emission l.1082, revocation l.1198) gardent `at+jwt` par defaut.
"""
import base64
import json

import pytest

from app import forge_signature_hub as S

CI = "nokido-ci-proof+jwt"


@pytest.fixture
def sig():
    coffre = {}
    return S.obtenir_signataire(nom_cle="nokido-hub-test-typ", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


def _entete(jeton):
    return json.loads(base64.urlsafe_b64decode(jeton.split(".")[0] + "=="))


def test_typ_explicite_ecrit_dans_l_entete(sig):
    assert _entete(S.emettre_jws({"sha": "a"}, sig, typ=CI))["typ"] == CI


def test_preuve_ci_refusee_comme_jeton_d_acces(sig):
    jwks = {sig.kid: sig.jwk_publique()}
    charge, motif = S.verifier_jws(S.emettre_jws({"sub": "admin"}, sig, typ=CI), jwks)
    assert charge is None and "typ" in motif, motif


def test_jeton_d_acces_refuse_comme_preuve_ci(sig):
    jwks = {sig.kid: sig.jwk_publique()}
    charge, motif = S.verifier_jws(S.emettre_jws({"sub": "x"}, sig), jwks, typ_attendu=CI)
    assert charge is None and "typ" in motif, motif


def test_preuve_ci_acceptee_avec_son_typ(sig):
    jwks = {sig.kid: sig.jwk_publique()}
    assert S.verifier_jws(S.emettre_jws({"sha": "a"}, sig, typ=CI), jwks, typ_attendu=CI) == ({"sha": "a"}, None)


def test_appelants_existants_inchanges(sig):
    jeton = S.emettre_jws({"sub": "c"}, sig)
    assert _entete(jeton)["typ"] == "at+jwt"
    assert S.verifier_jws(jeton, {sig.kid: sig.jwk_publique()}) == ({"sub": "c"}, None)

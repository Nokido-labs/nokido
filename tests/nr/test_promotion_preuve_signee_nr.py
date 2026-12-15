"""NR 15/12 -- FERMETURE_167 lot 1 : la promotion exige une preuve CI SIGNEE (PRV-001) ET certifiee.

Juge unique `dist_promotion.certifications` : `_signature` (JWS `ci_proof.jws`, cle du JWKS versionne,
`forge_ci_proof.verifier_signature`, octets juges = octets signes, sha promu) PUIS `_juge` (`certifie()`).
Ici `_juge` est une doublure VRAIE : la condition testee est la signature, avec une vraie cle ES256 de test.
Refus attendus : JWS absent, signature alteree, cle inconnue, autre sha, JSON modifie apres signature.
"""
# pylint: disable=missing-function-docstring,redefined-outer-name,protected-access
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(os.environ.get("NR_RACINE_CODE") or Path(__file__).resolve().parents[2])
SHA = "23c70e225a81ca6dfa21baa16d9ed107aac72449"
AUTRE = "5b47ca94891c" + "0" * 28


@pytest.fixture
def env(monkeypatch):
    for sous in ("app", "tools"):
        monkeypatch.syspath_prepend(str(ROOT / sous))
    import forge_ci_proof as P
    S = P._signature_hub()
    spec = importlib.util.spec_from_file_location("dist_promotion_sig_nr", ROOT / "tools" / "dist_promotion.py")
    dp = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "dist_promotion_sig_nr", dp)
    spec.loader.exec_module(dp)
    dp._juge = lambda j: (True, "doublure : la signature est la condition testee")
    coffre = {}
    s = S.obtenir_signataire(nom_cle="nr_promo_sig", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    monkeypatch.setattr(P, "jwks_versionne", lambda *a, **k: {s.kid: s.jwk_publique()})
    return dp, P, S, s


def _preuve(tmp_path, env, sha=SHA, signer=True, cle=None):
    _dp, P, S, s = env
    art = tmp_path / "ci-reference-essai" / "artefacts"
    art.mkdir(parents=True)
    octets = json.dumps({"target_sha": sha[:12], "observed_head": sha, "non_couvert": []}).encode()
    (art / "ci_proof.json").write_bytes(octets)
    if signer:
        jeton = S.emettre_jws(P.charge_signee(json.loads(octets), octets, "INCHANGE"), cle or s, typ=P.TYP_PREUVE)
        (art / "ci_proof.jws").write_text(jeton, encoding="utf-8")
    return art


def _admis(dp, tmp_path, sha=SHA):
    return [Path(c).resolve() for c in dp.certifications(sha, tmp_path)]


def test_preuve_signee_et_certifiee_du_bon_sha_admise(env, tmp_path):
    art = _preuve(tmp_path, env)
    assert art.resolve() in _admis(env[0], tmp_path)


def test_jws_absent_refuse_meme_certifiee(env, tmp_path, capsys):
    _preuve(tmp_path, env, signer=False)
    assert _admis(env[0], tmp_path) == []
    assert "ci_proof.jws absent" in capsys.readouterr().out


def test_signature_alteree_refusee(env, tmp_path):
    art = _preuve(tmp_path, env)
    jws = (art / "ci_proof.jws").read_text(encoding="utf-8")
    t, c, sig = jws.split(".")
    (art / "ci_proof.jws").write_text("%s.%s.%s" % (t, c, ("A" if sig[0] != "A" else "B") + sig[1:]), encoding="utf-8")
    assert _admis(env[0], tmp_path) == []


def test_cle_inconnue_refusee(env, tmp_path):
    _dp, _P, S, _s = env
    coffre = {}
    intruse = S.obtenir_signataire(nom_cle="nr_intruse", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)
    _preuve(tmp_path, env, cle=intruse)
    assert _admis(env[0], tmp_path) == []


def test_jws_d_un_autre_sha_refuse(env, tmp_path):
    _dp, P, S, s = env
    art = _preuve(tmp_path, env)
    octets = (art / "ci_proof.json").read_bytes()
    m = dict(json.loads(octets), observed_head=AUTRE)
    jeton = S.emettre_jws(dict(P.charge_signee(m, octets, "INCHANGE")), s, typ=P.TYP_PREUVE)
    (art / "ci_proof.jws").write_text(jeton, encoding="utf-8")
    assert _admis(env[0], tmp_path) == []


def test_json_modifie_apres_signature_refuse(env, tmp_path):
    art = _preuve(tmp_path, env)
    j = json.loads((art / "ci_proof.json").read_bytes())
    j["ajout"] = "apres signature"
    (art / "ci_proof.json").write_text(json.dumps(j), encoding="utf-8")
    assert _admis(env[0], tmp_path) == []


def test_jwks_vide_refuse_tout(env, tmp_path, monkeypatch):
    _preuve(tmp_path, env)
    monkeypatch.setattr(env[1], "jwks_versionne", lambda *a, **k: {})
    assert _admis(env[0], tmp_path) == []


def test_signee_mais_non_certifiee_refusee(env, tmp_path):
    _preuve(tmp_path, env)
    env[0]._juge = lambda j: (False, "doublure : non certifiee")
    assert _admis(env[0], tmp_path) == []

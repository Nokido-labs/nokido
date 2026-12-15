"""NR 13/12 -- PRV-001-PUB : la cle publique HUB versionnee (config/ci/hub_jwks.json) verifie les preuves hors du hub.

`forge_ci_proof.jwks_versionne()` rend {kid: jwk} ; un `kid` qui n'est pas l'empreinte RFC 7638 de SA cle est refuse
(sinon on substitue une cle sous un kid connu) ; un fichier illisible rend {} (aucune cle => aucune preuve acceptee).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_ci_proof as P  # noqa: E402
from app import forge_signature_hub as S  # noqa: E402

VERSIONNE = Path(__file__).resolve().parents[2] / "config" / "ci" / "hub_jwks.json"


def _sig(nom):
    coffre = {}
    return S.obtenir_signataire(nom_cle=nom, tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


def test_le_fichier_versionne_est_coherent():
    cles = P.jwks_versionne(VERSIONNE)
    assert len(cles) == 1, cles
    kid, jwk = next(iter(cles.items()))
    assert kid == S.empreinte_jwk(jwk) and "d" not in jwk


def test_kid_falsifie_refuse(tmp_path):
    s, autre = _sig("a"), _sig("b")
    f = tmp_path / "jwks.json"
    f.write_text(json.dumps({"keys": [dict(autre.jwk_publique(), kid=s.kid)]}), encoding="utf-8")
    assert P.jwks_versionne(f) == {}


def test_preuve_verifiee_avec_la_cle_versionnee(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "certifie", lambda m, exiger=(): (True, "ok"))
    s = _sig("a")
    f = tmp_path / "jwks.json"
    f.write_text(json.dumps({"keys": [dict(s.jwk_publique(), kid=s.kid)]}), encoding="utf-8")
    preuve = tmp_path / "ci_proof.json"
    preuve.write_text(json.dumps({"target_sha": "x"}), encoding="utf-8")
    jeton, _ = P.signer(preuve, s, arbre="INCHANGE")
    assert P.verifier_signature(preuve, jeton, P.jwks_versionne(f))[1] is None


def test_fichier_illisible_aucune_cle(tmp_path):
    assert P.jwks_versionne(tmp_path / "absent.json") == {}

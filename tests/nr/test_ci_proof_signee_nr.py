"""NR 13/12 -- PRV-001 (docs/ci/SPEC_PROVENANCE_BOUT_EN_BOUT_2026-12-13.md §3 bis) : preuve CI SIGNEE.

Le signataire (plan de controle) REVERIFIE avant de signer : `certifie(m)` (juge unique, point d'injection des NR)
et arbre `INCHANGE` ; la charge est liee aux OCTETS de ci_proof.json (sha256) ; `typ` = nokido-ci-proof+jwt.
Criteres d'acceptation : un octet modifie => refus ; autre cle => refus ; jeton d'acces => refus ; preuve non
certifiee ou arbre modifie => aucune signature, motif nomme.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_ci_proof as P  # noqa: E402
from app import forge_signature_hub as S

M = {"schema_version": 1, "target_sha": "4cc06d36f" + "0" * 31, "observed_head": "4cc06d36f" + "0" * 31,
     "observed_tree": "t" * 40, "certification_state": "SUITE_COMPLETE", "test_plan_hash": "p",
     "ci_contract_hash": "c", "environment_fingerprint": "e", "dependency_lock_hash": "l", "execution_id": "job_x"}


def _sig(nom):
    coffre = {}
    return S.obtenir_signataire(nom_cle=nom, tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


@pytest.fixture
def preuve(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "certifie", lambda m, exiger=(): (True, "ok"))
    f = tmp_path / "ci_proof.json"
    f.write_text(json.dumps(M, indent=2), encoding="utf-8")
    return f


def test_aller_retour_lie_sha_verdict_et_octets(preuve):
    s = _sig("hub-a")
    jeton, motif = P.signer(preuve, s, arbre="INCHANGE")
    assert jeton and motif is None, motif
    charge, motif = P.verifier_signature(preuve, jeton, {s.kid: s.jwk_publique()})
    assert motif is None, motif
    assert charge["sha"] == M["target_sha"] and charge["verdict"] == "SUITE_COMPLETE"
    assert charge["arbre"] == "INCHANGE" and len(charge["proof_sha256"]) == 64


def test_un_octet_modifie_refuse(preuve):
    s = _sig("hub-a")
    jeton, _ = P.signer(preuve, s, arbre="INCHANGE")
    preuve.write_bytes(preuve.read_bytes().replace(b"SUITE_COMPLETE", b"SUITE_COMPLETF"))
    charge, motif = P.verifier_signature(preuve, jeton, {s.kid: s.jwk_publique()})
    assert charge is None and "sha256" in motif, motif


def test_autre_cle_refusee(preuve):
    s, autre = _sig("hub-a"), _sig("hub-b")
    jeton, _ = P.signer(preuve, s, arbre="INCHANGE")
    charge, motif = P.verifier_signature(preuve, jeton, {s.kid: autre.jwk_publique()})
    assert charge is None, motif


def test_jeton_d_acces_refuse_comme_preuve(preuve):
    s = _sig("hub-a")
    jeton, _ = P.signer(preuve, s, arbre="INCHANGE")
    charge = S.verifier_jws(jeton, {s.kid: s.jwk_publique()}, typ_attendu=P.TYP_PREUVE)[0]
    acces = S.emettre_jws(charge, s)
    assert P.verifier_signature(preuve, acces, {s.kid: s.jwk_publique()})[0] is None


def test_preuve_non_certifiee_jamais_signee(preuve, monkeypatch):
    monkeypatch.setattr(P, "certifie", lambda m, exiger=(): (False, "lock absent"))
    jeton, motif = P.signer(preuve, _sig("hub-a"), arbre="INCHANGE")
    assert jeton is None and "lock absent" in motif, motif


@pytest.mark.parametrize("arbre", ["MODIFIE", "NON_MESURE", None])
def test_arbre_non_inchange_jamais_signe(preuve, arbre):
    jeton, motif = P.signer(preuve, _sig("hub-a"), arbre=arbre)
    assert jeton is None and "arbre" in motif, motif

"""NR OpenVEX 0.2 + tri SAST (LOT C4 : VEX-GEN, STATUT, JUSTIF, SUJET, SIGN, FRAIS, CONSO, SAST-FLUX-002)."""
from __future__ import annotations

import base64
import datetime
import hashlib
import io
import json
import os
import tarfile
from pathlib import Path

import pytest

import tools.forge_release_assets as fra
from tools.forge_release_assets import (
    OPENVEX_CONTEXT,
    charger_justifications_vex,
    charger_tri_sast,
    ecrire_vex_lot,
    executer_scan_pip_audit,
    extraire_alertes_sast,
    extraire_vulnerabilites_pip_audit,
    generer_document_openvex,
    generer_vex_release,
    signataire_vex_depuis_pem,
    signer_document_vex,
    verifier_document_openvex,
    verifier_egalite_sujet_vex_provenance,
    verifier_fraicheur_vex,
    verifier_lot,
    verifier_signature_vex,
    verifier_tri_sast,
)

SHA = hashlib.sha256(b"artefact factice").hexdigest()


def test_openvex_document_vide_valide_si_aucune_vulnerabilite():
    doc = generer_document_openvex("0.24.0", [], product_sha256=SHA)
    assert doc["@context"] == OPENVEX_CONTEXT
    assert doc["version"] == 1
    assert doc["statements"] == []
    assert verifier_document_openvex(doc) == []


def test_openvex_vulnerabilite_sans_entree_sort_under_investigation():
    vulns = [{"id": "PYSEC-2026-2447", "package": "DiskCache", "version": "5.6.3"}]
    doc = generer_document_openvex("0.24.0", vulns, justifications={}, product_sha256=SHA)
    assert len(doc["statements"]) == 1
    stmt = doc["statements"][0]
    assert stmt["status"] == "under_investigation"
    assert stmt["products"][0]["identifiers"]["purl"] == "pkg:pypi/nokido@0.24.0"
    assert stmt["subcomponents"][0]["identifiers"]["purl"] == "pkg:pypi/diskcache@5.6.3"
    assert verifier_document_openvex(doc) == []


def test_openvex_not_affected_sans_justification_refuse():
    vulns = [{"id": "CVE-2026-0001", "package": "aiohttp", "version": "3.14.4"}]
    justifs = {"CVE-2026-0001": {"status": "not_affected"}}
    with pytest.raises(ValueError, match="Justification OpenVEX obligatoire"):
        generer_document_openvex("0.24.0", vulns, justifications=justifs, product_sha256=SHA)


def test_openvex_not_affected_avec_justification_valide():
    vulns = [{"id": "CVE-2026-0002", "package": "pillow", "version": "13.0.0"}]
    justifs = {
        "CVE-2026-0002": {
            "status": "not_affected",
            "justification": "vulnerable_code_not_in_execute_path",
            "proof": "app/forge_media.py:42",
        }
    }
    doc = generer_document_openvex("0.24.0", vulns, justifications=justifs, product_sha256=SHA)
    stmt = doc["statements"][0]
    assert stmt["status"] == "not_affected"
    assert stmt["justification"] == "vulnerable_code_not_in_execute_path"
    assert "app/forge_media.py:42" in stmt["impact_statement"]
    assert stmt["products"][0]["hashes"]["sha-256"] == SHA
    assert verifier_document_openvex(doc, expected_sha256=SHA) == []
    assert verifier_document_openvex(doc, expected_sha256="autre") != []


def test_openvex_affected_sans_action_statement_refuse_par_verificateur():
    vulns = [{"id": "CVE-2026-0003", "package": "certifi", "version": "2026.10.19"}]
    justifs = {"CVE-2026-0003": {"status": "affected"}}
    doc = generer_document_openvex("0.24.0", vulns, justifications=justifs, product_sha256=SHA)
    erreurs = verifier_document_openvex(doc)
    assert any("action_statement" in e for e in erreurs)


def test_not_affected_sans_pointeur_de_preuve_refuse(tmp_path: Path):
    """VEX-JUSTIF-001 (revue 17/12) : justification normalisee ET pointeur de preuve."""
    toml_path = tmp_path / "vex_justifications.toml"
    toml_path.write_text(
        '[vulnerabilities."CVE-2026-7777"]\nstatus = "not_affected"\njustification = "component_not_present"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="preuve"):
        charger_justifications_vex(toml_path)
    with pytest.raises(ValueError, match="preuve"):
        generer_document_openvex(
            "0.24.0",
            [{"id": "CVE-2026-7777", "package": "foo", "version": "1.0.0"}],
            justifications={"CVE-2026-7777": {"status": "not_affected", "justification": "component_not_present"}},
            product_sha256=SHA,
        )


def test_id_du_document_ne_revendique_aucun_domaine():
    doc = generer_document_openvex("0.24.0", [], product_sha256=SHA)
    assert doc["@id"].startswith("urn:")


def test_sujet_sans_empreinte_sha256_valide_refuse():
    """VEX-SUJET-001 (17/12) : le produit est identifie par purl ET sha-256 (64 hex) ; absente ou mal formee -> refus."""
    for mauvaise in (None, "", "abc123", "Z" * 64):
        with pytest.raises(ValueError, match="VEX-SUJET-001"):
            generer_document_openvex("0.24.0", [], product_sha256=mauvaise)


def test_verificateur_refuse_un_produit_sans_empreinte():
    doc = generer_document_openvex(
        "0.24.0", [{"id": "CVE-2026-0004", "package": "foo", "version": "1.0.0"}], product_sha256=SHA)
    del doc["statements"][0]["products"][0]["hashes"]
    assert any("sha-256" in e for e in verifier_document_openvex(doc))


def test_ecrire_vex_lot_calcule_l_empreinte_depuis_l_artefact(tmp_path: Path):
    """VEX-SUJET-001 : l'empreinte vient des OCTETS de l'artefact publie, jamais d'une valeur saisie ; artefact absent -> refus."""
    art = tmp_path / "nokido-0.24.0-py3-none-any.whl"
    art.write_bytes(b"contenu du wheel")
    dest = ecrire_vex_lot(tmp_path, "0.24.0", [{"id": "CVE-2026-0005", "package": "foo", "version": "1.0"}],
                          artefact=art)
    data = json.loads(dest.read_text(encoding="utf-8"))
    attendu = hashlib.sha256(b"contenu du wheel").hexdigest()
    assert data["statements"][0]["products"][0]["hashes"]["sha-256"] == attendu
    with pytest.raises((FileNotFoundError, ValueError)):
        ecrire_vex_lot(tmp_path, "0.24.0", [], artefact=tmp_path / "absent.whl")


def test_ecrire_vex_lot_et_toml_suivi(tmp_path: Path):
    toml_path = tmp_path / "vex_justifications.toml"
    toml_path.write_text(
        '[vulnerabilities."CVE-2026-9999"]\n'
        'status = "not_affected"\n'
        'justification = "component_not_present"\n'
        'proof = "tests/nr/test_vex_openvex_generation_nr.py"\n',
        encoding="utf-8",
    )
    justifs = charger_justifications_vex(toml_path)
    assert "CVE-2026-9999" in justifs

    dest = ecrire_vex_lot(
        tmp_path,
        "0.24.0",
        [{"id": "CVE-2026-9999", "package": "foo", "version": "1.0.0"}],
        justifications_path=toml_path,
        artefact=toml_path,
    )
    assert dest.name == "nokido-0.24.0.vex.json"
    data = json.loads(dest.read_text(encoding="utf-8"))
    assert data["statements"][0]["status"] == "not_affected"


# --------------------------------------------------------------------------- LOT C4 : VEX-GEN-001 (scanner reel)


def _ecrire_locks_et_faux_pip_audit(racine: Path, rapports_par_lock: dict[str, dict]):
    for nom in rapports_par_lock:
        (racine / nom).write_text("diskcache==5.6.3\n", encoding="utf-8")

    def faux_executer(cmd, **_kw):
        lock_name = Path(cmd[cmd.index("-r") + 1]).name
        out_path = Path(cmd[cmd.index("-o") + 1])
        out_path.write_text(json.dumps(rapports_par_lock[lock_name]), encoding="utf-8")

        class R:
            returncode = 1
            stderr = ""

        return R()

    return faux_executer


def test_vex_gen_branche_pip_audit_dedoublonne_et_cite_le_scan(tmp_path: Path):
    """VEX-GEN-001 positif : nombre d'entrees VEX == identifiants distincts, scan date et cite."""
    rapports = {
        "requirements.txt": {
            "dependencies": [
                {"name": "diskcache", "version": "5.6.3", "vulns": [{"id": "PYSEC-2026-2447", "fix_versions": []}]},
                {"name": "aiohttp", "version": "3.14.4", "vulns": [{"id": "CVE-2026-1111", "fix_versions": ["3.15.0"]}]},
            ]
        },
        "requirements-ci.lock": {
            "dependencies": [
                {"name": "diskcache", "version": "5.6.3", "vulns": [{"id": "PYSEC-2026-2447", "fix_versions": []}]},
            ]
        },
    }
    executer = _ecrire_locks_et_faux_pip_audit(tmp_path, rapports)
    art = tmp_path / "nokido-0.24.0-py3-none-any.whl"
    art.write_bytes(b"wheel-bytes")
    out_dir = tmp_path / "lot"

    res = generer_vex_release(
        out_dir,
        "0.24.0",
        tmp_path,
        artefact=art,
        locks=("requirements.txt", "requirements-ci.lock"),
        executer=executer,
    )
    doc = res["doc"]
    assert len(doc["statements"]) == 2
    assert {s["vulnerability"]["name"] for s in doc["statements"]} == {"CVE-2026-1111", "PYSEC-2026-2447"}
    # Une faille avec fix_versions disponible sur PyPI reste under_investigation tant qu'elle n'est pas analysee.
    assert all(s["status"] == "under_investigation" for s in doc["statements"])
    assert doc["scanner"]["tool"] == "pip-audit"
    assert sorted(doc["scanner"]["locks"]) == ["requirements-ci.lock", "requirements.txt"]
    assert verifier_document_openvex(doc, expected_sha256=hashlib.sha256(b"wheel-bytes").hexdigest(),
                                     require_scanner=True) == []


def test_vex_gen_refuse_rapport_manquant_ou_paquet_saute(tmp_path: Path):
    """VEX-GEN-001 negatif : rapport absent/illisible, aucun lock ou skip_reason non resolu refuse (UNKNOWN != NO)."""
    with pytest.raises(ValueError, match="VEX-GEN-001"):
        executer_scan_pip_audit(tmp_path)
    with pytest.raises(ValueError, match="VEX-GEN-001"):
        extraire_vulnerabilites_pip_audit({})
    with pytest.raises(ValueError, match="VEX-GEN-001"):
        extraire_vulnerabilites_pip_audit({"requirements.txt": None})
    with pytest.raises(ValueError, match="non audite"):
        extraire_vulnerabilites_pip_audit({
            "requirements.txt": {"dependencies": [{"name": "torch", "skip_reason": "not found on PyPI"}]}
        })
    doc_sans_scan = generer_document_openvex("0.24.0", [], product_sha256=SHA)
    errs = verifier_document_openvex(doc_sans_scan, require_scanner=True)
    assert any("VEX-GEN-001" in e for e in errs)


# --------------------------------------------------------------------------- LOT C4 : VEX-SUJET-001 (provenance)


def test_vex_sujet_egalite_avec_provenance_slsa_et_manifeste(tmp_path: Path):
    """VEX-SUJET-001 positif et negatif : egalite du sha-256 VEX et du sujet de provenance (y compris VEX vide)."""
    doc = generer_document_openvex("0.24.0", [], product_sha256=SHA)
    prov_ok = {"subject": [{"name": "nokido-0.24.0-py3-none-any.whl", "digest": {"sha256": SHA}}]}
    assert verifier_egalite_sujet_vex_provenance(doc, prov_ok, artefact_name="nokido-0.24.0-py3-none-any.whl") == []
    assert verifier_document_openvex(doc, expected_sha256=SHA) == []

    autre_sha = hashlib.sha256(b"autre artefact").hexdigest()
    prov_ko = {"subject": [{"name": "nokido-0.24.0-py3-none-any.whl", "digest": {"sha256": autre_sha}}]}
    errs = verifier_egalite_sujet_vex_provenance(doc, prov_ko, artefact_name="nokido-0.24.0-py3-none-any.whl")
    assert len(errs) == 1 and "VEX-SUJET-001" in errs[0]
    assert any("subject sha-256" in e for e in verifier_document_openvex(doc, expected_sha256=autre_sha))

    # Negatif : statement produit d'un autre sha256 refuse meme si subject correspond
    doc_mixte = generer_document_openvex(
        "0.24.0",
        [{"id": "CVE-2026-0006", "package": "foo", "version": "1.0.0"}],
        product_sha256=SHA,
    )
    doc_mixte["statements"][0]["products"][0]["hashes"]["sha-256"] = autre_sha
    errs_mixte = verifier_egalite_sujet_vex_provenance(
        doc_mixte, prov_ok, artefact_name="nokido-0.24.0-py3-none-any.whl"
    )
    assert len(errs_mixte) == 1 and "VEX-SUJET-001" in errs_mixte[0]


# --------------------------------------------------------------------------- LOT C4 : VEX-SIGN-001


def _generer_pem_p256() -> bytes:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    cle = ec.generate_private_key(ec.SECP256R1())
    return cle.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def test_vex_sign_et_verification_par_cle_publique_seule():
    """VEX-SIGN-001 positif + negatifs : signature nokido-agent[bot] verifiable par cle publique seule."""
    pem = _generer_pem_p256()
    signataire = signataire_vex_depuis_pem(pem)
    pub_jwk = signataire.jwk_publique()
    assert "d" not in pub_jwk

    doc = generer_document_openvex(
        "0.24.0",
        [{"id": "PYSEC-2026-2447", "package": "diskcache", "version": "5.6.3"}],
        product_sha256=SHA,
    )
    enveloppe = signer_document_vex(doc, signataire)

    verifie, motif = verifier_signature_vex(enveloppe, pub_jwk)
    assert motif is None and verifie == doc

    # Negatif 1 : VEX retouche (1 champ modifie dans payload)
    tampered_doc = dict(doc, version=2)
    tampered_env = dict(
        enveloppe,
        payload=base64.b64encode(
            json.dumps(tampered_doc, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).decode("ascii"),
    )
    assert verifier_signature_vex(tampered_env, pub_jwk)[0] is None

    # Negatif 2 : mauvaise cle publique (tiers non autorise)
    autre_pub = signataire_vex_depuis_pem(_generer_pem_p256()).jwk_publique()
    assert verifier_signature_vex(enveloppe, autre_pub)[0] is None

    # Negatif 3 : confusion d'algorithme (none / HS256)
    for alg in ("none", "HS256"):
        bad_env = {
            "payloadType": enveloppe["payloadType"],
            "payload": enveloppe["payload"],
            "signatures": [dict(enveloppe["signatures"][0], alg=alg)],
        }
        res_bad, motif_bad = verifier_signature_vex(bad_env, pub_jwk)
        assert res_bad is None and "alg" in motif_bad

    # Negatif 4 : identite non release refusee
    doc_autre_auteur = generer_document_openvex("0.24.0", [], product_sha256=SHA, author="quelquun-d-autre")
    with pytest.raises(ValueError, match="VEX-SIGN-001"):
        signer_document_vex(doc_autre_auteur, signataire)


# --------------------------------------------------------------------------- LOT C4 : VEX-FRAIS-001


def test_vex_frais_detecte_lock_modifie_apres_generation(tmp_path: Path):
    """VEX-FRAIS-001 positif et negatif : lock modifie ou plus recent que le VEX -> NON CERTIFIANT."""
    rapports = {"requirements.txt": {"dependencies": [{"name": "diskcache", "version": "5.6.3", "vulns": []}]}}
    executer = _ecrire_locks_et_faux_pip_audit(tmp_path, rapports)
    art = tmp_path / "nokido-0.24.0.whl"
    art.write_bytes(b"art")
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    t0 = maintenant.isoformat()
    # Fixe le mtime du lock AVANT t0 pour la verification positive.
    ts_avant = (maintenant - datetime.timedelta(minutes=5)).timestamp()
    lock_file = tmp_path / "requirements.txt"
    os.utime(lock_file, (ts_avant, ts_avant))

    res = generer_vex_release(
        tmp_path / "lot",
        "0.24.0",
        tmp_path,
        artefact=art,
        locks=("requirements.txt",),
        executer=executer,
        timestamp=t0,
    )
    assert verifier_fraicheur_vex(res["doc"], tmp_path, lock_paths=[lock_file], vex_path=res["vex_path"]) == []

    # Cas negatif A : mtime du lock plus recent que le VEX (ex. regen lock sans regen VEX)
    ts_apres = (maintenant + datetime.timedelta(hours=1)).timestamp()
    os.utime(lock_file, (ts_apres, ts_apres))
    errs_mtime = verifier_fraicheur_vex(res["doc"], tmp_path, lock_paths=[lock_file], vex_path=res["vex_path"])
    assert errs_mtime and all("NON CERTIFIANT" in e and "VEX-FRAIS-001" in e for e in errs_mtime)

    # Cas negatif B : contenu du lock modifie apres generation du VEX
    lock_file.write_text("diskcache==5.6.3\nrequests==2.32.0\n", encoding="utf-8")
    errs_hash = verifier_fraicheur_vex(res["doc"], tmp_path, lock_paths=[lock_file], vex_path=res["vex_path"])
    assert errs_hash and any("NON CERTIFIANT" in e and "modifie" in e for e in errs_hash)


# --------------------------------------------------------------------------- LOT C4 : VEX-CONSO-001 (verifier_lot + CLI)


def _lot_minimal_valide(tmp_path: Path, version: str = "0.24.0"):
    lot_dir = tmp_path / "lot"
    lot_dir.mkdir(parents=True, exist_ok=True)
    code_tar = lot_dir / f"nokido-{version}-src.tar.gz"
    contenu = b"nokido\n"
    with tarfile.open(code_tar, "w:gz") as tf:
        info = tarfile.TarInfo(name=f"nokido-{version}/README.txt")
        info.size = len(contenu)
        tf.addfile(info, io.BytesIO(contenu))
    vendor_lock = lot_dir / "vendor.lock"
    vendor_lock.write_text("{}", encoding="utf-8")
    man = {
        "plateformes": {
            "linux-x64": [
                {"id": "code", "source": "construit", "construit": "code", "obligatoire": True},
                {"id": "vendor", "source": "construit", "construit": "vendor_lock", "obligatoire": True},
            ]
        },
        "packs": {},
    }
    fra.write_sha256sums(lot_dir, [code_tar, vendor_lock])
    fra.write_manifest(lot_dir, version, "alpha", [code_tar, vendor_lock])
    return lot_dir, code_tar, man


def test_verifier_lot_refuse_vex_affected_sans_action_et_accepte_lot_conforme(tmp_path: Path):
    """VEX-CONSO-001 positif et negatif : verifier_lot appelle verifier_document_openvex et refuse affected nu."""
    lot_dir, code_tar, man = _lot_minimal_valide(tmp_path)
    lock_file = tmp_path / "requirements.txt"
    lock_file.write_text("certifi==2026.10.19\n", encoding="utf-8")
    ts_avant = datetime.datetime(2026, 12, 16, 23, 0, 0, tzinfo=datetime.timezone.utc).timestamp()
    os.utime(lock_file, (ts_avant, ts_avant))

    pem = _generer_pem_p256()
    signataire = signataire_vex_depuis_pem(pem)
    scanner = {
        "tool": "pip-audit",
        "executed_at": "2026-12-17T00:00:00+00:00",
        "locks": {"requirements.txt": fra.sha256_file(lock_file)},
    }
    justifs_ok = tmp_path / "justifs_ok.toml"
    justifs_ok.write_text(
        '[vulnerabilities."CVE-2026-0003"]\n'
        'status = "affected"\n'
        'action_statement = "Mettre a jour certifi >= 2026.12.0"\n',
        encoding="utf-8",
    )
    ecrire_vex_lot(
        lot_dir,
        "0.24.0",
        [{"id": "CVE-2026-0003", "package": "certifi", "version": "2026.10.19"}],
        justifications_path=justifs_ok,
        artefact=code_tar,
        scanner=scanner,
        signataire=signataire,
        timestamp="2026-12-17T00:00:00+00:00",
    )
    ok_res = verifier_lot(
        lot_dir,
        "0.24.0",
        man,
        racine=tmp_path,
        packs_sources=False,
        exiger_vex=True,
        lock_paths=[lock_file],
        public_jwks=signataire.jwk_publique(),
    )
    assert ok_res["ok"] is True, ok_res["erreurs"]

    # Negatif : affected sans action_statement -> lot REFUSE
    justifs_ko = tmp_path / "justifs_ko.toml"
    justifs_ko.write_text('[vulnerabilities."CVE-2026-0003"]\nstatus = "affected"\n', encoding="utf-8")
    ecrire_vex_lot(
        lot_dir,
        "0.24.0",
        [{"id": "CVE-2026-0003", "package": "certifi", "version": "2026.10.19"}],
        justifications_path=justifs_ko,
        artefact=code_tar,
        scanner=scanner,
        signataire=signataire,
        timestamp="2026-12-17T00:00:00+00:00",
    )
    ko_res = verifier_lot(
        lot_dir,
        "0.24.0",
        man,
        racine=tmp_path,
        packs_sources=False,
        exiger_vex=True,
        lock_paths=[lock_file],
        public_jwks=signataire.jwk_publique(),
    )
    assert ko_res["ok"] is False
    assert any("action_statement" in e for e in ko_res["erreurs"])

    # Negatif : vex.json retouche (desynchronise de son enveloppe DSSE signee) -> lot REFUSE
    ecrire_vex_lot(
        lot_dir,
        "0.24.0",
        [{"id": "CVE-2026-0003", "package": "certifi", "version": "2026.10.19"}],
        justifications_path=justifs_ok,
        artefact=code_tar,
        scanner=scanner,
        signataire=signataire,
        timestamp="2026-12-17T00:00:00+00:00",
    )
    vex_path = lot_dir / "nokido-0.24.0.vex.json"
    vex_altere = json.loads(vex_path.read_text(encoding="utf-8"))
    vex_altere["version"] = 2
    vex_path.write_text(json.dumps(vex_altere, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    desync_res = verifier_lot(
        lot_dir,
        "0.24.0",
        man,
        racine=tmp_path,
        packs_sources=False,
        exiger_vex=True,
        lock_paths=[lock_file],
        public_jwks=signataire.jwk_publique(),
    )
    assert desync_res["ok"] is False
    assert any("VEX-SIGN-001" in e for e in desync_res["erreurs"])


def test_verifier_lot_refuse_vex_absent_quand_exige(tmp_path: Path):
    """VEX-CONSO-001 negatif : lot sans document VEX refuse lorsque exiger_vex=True."""
    lot_dir, _code_tar, man = _lot_minimal_valide(tmp_path)
    res = verifier_lot(lot_dir, "0.24.0", man, racine=tmp_path, packs_sources=False, exiger_vex=True)
    assert res["ok"] is False
    assert any("VEX-GEN-001" in e for e in res["erreurs"])


# --------------------------------------------------------------------------- LOT C4 : SAST-FLUX-002


def _sarif_exemple(level: str = "error", sec_sev: str = "8.5") -> dict:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "CodeQL",
                        "rules": [
                            {
                                "id": "py/command-line-injection",
                                "defaultConfiguration": {"level": level},
                                "properties": {"security-severity": sec_sev},
                            }
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": "py/command-line-injection",
                        "level": level,
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "app/forge_exec.py"},
                                    "region": {"startLine": 42},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_sast_flux_refuse_alerte_haute_non_triee_et_admet_tri_justifie(tmp_path: Path):
    """SAST-FLUX-002 positif et negatif : alerte haute non triee refuse la release ; tri avec preuve accepte."""
    tri_vide = tmp_path / "sast_tri_vide.toml"
    tri_vide.write_text("[alerts]\n", encoding="utf-8")
    sarif = _sarif_exemple(level="error", sec_sev="8.5")

    errs = verifier_tri_sast(sarif, tri_path=tri_vide)
    assert len(errs) == 1 and "SAST-FLUX-002" in errs[0]

    # Integration dans verifier_lot : une alerte haute non triee refuse le lot.
    lot_dir, _code_tar, man = _lot_minimal_valide(tmp_path)
    lot_ko = verifier_lot(
        lot_dir,
        "0.24.0",
        man,
        racine=tmp_path,
        packs_sources=False,
        sast_alerts=sarif,
        sast_tri_path=tri_vide,
    )
    assert lot_ko["ok"] is False and any("SAST-FLUX-002" in e for e in lot_ko["erreurs"])

    # Positif : alerte triee individuellement avec justification et pointeur de preuve.
    tri_ok = tmp_path / "sast_tri_ok.toml"
    tri_ok.write_text(
        '[alerts."py/command-line-injection@app/forge_exec.py:42"]\n'
        'status = "false_positive"\n'
        'justification = "Arguments passes en liste sans shell=True."\n'
        'proof = "app/forge_exec.py:40"\n',
        encoding="utf-8",
    )
    assert verifier_tri_sast(sarif, tri_path=tri_ok) == []
    lot_ok = verifier_lot(
        lot_dir,
        "0.24.0",
        man,
        racine=tmp_path,
        packs_sources=False,
        sast_alerts=sarif,
        sast_tri_path=tri_ok,
    )
    assert lot_ok["ok"] is True

    # Positif : alerte GitHub fermee (fixed) acceptee meme sans entree dans sast_tri.toml.
    gh_fixed = [{"number": 7, "state": "fixed", "rule": {"id": "py/sql-injection", "security_severity_level": "critical"}}]
    assert verifier_tri_sast(gh_fixed, tri_path=tri_vide) == []
    assert len(extraire_alertes_sast(sarif)) == 1


def test_sast_flux_refuse_exclusion_en_bloc_et_tri_sans_preuve(tmp_path: Path):
    """SAST-FLUX-002 negatif : jamais ignoree en bloc, et preuve/justification obligatoires."""
    for contenu in (
        '[alerts."*"]\nstatus = "dismissed"\njustification = "bloc"\nproof = "app/x.py:1"\n',
        '[alerts."all"]\nstatus = "dismissed"\njustification = "bloc"\nproof = "app/x.py:1"\n',
        '[alerts."py/sql-injection@app/db.py:10"]\nstatus = "false_positive"\njustification = "ok"\n',
        '[alerts."py/sql-injection@app/db.py:10"]\nstatus = "false_positive"\nproof = "app/db.py:10"\n',
    ):
        p = tmp_path / "bad_tri.toml"
        p.write_text(contenu, encoding="utf-8")
        with pytest.raises(ValueError, match="SAST-FLUX-002"):
            charger_tri_sast(p)


def test_cli_vex_release_et_verifier_sast(tmp_path: Path, monkeypatch):
    """Point d'entree reel main() : --vex-release et --verifier-sast en positif et negatif."""
    import sys

    (tmp_path / "requirements.txt").write_text("diskcache==5.6.3\n", encoding="utf-8")
    audit_dir = tmp_path / "_audit"
    audit_dir.mkdir()
    (audit_dir / "requirements.txt.json").write_text(
        json.dumps({"dependencies": [{"name": "diskcache", "version": "5.6.3", "vulns": [{"id": "PYSEC-2026-2447"}]}]}),
        encoding="utf-8",
    )
    art = tmp_path / "nokido-0.24.0-py3-none-any.whl"
    art.write_bytes(b"wheel")
    out_dir = tmp_path / "dist"
    pem = _generer_pem_p256().decode("ascii")
    monkeypatch.setenv("NOKIDO_VEX_SIGNING_KEY", pem)

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "forge_release_assets.py",
            "--vex-release",
            "--version",
            "0.24.0",
            "--repo",
            str(tmp_path),
            "--audit-dir",
            str(audit_dir),
            "--artefact",
            str(art),
            "--out",
            str(out_dir),
        ],
    )
    assert fra.main() == 0
    assert (out_dir / "nokido-0.24.0.vex.json").is_file()
    assert (out_dir / "nokido-0.24.0.vex.dsse.json").is_file()
    pub_jwk = json.loads((out_dir / "nokido-0.24.0.vex.pub.jwk.json").read_text(encoding="utf-8"))
    dsse = json.loads((out_dir / "nokido-0.24.0.vex.dsse.json").read_text(encoding="utf-8"))
    doc, motif = verifier_signature_vex(dsse, pub_jwk)
    assert motif is None and doc["statements"][0]["vulnerability"]["name"] == "PYSEC-2026-2447"

    # Negatif CLI --verifier-sast : alerte haute ouverte -> rc=1
    alerts_path = tmp_path / "alerts.json"
    alerts_path.write_text(json.dumps(_sarif_exemple()), encoding="utf-8")
    tri_vide = tmp_path / "tri.toml"
    tri_vide.write_text("[alerts]\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        ["forge_release_assets.py", "--verifier-sast", "--sast-alerts", str(alerts_path), "--sast-tri", str(tri_vide)],
    )
    assert fra.main() == 1


def test_release_workflow_cables_vex_et_sast():
    """Verifie le cablage de audit-deps et create-release dans .github/workflows/release.yml."""
    yaml = pytest.importorskip("yaml")
    wf = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"
    doc = yaml.safe_load(wf.read_text(encoding="utf-8"))
    audit_job = doc["jobs"]["audit-deps"]
    assert audit_job["permissions"].get("security-events") == "read"
    audit_steps = "\n".join(str(s.get("run", "")) + str(s.get("with", "")) for s in audit_job["steps"])
    assert "audit-rapports" in audit_steps
    assert "--verifier-sast" in audit_steps

    rel_job = doc["jobs"]["create-release"]
    rel_steps = "\n".join(str(s.get("run", "")) + str(s.get("with", "")) for s in rel_job["steps"])
    assert "audit-rapports" in rel_steps
    assert "--vex-release" in rel_steps


def test_release_workflow_ne_passe_jamais_sast_illisible_ni_vex_non_signe_en_silence():
    """Revue C4 (17/12) : alertes CodeQL illisibles = release REFUSEE (UNKNOWN != sain) ; VEX sans cle = DIT."""
    yaml = pytest.importorskip("yaml")
    wf = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"
    doc = yaml.safe_load(wf.read_text(encoding="utf-8"))
    sast = next(str(s.get("run", "")) for s in doc["jobs"]["audit-deps"]["steps"] if "--verifier-sast" in str(s.get("run", "")))
    branche_illisible = sast.split("else", 1)[1]
    assert "::error::" in branche_illisible and "exit 1" in branche_illisible, "alertes illisibles : refus, jamais un avertissement"
    assert "::warning::" not in branche_illisible
    vex = next(str(s.get("run", "")) for s in doc["jobs"]["create-release"]["steps"] if "--vex-release" in str(s.get("run", "")))
    assert "VEX NON SIGNE" in vex.split("else", 1)[1], "cle absente : le VEX non signe doit etre annonce"

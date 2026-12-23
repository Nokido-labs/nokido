"""NR lot C3 -- Signature et livraison internes + miroir public (2026-12-17).

Couvre en positif ET en negatif chaque exigence du lot C3 :
  - PROV-SIGN-001   : DSSE verifiable par cle publique seule (forge_ci_proof, forge_release_lock) ; HMAC jamais VERIFIED
  - PROV-CRYPTO-001 : signatures[] multiples dans DSSE, algorithme dicte par la politique, ML-DSA ajoutable
  - PROV-NAISS-001  : journal append-only {sha256_avant, sha256_apres, agent, execution_id} ; journal illisible/absent -> INCONNU
  - PROV-LIVR-001   : attestation delivery liee aux blobs integres et signee par un tiers != executant + audit chaine
  - PROV-VERIF-001  : verificateur a la consommation en liste blanche + VSA ; STALE/HMAC/intrus -> REFUSE
  - DIST-GATE-001   : canal installable ssi SLSA + in-toto + TUF + ci_proof tous verifies
  - SIGN-MATRICE-001: politique « quel mecanisme signe quoi » (docs/RELEASE.md + SHA256SUMS authentifie par TUF)
  - INTOTO-SEP-001  : link in-toto signe par le plan de controle, jamais par l'executant de l'etape
  - REL-SIGN        : commits du miroir public signes par nokido-agent[bot] et controles verification.verified=true
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools"), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_ci_proof as cp  # noqa: E402
import forge_ci_reference as cref  # noqa: E402
import forge_delivery_integrity as di  # noqa: E402
import forge_dist_publish as fdp  # noqa: E402
import forge_github_app as gha  # noqa: E402
import forge_governed_edit as ge  # noqa: E402
import forge_merge_gate as mg  # noqa: E402
import forge_release_assets as ra  # noqa: E402
import forge_release_chaine as rc  # noqa: E402
import forge_release_gate as rg  # noqa: E402
import forge_release_lock as rl  # noqa: E402
import forge_signature_hub as sh  # noqa: E402
import launch_public_mirror as lpm  # noqa: E402


SHA40 = "a1b2c3d4e5f6" + "0" * 28
ARBRE40 = "f" * 40


def _signataire(nom: str = "test-c3"):
    coffre: dict = {}
    return sh.obtenir_signataire(nom_cle=nom, tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


def _manifeste_valide() -> dict:
    return cp.manifeste(
        target_sha=SHA40,
        observed_head=SHA40,
        observed_tree=ARBRE40,
        observed_parents=["1" * 40],
        process_state="CAPTURED",
        certification_state="SUITE_COMPLETE",
        test_plan_hash="plan-h",
        ci_contract_hash="contrat-h",
        environment_fingerprint="env-h",
        dependency_lock_hash="lock-v1",
        dependency_lock_hash_v2="lock-v2",
        dependency_match="CONFORME",
        execution_id="exec-c3-1",
    )


def _git(depot: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-c", "user.name=nr", "-c", "user.email=nr@nr", "-c", "commit.gpgsign=false",
         "-c", "safe.directory=*", *args],
        cwd=str(depot),
        capture_output=True,
        text=True,
        errors="replace",
        check=True,
    )
    return (r.stdout or "").strip()


# ── PROV-SIGN-001 ───────────────────────────────────────────────────────────────


def test_prov_sign_ci_proof_dsse_verifie_par_cle_publique_seule(tmp_path):
    """Positif : ci_proof signe en DSSE est verifiable avec la SEULE cle publique (sans coffre ni secret)."""
    preuve = tmp_path / "ci_proof.json"
    ok_w, err_w = cp.ecrire(preuve, _manifeste_valide())
    assert ok_w, err_w

    sig = _signataire("hub-c3")
    env, motif = cp.signer_dsse(preuve, sig, arbre="INCHANGE", maintenant=1700000000)
    assert env is not None and motif is None, motif
    assert env["payloadType"] == sh.DSSE_PAYLOAD_TYPE_INTOTO

    # Cle publique seule (aucun acces au signataire prive)
    jwks_pub = {sig.kid: sig.jwk_publique()}
    assert "d" not in sig.jwk_publique()
    stmt, err = cp.verifier_dsse(preuve, env, jwks_pub)
    assert err is None and stmt is not None, err
    assert stmt["predicateType"] == cp.TYP_STATEMENT_TEST_RESULT
    assert stmt["subject"][0]["digest"]["sha256"] == hashlib.sha256(preuve.read_bytes()).hexdigest()
    assert "sha512" in stmt["subject"][0]["digest"]


def test_prov_sign_octet_modifie_et_hmac_jamais_verified(tmp_path):
    """Negatif : un octet modifie dans ci_proof.json ou dans le verrou casse la verif ; HMAC jamais VERIFIED."""
    preuve = tmp_path / "ci_proof.json"
    cp.ecrire(preuve, _manifeste_valide())
    sig = _signataire("hub-c3-neg")
    env, _ = cp.signer_dsse(preuve, sig, arbre="INCHANGE", maintenant=1700000000)
    jwks_pub = {sig.kid: sig.jwk_publique()}

    # Alteration d'un seul octet sur disque
    contenu = preuve.read_bytes()
    preuve.write_bytes(contenu[:-2] + b" \n")
    stmt_ko, motif_ko = cp.verifier_dsse(preuve, env, jwks_pub)
    assert stmt_ko is None and "sha256" in motif_ko

    # Verrou de composition : HMAC-SHA256 n'est JAMAIS VERIFIED par un tiers
    verrou_hmac = {
        "schema": 1,
        "emis_le": "2026-12-17T00:00:00",
        "gate": "PASS",
        "workspace": SHA40,
        "components": {"Nokido": {"sha": ARBRE40, "etat": "ok"}},
        "provenance": {"scheme": "hmac-sha256", "digest": "ab" * 32, "sig": "cd" * 32},
    }
    res_hmac = rl.verifier_verrou_tiers(verrou_hmac, jwks_pub)
    assert res_hmac["etat"] == "NON_VERIFIED" and res_hmac["verifie_tiers"] is False

    # Verrou DSSE valide : PASS sans ci_proof_sha256 reste NON_VERIFIED ; avec ci_proof_sha256 -> VERIFIED
    verrou_dsse_sans_preuve = dict(verrou_hmac, provenance={"scheme": "dsse"})
    verrou_dsse_sans_preuve["dsse"] = rl.signer_verrou_dsse(verrou_dsse_sans_preuve, sig, ci_proof_sha256=None)
    assert rl.verifier_verrou_tiers(verrou_dsse_sans_preuve, jwks_pub)["etat"] == "NON_VERIFIED"

    verrou_dsse_ok = dict(verrou_hmac, provenance={"scheme": "dsse"})
    verrou_dsse_ok["dsse"] = rl.signer_verrou_dsse(verrou_dsse_ok, sig, ci_proof_sha256="e" * 64)
    res_ok = rl.verifier_verrou_tiers(verrou_dsse_ok, jwks_pub)
    assert res_ok["etat"] == "VERIFIED" and res_ok["verifie_tiers"] is True


# ── PROV-CRYPTO-001 ─────────────────────────────────────────────────────────────


def test_prov_crypto_multisig_dsse_et_mldsa_ajoutable():
    """Positif : signatures[] multiples (ES256 + ML-DSA-65) acceptees lorsque la politique les autorise."""
    sig_ec = _signataire("ec-1")
    # Signataire ML-DSA factice demontrant l'ajout d'un 2e algo dans signatures[] sans toucher la charge
    mldsa_jwk = {"kty": "AKP", "alg": "ML-DSA-65", "pub": "mldsa-pub-1"}
    sig_pq = sh.SignataireHub(
        "logiciel-pq",
        mldsa_jwk,
        lambda data: b"MLDSA:" + hashlib.sha256(data).digest(),
        alg="ML-DSA-65",
    )

    charge = {"_type": "https://in-toto.io/Statement/v1", "predicateType": "https://nokido.dev/test/v1",
              "subject": [], "predicate": {"ok": True}}
    env1 = sh.emettre_dsse(charge, sig_ec)
    env2 = sh.ajouter_signature_dsse(env1, sig_pq)
    assert env2["payload"] == env1["payload"]
    assert len(env2["signatures"]) == 2

    jwks = {sig_ec.kid: sig_ec.jwk_publique(), sig_pq.kid: sig_pq.jwk_publique()}
    verifs = {"ML-DSA-65": lambda jwk, pae, s: s == b"MLDSA:" + hashlib.sha256(pae).digest()}

    detail = sh.verifier_dsse_detail(
        env2,
        jwks,
        algorithmes_autorises=("ES256", "ML-DSA-65"),
        seuil=2,
        verificateurs=verifs,
    )
    assert detail["ok"] is True
    assert {s["alg"] for s in detail["signatures_valides"]} == {"ES256", "ML-DSA-65"}


def test_prov_crypto_politique_rejette_alg_inconnu_et_hmac():
    """Negatif : algorithme inconnu de la politique ignore ; HMAC et confusion d'algo refuses."""
    sig_ec = _signataire("ec-2")
    sig_inconnu = sh.SignataireHub("inconnu", {"kty": "OKP", "pub": "x"}, lambda d: b"sig-inconnue", alg="ED999")
    env = sh.emettre_dsse({"x": 1}, [sig_ec, sig_inconnu])
    jwks = {sig_ec.kid: sig_ec.jwk_publique(), sig_inconnu.kid: sig_inconnu.jwk_publique()}

    # Seuil=2 avec politique ES256 seule -> ED999 ignore -> echec du seuil
    detail = sh.verifier_dsse_detail(env, jwks, algorithmes_autorises=("ES256",), seuil=2)
    assert detail["ok"] is False and len(detail["signatures_ignorees"]) == 1

    # Algorithme HMAC force dans l'enveloppe ET meme dans une politique laxiste -> TOUJOURS refuse
    env_hmac = {"payloadType": env["payloadType"], "payload": env["payload"],
                "signatures": [{"keyid": sig_ec.kid, "alg": "HS256", "sig": "AAAA"}]}
    res_h, motif_h = sh.verifier_dsse(env_hmac, jwks, algorithmes_autorises=("HS256", "ES256"))
    assert res_h is None and "politique" in motif_h


# ── PROV-NAISS-001 ──────────────────────────────────────────────────────────────


def test_prov_naiss_journal_empreintes_et_echec_honnete(tmp_path, monkeypatch):
    """Positif + Negatif : governed_write journalise {avant, apres, agent} ; journal HS ou ecriture native -> INCONNU."""
    monkeypatch.setattr(ge, "_tree_lock_check_and_claim", lambda r, a: [])
    monkeypatch.setattr(ge, "_executeur_autonome", lambda a: False)
    monkeypatch.setattr(ge, "avertissement_tdd", lambda r: None)

    cible = tmp_path / "module.txt"
    cible.write_text("AVANT", encoding="utf-8")
    h_avant = hashlib.sha256(b"AVANT").hexdigest()
    h_apres = hashlib.sha256(b"APRES").hexdigest()
    journal = tmp_path / "naissance.jsonl"
    monkeypatch.setenv("NOKIDO_EXECUTION_ID", "exec-naiss-1")

    v = ge.governed_write(str(cible), "APRES", agent="CLAUDE_OWNER", journal_path=journal)
    assert v["ok"] is True
    assert v["naissance"] == "OBSERVED_ATTESTE"
    assert v["sha256_avant"] == h_avant and v["sha256_apres"] == h_apres
    ent = json.loads(journal.read_text(encoding="utf-8").splitlines()[-1])
    assert ent["sha256_avant"] == h_avant and ent["sha256_apres"] == h_apres
    assert ent["agent"] == "CLAUDE_OWNER" and ent["execution_id"] == "exec-naiss-1"
    assert ge.statut_naissance(str(cible), h_apres, journal_path=journal)["etat"] == "OBSERVED_ATTESTE"

    # Negatif 1 : ecriture native hors governed_write -> disque diverge -> INCONNU
    cible.write_text("NATIF_SANS_JOURNAL", encoding="utf-8")
    h_natif = hashlib.sha256(b"NATIF_SANS_JOURNAL").hexdigest()
    assert ge.statut_naissance(str(cible), h_natif, journal_path=journal)["etat"] == "INCONNU"

    # Negatif 2 : journal impossible a ecrire (chemin pointe sur un repertoire existant) -> INCONNU, jamais OBSERVED
    dossier_bloquant = tmp_path / "journal_est_un_dossier"
    dossier_bloquant.mkdir()
    v_ko = ge.governed_write(str(cible), "APRES_2", agent="CLAUDE_OWNER", journal_path=dossier_bloquant)
    assert v_ko["ok"] is True
    assert v_ko["naissance"] == "INCONNU" and "naissance_erreur" in v_ko


# ── PROV-LIVR-001 ───────────────────────────────────────────────────────────────


def test_prov_livr_attestation_et_integrite_chaine(tmp_path):
    """Positif + Negatif : attestation delivery signee par l'integrateur ; auto-validation et alteration refusees."""
    depot = tmp_path / "repo"
    depot.mkdir()
    _git(depot, "init", "-q", "-b", "alpha")
    (depot / "app.py").write_text("x = 1\n", encoding="utf-8")
    _git(depot, "add", "app.py")
    _git(depot, "commit", "-q", "-m", "base")
    base_sha = _git(depot, "rev-parse", "HEAD")

    _git(depot, "checkout", "-q", "-b", "tache/1")
    (depot / "app.py").write_text("x = 2\n", encoding="utf-8")
    _git(depot, "add", "app.py")
    _git(depot, "commit", "-q", "-m", "executant")
    sha_orig = _git(depot, "rev-parse", "HEAD")

    _git(depot, "checkout", "-q", "alpha")
    (depot / "app.py").write_text("x = 2\n", encoding="utf-8")
    _git(depot, "add", "app.py")
    _git(depot, "commit", "-q", "-m", "integration")
    commit_int = _git(depot, "rev-parse", "HEAD")

    sig_integ = _signataire("integrateur-c3")
    sig_exec = _signataire("executant-c3")
    jwks = {sig_integ.kid: sig_integ.jwk_publique(), sig_exec.kid: sig_exec.jwk_publique()}

    # Positif : signature distincte de l'executant et blobs identiques
    env, motif = mg.attestation_livraison(
        depot, sha_orig, base_sha, commit_int, ["app.py"],
        agent_executant="CODEX_1", signataire_integrateur=sig_integ,
        agent_integrateur="CLAUDE_INT", executant_kid=sig_exec.kid,
    )
    assert env is not None and motif is None, motif
    stmt, err = mg.verifier_attestation_livraison(depot, env, jwks, kids_executants={sig_exec.kid})
    assert err is None and stmt["predicateType"] == mg.DELIVERY_PREDICATE_TYPE

    # Negatif 1 : auto-validation (executant == integrateur ou meme kid) refusee
    env_auto, motif_auto = mg.attestation_livraison(
        depot, sha_orig, base_sha, commit_int, ["app.py"],
        agent_executant="CODEX_1", signataire_integrateur=sig_exec,
        agent_integrateur="CODEX_1",
    )
    assert env_auto is None and "auto-validation" in motif_auto

    env_meme_cle, motif_cle = mg.attestation_livraison(
        depot, sha_orig, base_sha, commit_int, ["app.py"],
        agent_executant="CODEX_1", signataire_integrateur=sig_exec,
        agent_integrateur="CLAUDE_INT", executant_kid=sig_exec.kid,
    )
    assert env_meme_cle is None and "meme cle" in motif_cle

    # Negatif 2 : fichier altere apres reconciliation -> refuse
    (depot / "app.py").write_text("x = 999\n", encoding="utf-8")
    _git(depot, "add", "app.py")
    _git(depot, "commit", "-q", "-m", "alteration")
    commit_altere = _git(depot, "rev-parse", "HEAD")
    stmt_ko, err_alt = mg.verifier_attestation_livraison(depot, env, jwks, commit_integration=commit_altere)
    assert stmt_ko is None and "altere" in err_alt

    # Audit chaine (Pas 8, forge_delivery_integrity) : complete = 0 finding, maillon retire = finding high
    chaine_ok = {"E2": env, "E3": env, "E4": env, "E5": env, "E6": env}
    rep_ok = di.auditer_chaine_attestations(chaine_ok, jwks=jwks, fichiers_contenu={"app.py": b"x = 2\n"})
    assert rep_ok["ok"] is True and rep_ok["findings"] == []

    chaine_cassee = {"E2": env, "E4": env, "E5": env, "E6": env}
    rep_ko = di.auditer_chaine_attestations(chaine_cassee, jwks=jwks)
    assert rep_ko["ok"] is False and any(f["severity"] == "high" and f["target"] == "E3" for f in rep_ko["findings"])


# ── PROV-VERIF-001 ──────────────────────────────────────────────────────────────


def test_prov_verif_consommation_liste_blanche_et_refus(tmp_path):
    """Positif + Negatif : consommateur accepte chaine valide -> VERIFIED + VSA ; refuse STALE/intrus/manquant."""
    art = tmp_path / "nokido_agent-0.1.0-py3-none-any.whl"
    art.write_bytes(b"wheel-bytes-c3")
    sha256 = hashlib.sha256(art.read_bytes()).hexdigest()
    sha512 = hashlib.sha512(art.read_bytes()).hexdigest()

    sig = _signataire("builder-c3")
    intrus = _signataire("intrus-c3")
    jwks = {sig.kid: sig.jwk_publique()}

    stmt = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [{"name": art.name, "digest": {"sha256": sha256, "sha512": sha512}}],
        "predicateType": "https://slsa.dev/provenance/v1",
        "predicate": {"verdict": "PASS", "iat": 1700000000},
    }
    env = sh.emettre_dsse(stmt, sig)
    pol = {"jwks": jwks, "types_requis": ["https://slsa.dev/provenance/v1"], "max_age_s": 3600}

    ok = ra.verifier_consommation_artefact(art, [env], pol, maintenant=1700000100)
    assert ok["ok"] is True and ok["verdict"] == "VERIFIED"
    assert ok["vsa"]["predicate"]["verificationResult"] == "PASSED"

    # Negatifs : STALE (trop vieux), signataire inattendu, artefact absent, etat STALE
    ko_age = ra.verifier_consommation_artefact(art, [env], pol, maintenant=1700010000)
    assert ko_age["ok"] is False and ko_age["verdict"] == "REFUSE"

    env_intrus = sh.emettre_dsse(stmt, intrus)
    assert ra.verifier_consommation_artefact(art, [env_intrus], pol, maintenant=1700000100)["verdict"] == "REFUSE"

    stmt_stale = json.loads(json.dumps(stmt))
    stmt_stale["predicate"]["etat"] = "STALE"
    env_stale = sh.emettre_dsse(stmt_stale, sig)
    assert ra.verifier_consommation_artefact(art, [env_stale], pol, maintenant=1700000100)["verdict"] == "REFUSE"

    assert ra.verifier_consommation_artefact(art, [], pol)["verdict"] == "REFUSE"


# ── DIST-GATE-001 ───────────────────────────────────────────────────────────────


def test_une_preuve_manquante_bloque_le_canal_nr():
    """DIST-GATE-001 : positif (toutes les preuves -> INSTALLABLE/GO) et negatif (1 preuve manquante -> BLOQUE/NO-GO)."""
    preuves_completes = {
        "ci_proof": {"ok": True, "etat": "VERIFIED"},
        "slsa_provenance": {"ok": True, "etat": "VERIFIED"},
        "in_toto": {"ok": True, "etat": "VERIFIED"},
        "tuf": {"ok": True, "etat": "VERIFIED"},
    }
    ok = fdp.verifier_preuves_canal("stable_public", preuves_completes)
    assert ok["ok"] is True and ok["verdict"] == "INSTALLABLE"
    code_ok, rep_ok = rg.gate_canal("stable_public", preuves_completes)
    assert code_ok == 0 and rep_ok["verdict"] == "GO"

    for manquante in ("ci_proof", "slsa_provenance", "in_toto", "tuf"):
        incomplet = {k: v for k, v in preuves_completes.items() if k != manquante}
        ko = fdp.verifier_preuves_canal("stable_public", incomplet)
        assert ko["ok"] is False and ko["verdict"] == "BLOQUE" and manquante in ko["manquantes"]
        code_ko, rep_ko = rg.gate_canal("stable_public", incomplet)
        assert code_ko == 1 and rep_ko["verdict"] == "NO-GO"
        with pytest.raises(SystemExit):
            fdp.exiger_preuves_canal("stable_public", incomplet, push=True)


# ── SIGN-MATRICE-001 ────────────────────────────────────────────────────────────


def test_sha256sums_authentifie_par_tuf_nr():
    """SIGN-MATRICE-001 : doc RELEASE.md presente + SHA256SUMS sans signature directe admis via TUF targets ;
    TUF signe par Sigstore refuse et SHA256SUMS falsifie refuse."""
    doc = (ROOT / "docs" / "RELEASE.md").read_text(encoding="utf-8")
    assert "SIGN-MATRICE-001" in doc and "SHA256SUMS" in doc and "Sigstore" in doc

    contenu = b"deadbeef  nokido_agent-0.1.0-py3-none-any.whl\n"
    sha = hashlib.sha256(contenu).hexdigest()
    targets = {"signed": {"_type": "targets", "targets": {"SHA256SUMS": {"hashes": {"sha256": sha}}}}}

    ok, msg = ra.verifier_mecanisme_signature_objet(
        "sha256sums", "tuf_targets_empreintes", tuf_targets=targets, sha256sums_bytes=contenu,
    )
    assert ok is True, msg

    # Negatif 1 : SHA256SUMS modifie hors TUF -> refuse
    ko_mod, _ = ra.verifier_mecanisme_signature_objet(
        "sha256sums", "tuf_targets_empreintes", tuf_targets=targets, sha256sums_bytes=contenu + b"tamper",
    )
    assert ko_mod is False

    # Negatif 2 : Sigstore applique aux metadonnees TUF -> refuse
    ko_sigstore, msg_s = ra.verifier_mecanisme_signature_objet("metadonnee_tuf", "sigstore_provenance")
    assert ko_sigstore is False and "TUF" in msg_s


# ── INTOTO-SEP-001 ──────────────────────────────────────────────────────────────


def test_intoto_sep_controle_separe_et_refus_auto_generation(tmp_path, monkeypatch):
    """INTOTO-SEP-001 : signer_run ecrit .jws + .dsse.json + .link.dsse.json en 1 seule lecture ;
    l'executant ne peut jamais generer son propre link in-toto."""
    monkeypatch.setattr(cref, "racine_preuves_workflow", lambda *a, **k: str(tmp_path))
    preuve = tmp_path / "ci_proof.json"
    cp.ecrire(preuve, _manifeste_valide())
    journal = tmp_path / "runs.jsonl"
    journal.write_text(
        json.dumps({"run_id": "r-c3", "sha": SHA40, "stage": "TERMINAL", "arbre": "INCHANGE"}) + "\n",
        encoding="utf-8",
    )

    def _git_arbre(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, ARBRE40 + "\n", "")

    sig = _signataire("hub-sep-c3")
    res = cref.signer_run(preuve, "r-c3", sig, journal=journal, racine=tmp_path, executer=_git_arbre)
    assert res["ok"] is True, res
    assert Path(res["dsse"]).is_file() and Path(res["link_dsse"]).is_file()

    jwks = {sig.kid: sig.jwk_publique()}
    link_env = json.loads(Path(res["link_dsse"]).read_text(encoding="utf-8"))
    link_obj, err_l = sh.verifier_dsse(link_env, jwks)
    assert err_l is None and link_obj["_type"] == "link" and link_obj["name"] == "ci-reference"

    # Negatif : l'executant essaie de signer son propre link -> refuse
    ko_link, ko_motif = cref.generer_link_intoto(
        "build", ["uv", "build"], {}, {}, sig, executant_id="ci-runner", signataire_id="ci-runner",
    )
    assert ko_link is None and "INTOTO-SEP-001" in ko_motif


# ── REL-SIGN ────────────────────────────────────────────────────────────────────


def test_rel_sign_30_commits_miroir_et_refus_non_verifie(tmp_path, monkeypatch):
    """REL-SIGN : 30 commits verifies -> VERT ; un seul commit verification.verified=false -> ROUGE ;
    launch_public_mirror passe par le bot (pas de git push brut)."""
    commits_ok = [{"sha": f"{i:040x}", "verification": {"verified": True}} for i in range(30)]
    res_ok = gha.verifier_signatures_miroir("Nokido-labs/nokido", api=lambda url: (200, commits_ok))
    assert res_ok["ok"] is True and res_ok["verifies"] == 30 and res_ok["total"] == 30
    etat_v, _ = rg.ctrl_signatures_miroir(api=lambda url: (200, commits_ok))
    assert etat_v == rg.VERT

    # Negatif : 1 commit non verifie sur les 30 -> ROUGE
    commits_ko = list(commits_ok)
    commits_ko[12] = {"sha": "f" * 40, "verification": {"verified": False, "reason": "unsigned"}}
    res_ko = gha.verifier_signatures_miroir("Nokido-labs/nokido", api=lambda url: (200, commits_ko))
    assert res_ko["ok"] is False and res_ko["non_verifies"] == ["f" * 40]
    etat_r, _ = rg.ctrl_signatures_miroir(api=lambda url: (200, commits_ko))
    assert etat_r == rg.ROUGE

    # Negatif : launch_public_mirror.phase_push sans --sans-bot passe par bot_publier_arbre_via_hub (0 git push)
    staging = tmp_path / "staging"
    staging.mkdir()
    _git(staging, "init", "-q", "-b", "main")
    (staging / "README.md").write_text("ok\n", encoding="utf-8")
    _git(staging, "add", "README.md")
    _git(staging, "commit", "-q", "-m", "init")

    monkeypatch.setattr(lpm, "STAGING", staging)
    import forge_publication_gate as fpg
    monkeypatch.setattr(fpg, "porte_publique", lambda: (True, "ok"))

    appels_bot: list = []
    appels_push: list = []
    monkeypatch.setattr(gha, "bot_publier_arbre_via_hub",
                        lambda *a, **k: appels_bot.append((a, k)) or {"oid_final": "b" * 40, "verdict": True, "verified": True})
    monkeypatch.setattr(gha, "bot_ref_via_hub", lambda *a, **k: appels_bot.append(("ref", a, k)) or {"ok": True})
    orig_run = lpm.run

    def _spy_run(cmd, **kw):
        if "push" in cmd:
            appels_push.append(cmd)
        return orig_run(cmd, **kw)

    monkeypatch.setattr(lpm, "run", _spy_run)
    lpm.phase_push(esoleau_confirmed=True)
    assert len(appels_bot) == 2 and appels_push == []

    # Negatif : pousser_dist refuse si le bot retourne verified=False
    monkeypatch.setattr(rc, "_refus_preuve_du_lot", lambda v, t, l: None)
    monkeypatch.setattr(rc, "_refus_brouillon", lambda v, j, l, a: None)
    monkeypatch.setattr(rc, "_bot_publieur", lambda: (
        lambda *a, **k: {"verdict": True, "oid_final": "c" * 40, "verified": False},
        lambda *a, **k: {"ok": True},
    ))
    out = rc.pousser_dist(
        "v0.23.2",
        lancer=lambda argv, env=None: (0, "v0.23.2 -- snap") if "log" in argv else (0, "a" * 40 if "--verify" not in argv else ""),
        jeton="j",
        clone=tmp_path,
        lot=tmp_path,
    )
    assert out["ok"] is False and "REL-SIGN-001" in out["error"]

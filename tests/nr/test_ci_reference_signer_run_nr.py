"""NR 13/12 -- PRV-001 etape 4 : `forge_ci_reference.signer_run`, appele par l'action hub `signer_preuve_ci`.

Le plan de controle (hub, identite HUB) ne croit pas la CI sur parole (INTOTO-SEP-001) : il relit le TERMINAL du run
(arbre T0/T_fin), verifie que le sha du run est la cible de la preuve, et RECALCULE lui-meme l'arbre git du sha
(`git rev-parse <sha>^{tree}`) contre `observed_tree`. Une seule condition fausse => aucune signature, motif nomme.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_ci_proof as P  # noqa: E402
import forge_ci_reference as ref  # noqa: E402
from app import forge_signature_hub as S  # noqa: E402

SHA = "4cc06d36f" + "0" * 31
ARBRE = "a" * 40


def _sig():
    coffre = {}
    return S.obtenir_signataire(nom_cle="hub-run", tpm=False, lire=coffre.get, ecrire=coffre.__setitem__)


def _git(arbre=ARBRE):
    def run(cmd, **kw):
        if "rev-parse" in cmd and any(str(c).endswith("^{tree}") for c in cmd):
            return subprocess.CompletedProcess(cmd, 0, arbre + "\n", "")
        return subprocess.CompletedProcess(cmd, 128, "", "inattendu")
    return run


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "certifie", lambda m, exiger=(): (True, "ok"))
    # 15/12 S3/F2 : la racine canonique est jugee par test_signer_preuve_hors_racine_refusee_nr ; ici tmp_path l'est.
    monkeypatch.setattr(ref, "racine_preuves_workflow", lambda *a, **k: str(tmp_path))
    preuve = tmp_path / "ci_proof.json"
    preuve.write_text(json.dumps({"schema_version": 1, "target_sha": SHA, "observed_head": SHA,
                                  "observed_tree": ARBRE, "certification_state": "SUITE_COMPLETE"}), encoding="utf-8")
    journal = tmp_path / "runs.jsonl"

    def ecrire(arbre="INCHANGE", sha=SHA, terminal=True):
        lignes = [{"run_id": "r1", "sha": sha, "stage": "STARTING"}]
        if terminal:
            lignes.append({"run_id": "r1", "sha": sha, "stage": "TERMINAL", "terminal_state": "TERMINE", "arbre": arbre})
        journal.write_text("".join(json.dumps(x) + "\n" for x in lignes), encoding="utf-8")
    ecrire()
    return preuve, journal, ecrire


def test_run_conforme_signe_et_ecrit_le_jws(run):
    preuve, journal, _ = run
    s = _sig()
    r = ref.signer_run(preuve, "r1", s, journal=journal, racine=preuve.parent, executer=_git())
    assert r["ok"], r
    jws = Path(r["jws"])
    assert jws == preuve.with_suffix(".jws") and jws.exists()
    charge, motif = P.verifier_signature(preuve, jws.read_text(encoding="utf-8").strip(), {s.kid: s.jwk_publique()})
    assert motif is None and charge["sha"] == SHA and charge["arbre"] == "INCHANGE", motif


@pytest.mark.parametrize("cas,attendu", [
    (dict(terminal=False), "TERMINAL"),
    (dict(arbre="MUTATION: statut"), "arbre"),
    (dict(sha="f" * 40), "sha"),
])
def test_run_non_conforme_jamais_signe(run, cas, attendu):
    preuve, journal, ecrire = run
    ecrire(**cas)
    r = ref.signer_run(preuve, "r1", _sig(), journal=journal, racine=preuve.parent, executer=_git())
    assert not r["ok"] and attendu in r["motif"], r
    assert not preuve.with_suffix(".jws").exists()


def test_course_entre_deux_lectures_impossible(run, monkeypatch):
    """TOCTOU (job_47ed27c40b0b) : la CI reecrit ci_proof.json pendant la signature. Le hub ne doit signer QUE les
    octets qu'il a verifies contre git : une seule lecture, et le sha signe = le sha controle."""
    preuve, journal, _ = run
    autre = json.dumps({"schema_version": 1, "target_sha": "9" * 40, "observed_head": "9" * 40,
                        "observed_tree": "f" * 40, "certification_state": "SUITE_COMPLETE"}).encode()
    vrai, n = Path.read_bytes, {"k": 0}

    def course(self):
        if self.name == "ci_proof.json":
            n["k"] += 1
            return vrai(self) if n["k"] == 1 else autre
        return vrai(self)

    monkeypatch.setattr(Path, "read_bytes", course)
    s = _sig()
    r = ref.signer_run(preuve, "r1", s, journal=journal, racine=preuve.parent, executer=_git())
    monkeypatch.setattr(Path, "read_bytes", vrai)
    assert n["k"] == 1, "ci_proof.json lu %d fois pendant la signature" % n["k"]
    # revue Copilot web 13/12 : affirmatif -- un echec de signature ne doit pas sauter la verification du sha signe
    assert r["ok"] and r["sha"] == SHA, r
    charge = S.verifier_jws(Path(r["jws"]).read_text(encoding="utf-8").strip(), {s.kid: s.jwk_publique()},
                            typ_attendu=P.TYP_PREUVE)[0]
    assert charge["sha"] == SHA, "signe %s, verifie %s" % (charge["sha"][:8], SHA[:8])


@pytest.mark.parametrize("contenu", ["[1, 2]", "\"chaine\"", "42", "null"])
def test_preuve_json_non_objet_refusee_sans_exception(run, contenu):
    """Revue Copilot web 13/12 (constat 4) : un JSON valide mais non-objet levait AttributeError sur `.get()`.
    Attendu : refus NOMME, aucune exception, aucun .jws."""
    preuve, journal, _ = run
    preuve.write_text(contenu, encoding="utf-8")
    r = ref.signer_run(preuve, "r1", _sig(), journal=journal, racine=preuve.parent, executer=_git())
    assert not r["ok"] and "objet" in r["motif"], r
    assert not preuve.with_suffix(".jws").exists()


def test_arbre_git_recalcule_par_le_hub_different_refuse(run):
    preuve, journal, _ = run
    r = ref.signer_run(preuve, "r1", _sig(), journal=journal, racine=preuve.parent, executer=_git("b" * 40))
    assert not r["ok"] and "observed_tree" in r["motif"], r
    assert not preuve.with_suffix(".jws").exists()

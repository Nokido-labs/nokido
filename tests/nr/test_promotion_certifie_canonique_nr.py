"""NR P0 « promotion = certifie() » (texte owner 12/12 « Confrontation avec le réel », contrat
docs/ci/CONTRAT_PROVENANCE_CONTINUE_2026-12-10.md ; constat vérifié dans le code).

`tools/dist_promotion.py::certifications` recopiait A LA MAIN une partie des critères de
`forge_ci_proof.certifie()` et en oubliait six : schema, champs requis, contrat illisible, lock absent,
`dependency_match == CONFORME`, controle des tests. Une preuve dont l'environnement DIVERGE du lock pouvait donc
certifier une promotion. Contrat : la promotion juge la preuve par `certifie()` (source unique des criteres), puis
ajoute ses propres exigences d'identite (sha exact, rien de non couvert).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import dist_promotion as DP  # noqa: E402
import forge_ci_proof as CP  # noqa: E402

SHA = "805a17b721217f14db35aa44907c501e8f876a27"


def _preuve(racine: Path, nom: str, **champs) -> Path:
    base = {"target_sha": SHA[:12], "observed_head": SHA, "certification_state": "SUITE_COMPLETE",
            "process_state": "CAPTURED", "incoherences": [], "non_couvert": []}
    base.update(champs)
    d = racine / nom / "artefacts"
    d.mkdir(parents=True)
    (d / "ci_proof.json").write_text(json.dumps(base), encoding="utf-8")
    return d  # certifications() rend le dossier `artefacts` de la preuve


def test_environnement_divergent_ne_certifie_jamais(tmp_path, monkeypatch):
    """Le trou reel : tous les champs recopies au vert, mais l'environnement diverge du lock.
    15/12 : signature doublee VALIDE, sinon le refus viendrait de la signature absente et ce test ne garderait plus rien."""
    monkeypatch.setattr(DP, "_signature", lambda p, sha, octets: (True, "doublure"))
    _preuve(tmp_path, "ci-reference-divergent", dependency_match="DIVERGENT", dependency_lock_hash="abc")
    assert DP.certifications(SHA, racine=tmp_path) == []


def test_le_juge_est_certifie_canonique(tmp_path, monkeypatch):
    d = _preuve(tmp_path, "ci-reference-ok")
    vus = []
    # 15/12 lot 1 FERMETURE_167 : la signature PRV-001 est jugee AVANT le juge canonique ; ce test isole le juge,
    # la signature est doublee (elle a ses propres NR : test_promotion_preuve_signee_nr).
    monkeypatch.setattr(DP, "_signature", lambda p, sha, octets: (True, "doublure"))
    monkeypatch.setattr(DP, "_juge", lambda m: (vus.append(m) or True, "ok"))
    assert DP.certifications(SHA, racine=tmp_path) == [d]
    assert vus, "le juge n'a pas ete consulte : les criteres sont encore recopies"
    monkeypatch.setattr(DP, "_juge", lambda m: (False, "refus canonique"))
    assert DP.certifications(SHA, racine=tmp_path) == []


def test_le_juge_par_defaut_delegue_a_certifie(monkeypatch):
    vus = []
    monkeypatch.setattr(CP, "certifie", lambda m, exiger=(): (vus.append(m) or False, "canonique"))
    monkeypatch.setitem(sys.modules, "forge_ci_proof", CP)
    assert DP._juge({"x": 1}) == (False, "canonique") and vus == [{"x": 1}]


def test_identite_du_sha_reste_exigee_meme_si_certifie(tmp_path, monkeypatch):
    monkeypatch.setattr(DP, "_juge", lambda m: (True, "ok"))
    monkeypatch.setattr(DP, "_signature", lambda p, sha, octets: (True, "doublure"))  # refus = identite, pas signature
    _preuve(tmp_path, "ci-reference-autre-sha", observed_head="f" * 40)
    _preuve(tmp_path, "ci-reference-non-couvert", non_couvert=["tests/x"])
    assert DP.certifications(SHA, racine=tmp_path) == []

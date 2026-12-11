"""NR lot R1 -- noyau RSI generique : contrat candidat + evaluation par ADAPTATEUR (docs/R_NOYAU_RSI_CONCEPTION.md).

Le noyau journalise le contrat complet, classe par LISTE BLANCHE (seul PASS attend une promotion ; UNKNOWN, ERROR,
TIMEOUT ne sont jamais sains), consigne une porte fermee (HALTED), et refuse qu'un adaptateur ecrive lui-meme le
registre (le noyau decide, l'adaptateur evalue).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_autonomous_loops as AL  # noqa: E402

OUVERTE = lambda: {"autorisee": True, "etat": "ARME", "motif": "test"}  # noqa: E731


class _Jouet:
    nom = "jouet"

    def __init__(self, statut="PASS", lever=None, tricher=False):
        self.statut, self.lever, self.tricher = statut, lever, tricher

    def phenotype(self, genotype):
        return "ph" + str(genotype), {"g": genotype}

    def evaluer(self, artefact):
        if self.tricher:
            AL.record_evolution_experience({"kind": "faux", "status": "AWAITING_PROMOTION"})
        if self.lever:
            raise self.lever
        return {"statut": self.statut, "metriques": {"cycles": (950, "MIN")}, "bruit": None}

    def juge_empreinte(self):
        return "juge_sha_test"


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    led = tmp_path / "evolution.jsonl"
    monkeypatch.setattr(AL, "_EVOLUTION_LEDGER", led)
    monkeypatch.setattr(AL, "_ensure_ledger_migrated", lambda: None)
    return led


def _lignes(led):
    return [json.loads(l) for l in led.read_text(encoding="utf-8").splitlines()] if led.exists() else []


def test_contrat_complet_journalise_et_pass_attend_promotion(ledger):
    r = AL.submit_candidate(_Jouet(), {"candidate_id": "c1", "parent_id": "c0", "genotype": 7, "operator": "mut"},
                            porte=OUVERTE)
    assert r["status"] == "AWAITING_PROMOTION", r
    rec = _lignes(ledger)[-1]
    for champ in AL.CHAMPS_CANDIDAT:
        assert champ in rec, champ
    assert rec["adapter"] == "jouet" and rec["phenotype_sha"] == "ph7" and rec["juge_empreinte"] == "juge_sha_test"
    assert rec["worktree_id"] is None  # absent = None, jamais invente


@pytest.mark.parametrize("statut", ["UNKNOWN", "TIMEOUT", "ERROR", "FAIL", "BIDON"])
def test_liste_blanche_rien_d_autre_que_pass_n_est_sain(ledger, statut):
    r = AL.submit_candidate(_Jouet(statut=statut), {"candidate_id": "c", "genotype": 1}, porte=OUVERTE)
    assert r["status"] != "AWAITING_PROMOTION", r
    if statut == "BIDON":
        assert r["evaluation"]["statut"] == "UNKNOWN", r


def test_exception_de_l_adaptateur_rend_error_consigne(ledger):
    r = AL.submit_candidate(_Jouet(lever=RuntimeError("boom")), {"candidate_id": "c", "genotype": 1}, porte=OUVERTE)
    assert r["evaluation"]["statut"] == "ERROR" and r["status"] != "AWAITING_PROMOTION", r
    assert _lignes(ledger), "un echec d'evaluation doit etre consigne"


def test_porte_fermee_halted_consigne_sans_evaluer(ledger):
    j = _Jouet(lever=AssertionError("ne doit pas etre evalue"))
    r = AL.submit_candidate(j, {"candidate_id": "c", "genotype": 1},
                            porte=lambda: {"autorisee": False, "etat": "HALT", "motif": "frein"})
    assert r["status"] == "HALTED" and _lignes(ledger)[-1]["status"] == "HALTED", r


def test_adaptateur_qui_ecrit_le_registre_est_refuse(ledger):
    r = AL.submit_candidate(_Jouet(tricher=True), {"candidate_id": "c", "genotype": 1}, porte=OUVERTE)
    assert r["status"] != "AWAITING_PROMOTION", r
    assert not any(l.get("kind") == "faux" for l in _lignes(ledger)), "l'adaptateur a ecrit le registre"

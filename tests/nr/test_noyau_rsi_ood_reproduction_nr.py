"""NR lot I -- OOD jamais promouvable + reproduction d'une elite (roadmap maitresse, noyau RSI generique)."""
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


class _Seq:
    nom = "seq"

    def __init__(self, valeurs, statut="PASS"):
        self.valeurs, self.statut, self.i = list(valeurs), statut, 0

    def phenotype(self, g):
        return "p", g

    def evaluer(self, g):
        v = self.valeurs[min(self.i, len(self.valeurs) - 1)]
        self.i += 1
        return {"statut": self.statut, "metriques": {"cycles": (v, "MIN")}}

    def descripteur(self, ev):
        return ("s", 0)

    def juge_empreinte(self):
        return "s1"


@pytest.fixture
def led(tmp_path, monkeypatch):
    monkeypatch.setattr(AL, "_EVOLUTION_LEDGER", tmp_path / "evo.jsonl")
    monkeypatch.setattr(AL, "_ensure_ledger_migrated", lambda: None)
    return tmp_path / "evo.jsonl"


def test_ood_jamais_promouvable_meme_pass(led):
    r = AL.submit_candidate(_Seq([800]), {"candidate_id": "o", "genotype": 1, "ood": True}, porte=OUVERTE)
    assert r["status"] == "OOD_OBSERVE" and r["evaluation"]["statut"] == "PASS", r
    arch, adm, prog = AL.archive_admettre({}, ("s", 0), r["evaluation"], {}, "cycles")
    assert not adm and arch == {}, "une evaluation OOD est entree dans l'archive"


def test_reproduit_si_stable(led):
    r = AL.reproduire(_Seq([955, 955, 955]), 1, n=3, metrique="cycles", tolerance=0)
    assert r["verdict"] == "REPRODUIT" and r["valeurs"] == [955, 955, 955], r
    assert json.loads(led.read_text(encoding="utf-8").splitlines()[-1])["kind"] == "reproduction"


def test_non_reproduit_si_ecart_ou_echec(led):
    assert AL.reproduire(_Seq([955, 960]), 1, n=2, metrique="cycles", tolerance=2)["verdict"] == "NON_REPRODUIT"
    assert AL.reproduire(_Seq([955], statut="FAIL"), 1, n=2, metrique="cycles")["verdict"] == "NON_REPRODUIT"
    assert AL.reproduire(_Seq([955], statut="UNKNOWN"), 1, n=2, metrique="cycles")["verdict"] == "NON_REPRODUIT"

"""NR lot H -- boucle de campagne FERMEE du noyau RSI : deficit vs cible (861 ouvert, 860 ferme), succes ET echecs
journalises, reprise apres coupure par fichier d'etat, porte fermee = arret dit. Adaptateur jouet (valeur = genotype)."""
from __future__ import annotations

import json
import random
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

    def phenotype(self, g):
        return "p%d" % g, g

    def evaluer(self, g):
        if g % 7 == 0:
            return {"statut": "FAIL", "metriques": {}}
        return {"statut": "PASS", "metriques": {"cycles": (g, "MIN")}}

    def descripteur(self, ev):
        return ("j", 0)

    def juge_empreinte(self):
        return "j1"


def _gen(parent, bras, rng):
    base = (parent or {}).get("genotype", 870)
    return base - 1 if bras == "approfondir" else base + rng.randint(-2, 1)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(AL, "_EVOLUTION_LEDGER", tmp_path / "evo.jsonl")
    monkeypatch.setattr(AL, "_ensure_ledger_migrated", lambda: None)
    return tmp_path


def _camp(env, plafond_eval, cible=860):
    return AL.campagne(_Jouet(), _gen, budget=AL.BudgetCampagne({"evaluations": plafond_eval}),
                       controleur=AL.ControleurAB(rng=random.Random(5)), metrique="cycles", cible=cible,
                       archive_path=env / "arch.json", etat_path=env / "etat.json", porte=OUVERTE, rng=random.Random(5))


def test_ferme_quand_la_cible_est_atteinte(env):
    r = _camp(env, 500)
    assert r["ferme"] is True and r["meilleur"] <= 860 and "ferme" in r["arret"], r


def test_succes_et_echecs_journalises(env):
    _camp(env, 40, cible=0)
    lignes = [json.loads(l) for l in (env / "evo.jsonl").read_text(encoding="utf-8").splitlines()]
    statuts = {l["status"] for l in lignes}
    assert "AWAITING_PROMOTION" in statuts and "REJECTED" in statuts, statuts


def test_reprise_apres_coupure(env):
    r1 = _camp(env, 5, cible=0)
    assert r1["n"] == 5 and not r1["ferme"]
    r2 = _camp(env, 12, cible=0)  # nouveau plafond : reprend a n=5, ne recommence pas a 0
    assert r2["n"] == 12 and r2["meilleur"] <= r1["meilleur"], (r1, r2)
    ids = [json.loads(l)["candidate_id"] for l in (env / "evo.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(ids) == len(set(ids)) == 12, ids


def test_porte_fermee_arrete_et_le_dit(env):
    r = AL.campagne(_Jouet(), _gen, budget=AL.BudgetCampagne({"evaluations": 10}), controleur=AL.ControleurAB(),
                    metrique="cycles", cible=860, archive_path=env / "a.json", etat_path=env / "e.json",
                    porte=lambda: {"autorisee": False, "etat": "HALT", "motif": "frein"})
    assert r["n"] == 1 and "HALTED" in r["arret"] and not r["ferme"], r

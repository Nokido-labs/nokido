"""NR lot R (cloture, 2e espece) -- adaptateur ROUTAGE LLM sur le MEME noyau que le VLIW (docs/R_NOYAU_RSI_CONCEPTION.md).

Genotype = politique {classe de lourdeur -> surface} ; evaluation hors ligne sur l'historique tasks.db (lecture seule) :
taux de succes (MAX), bruit = nombre d'echantillons ; trop peu d'echantillons = UNKNOWN (jamais un faux PASS).
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_autonomous_loops as AL  # noqa: E402
import forge_rsi_adaptateur_routage as RA  # noqa: E402

OUVERTE = lambda: {"autorisee": True, "etat": "ARME", "motif": "test"}  # noqa: E731


@pytest.fixture
def tasks_db(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, status TEXT, cause_echec TEXT, lourdeur TEXT)")
    rows = [(f"a{i}", "AGY", "done", None, "lourde") for i in range(8)] + \
           [(f"b{i}", "AGY", "failed", "X", "lourde") for i in range(2)] + \
           [(f"c{i}", "FREE", "done", "RIEN_PRODUIT", "lourde") for i in range(5)] + \
           [(f"d{i}", "FREE", "done", None, "legere") for i in range(6)]
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?,?)", rows)
    c.commit()
    c.close()
    return db


def test_evalue_taux_de_succes_done_sans_cause(tasks_db):
    ad = RA.AdaptateurRoutage(tasks_db, min_echantillons=5)
    sha, pol = ad.phenotype({"lourde": "AGY", "legere": "FREE"})
    ev = ad.evaluer(pol)
    assert ev["statut"] == "PASS" and ev["bruit"] == 16, ev
    # Estimateur stratifie (relecture 02/12) : poids communs lourde 15/21, legere 6/21 ; AGY 8/10 en lourde, FREE 6/6
    # en legere -> 15/21*0,8 + 6/21*1 = 18/21 (l'ancien taux global 14/16 notait la cohorte propre a la politique).
    assert ev["metriques"]["taux_succes"] == (pytest.approx(18 / 21), "MAX"), ev
    assert ev["support"] == {"legere": 6, "lourde": 10}, ev


def test_done_avec_cause_n_est_pas_un_succes(tasks_db):
    ev = RA.AdaptateurRoutage(tasks_db, min_echantillons=5).evaluer({"lourde": "FREE"})
    assert ev["metriques"]["taux_succes"][0] == 0.0, ev


def test_trop_peu_d_echantillons_unknown(tasks_db):
    ev = RA.AdaptateurRoutage(tasks_db, min_echantillons=50).evaluer({"lourde": "AGY"})
    assert ev["statut"] == "UNKNOWN", ev


def test_base_illisible_unknown_jamais_fail(tmp_path):
    ev = RA.AdaptateurRoutage(tmp_path / "absente.db").evaluer({"lourde": "AGY"})
    assert ev["statut"] == "UNKNOWN", ev


def test_meme_noyau_que_le_vliw_bout_en_bout(tasks_db, tmp_path, monkeypatch):
    monkeypatch.setattr(AL, "_EVOLUTION_LEDGER", tmp_path / "evo.jsonl")
    monkeypatch.setattr(AL, "_ensure_ledger_migrated", lambda: None)
    r = AL.submit_candidate(RA.AdaptateurRoutage(tasks_db, min_echantillons=5),
                            {"candidate_id": "pol1", "genotype": {"lourde": "AGY"}, "operator": "init"}, porte=OUVERTE)
    assert r["status"] == "AWAITING_PROMOTION" and r["adapter"] == "routage_llm", r
    assert r["phenotype_sha"] and len(r["phenotype_sha"]) == 16

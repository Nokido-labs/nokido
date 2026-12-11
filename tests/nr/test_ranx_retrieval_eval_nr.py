from __future__ import annotations

import pytest

from app.forge_retrieval_router import evaluer_ir_hors_ligne
from tools.forge_bench_beir import evaluer_runs_beir


def _qrels_meta_valide() -> dict[str, str]:
    return {
        "fichier": "data/qrels_v1.json",
        "sha": "deadbeef1234",
        "auteur": "owner",
        "date": "2026-11-21",
    }


def test_metriques_exactes_lexical_vs_hybride() -> None:
    qrels = {
        "q1": {"c1": 1, "c2": 1},
        "q2": {"c3": 1},
    }
    runs = {
        "lexical": {
            "q1": {"c1": 0.9, "c9": 0.5, "c2": 0.2},
            "q2": {"c8": 0.8, "c3": 0.4},
        },
        "hybride": {
            "q1": {"c1": 0.95, "c2": 0.90},
            "q2": {"c3": 0.99, "c8": 0.1},
        },
    }
    res = evaluer_ir_hors_ligne(qrels, runs, qrels_meta=_qrels_meta_valide(), seed=42, n_bootstrap=200)

    assert res["moteur"] == "minimal_pure_python"
    assert res["n_requetes"] == 2
    assert res["puissance_statistique"] == "faible"
    assert "significatif" not in res["avertissement"].lower() or "ne pas conclure" in res["avertissement"].lower()

    # Hybride trouve tout en rang 1..2 -> metriques parfaites = 1.0
    assert res["metriques"]["hybride"]["ndcg@10"] == pytest.approx(1.0)
    assert res["metriques"]["hybride"]["mrr"] == pytest.approx(1.0)
    assert res["metriques"]["hybride"]["recall@5"] == pytest.approx(1.0)
    assert res["metriques"]["hybride"]["recall@10"] == pytest.approx(1.0)

    # Lexical: q1 MRR=1.0, q2 MRR=0.5 -> moyenne 0.75 ; Recall@5 = 1.0
    assert res["metriques"]["lexical"]["mrr"] == pytest.approx(0.75)
    assert res["metriques"]["lexical"]["recall@5"] == pytest.approx(1.0)
    assert res["comparaisons_appariees"]["hybride_vs_lexical"]["mrr"]["delta_moyen"] == pytest.approx(0.25)


def test_ids_vides_ou_incoherents_echouent_explicitement() -> None:
    qrels = {"q1": {"c1": 1}}
    runs_ok = {"lexical": {"q1": {"c1": 1.0}}}

    with pytest.raises(ValueError, match="identifiant de chunk vide"):
        evaluer_ir_hors_ligne({"q1": {"": 1}}, runs_ok)

    with pytest.raises(ValueError, match="identifiant de chunk vide"):
        evaluer_ir_hors_ligne(qrels, {"lexical": {"q1": {"  ": 0.5}}})

    with pytest.raises(ValueError, match="requetes incoherentes"):
        evaluer_ir_hors_ligne(qrels, {"lexical": {"q1": {"c1": 1.0}, "q2": {"c2": 1.0}}})

    with pytest.raises(ValueError, match="qrels_meta incomplet"):
        evaluer_ir_hors_ligne(qrels, runs_ok, qrels_meta={"fichier": "a.json"})


def test_bootstrap_deterministe_meme_graine() -> None:
    qrels = {f"q{i}": {f"c{i}": 1} for i in range(30)}
    runs = {
        "lexical": {f"q{i}": {f"x{i}": 0.9, f"c{i}": 0.5} for i in range(30)},
        "hybride": {f"q{i}": {f"c{i}": 0.9 if i % 2 == 0 else 0.4, f"x{i}": 0.6} for i in range(30)},
    }
    r1 = evaluer_ir_hors_ligne(qrels, runs, seed=123, n_bootstrap=300)
    r2 = evaluer_ir_hors_ligne(qrels, runs, seed=123, n_bootstrap=300)
    assert r1["comparaisons_appariees"] == r2["comparaisons_appariees"]
    assert r1["puissance_statistique"] == "faible"


def test_delegation_bench_beir() -> None:
    qrels = {"q1": {"c1": 1}}
    runs = {"lexical": {"q1": {"c1": 1.0}}}
    res = evaluer_runs_beir(qrels, runs, qrels_meta=_qrels_meta_valide(), seed=7, n_bootstrap=50)
    assert res["metriques"]["lexical"]["ndcg@10"] == pytest.approx(1.0)

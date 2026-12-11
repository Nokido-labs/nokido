"""NR SAVOIR-1b : attribution des rates du rappel aux 4 etages (lexical, dense, fusion, rerank) et ILLISIBLE."""
import sqlite3
from tools.bancs.banc_rappel_lexical import (
    ETAPES_PIPELINE,
    attribuer_etape_pipeline,
    attribuer_rates,
)


def _mini_con():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE corpus (id TEXT PRIMARY KEY)")
    con.execute("CREATE VIRTUAL TABLE mini USING fts5(id UNINDEXED, source UNINDEXED, contenu)")
    con.executemany("INSERT INTO corpus(id) VALUES (?)", [("d1",), ("d2",), ("d3",), ("d4",)])
    con.executemany(
        "INSERT INTO mini(id, source, contenu) VALUES (?, ?, ?)",
        [
            ("d1", "s1", "alpha beta"),
            ("d2", "s2", "gamma delta"),
            ("d3", "s3", "epsilon zeta"),
            ("d4", "s4", "eta theta"),
        ],
    )
    return con


class _FakeSidecar:
    def __init__(self, mapping):
        self.mapping = mapping

    def search(self, question, k=10, pool=50):
        return self.mapping.get(question, {})


def test_attribuer_etape_pipeline_4_etages():
    assert attribuer_etape_pipeline(["d1"], {"lexical": ["d1"], "dense": ["d1"], "fusion": ["d1"], "rerank": ["d1"]}) == "TROUVE"
    assert attribuer_etape_pipeline(["d1"], {"lexical": ["d1"], "dense": ["d1"], "fusion": ["d1"], "rerank": ["d2"]}) == "RETROGRADE_RERANK"
    assert attribuer_etape_pipeline(["d1"], {"lexical": ["d1"], "dense": [], "fusion": ["d2"], "rerank": ["d2"]}) == "ECARTE_FUSION"
    assert attribuer_etape_pipeline(["d1"], {"lexical": [], "dense": [], "fusion": ["d2"], "rerank": ["d2"]}) == "ABSENT_LEXICAL"


def test_etage_non_expose_est_illisible_jamais_lexical():
    assert attribuer_etape_pipeline(["d1"], {"lexical": [], "dense": None, "fusion": ["d2"], "rerank": ["d2"]}) == "ILLISIBLE"
    assert attribuer_etape_pipeline(["d1"], {"lexical": [], "dense": ["d2"], "fusion": None, "rerank": ["d2"]}) == "ILLISIBLE"
    assert attribuer_etape_pipeline(["d1"], {"lexical": [], "dense": ["d2"], "fusion": ["d2"], "rerank": None}) == "ILLISIBLE"


def test_attribuer_rates_avec_client_sidecar_simule():
    con = _mini_con()
    questions = [
        {"id": "q1", "question": "alpha", "sources_attendues": ["d1"]},
        {"id": "q2", "question": "gamma", "sources_attendues": ["d2"]},
        {"id": "q3", "question": "epsilon", "sources_attendues": ["d3"]},
        {"id": "q4", "question": "eta", "sources_attendues": ["d4"]},
        {"id": "q5", "question": "inconnu", "sources_attendues": ["d99"]},
    ]
    sidecar = _FakeSidecar({
        "alpha": {"dense": ["d1"], "fusion": ["d1"], "rerank": ["d1"]},
        "gamma": {"dense": ["d2"], "fusion": ["d2"], "rerank": []},
        "epsilon": {"dense": [], "fusion": [], "rerank": []},
        "eta": {"dense": None, "fusion": [], "rerank": []},
        "inconnu": {"dense": [], "fusion": [], "rerank": []},
    })
    res = attribuer_rates(questions, con, lambda q: q, k=10, client_sidecar=sidecar)
    con.close()
    assert set(res["par_etape"].keys()) == set(ETAPES_PIPELINE)
    by_id = {r["id"]: r["etape"] for r in res["rates"]}
    assert "q1" not in by_id
    assert by_id["q2"] == "RETROGRADE_RERANK"
    assert by_id["q3"] == "ECARTE_FUSION"
    assert by_id["q4"] == "ILLISIBLE"
    assert by_id["q5"] == "ABSENT_LEXICAL"

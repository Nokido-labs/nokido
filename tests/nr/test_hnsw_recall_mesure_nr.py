"""NR : mesure reelle de rappel@10 HNSW vs recherche exacte (vecteurs synthetiques).

Aucun acces a embeddings.db ni au serveur :8099 : vecteurs synthetiques clusterises.
Le rappel@10 est CALCULE dynamiquement face a IndexFlatIP, jamais une constante.
Verifie egalement le refus de chargement complet de faiss_index.bin et le plafond dur d'echantillon.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pytest

faiss = pytest.importorskip("faiss")

_RACINE = Path(__file__).resolve().parents[2]
if str(_RACINE) not in sys.path:
    sys.path.insert(0, str(_RACINE))

from tools.bancs.banc_hnsw_recall import (  # noqa: E402
    PLAFOND_ECHANTILLON,
    bench_palier,
    calculer_rappel_at_k,
    charger_textes_fts,
    comparer_ruflo,
    executer_banc,
    lire_parametres_vector_index,
    main,
    refuser_chargement_index_complet,
    stat_checkpoint_reel,
    trouver_point_croisement,
    valider_bornes_echantillon,
    verifier_absence_chargement_complet,
    verifier_plan_fts,
)

# Seuil minimal declare pour recall@10 sur grappes synthetiques avec les parametres reels de VectorIndex
SEUIL_RAPPEL_AT_10 = 0.90


def _vecteurs_clusterises(n: int, n_queries: int, dim: int = 1024, n_clusters: int = 32, seed: int = 7):
    """Genere des vecteurs L2-normalises autour de centroides (structure plus realiste que du bruit pur)."""
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(n_clusters, dim)).astype(np.float32)

    idx_c = rng.integers(0, n_clusters, size=n)
    corpus = centres[idx_c] + 0.35 * rng.normal(size=(n, dim)).astype(np.float32)
    corpus /= np.linalg.norm(corpus, axis=1, keepdims=True)

    idx_q = rng.integers(0, n_clusters, size=n_queries)
    queries = centres[idx_q] + 0.35 * rng.normal(size=(n_queries, dim)).astype(np.float32)
    queries /= np.linalg.norm(queries, axis=1, keepdims=True)
    return corpus, queries


def test_parametres_reels_vector_index():
    """Lit les parametres reels de app.forge_vector_index.VectorIndex."""
    p = lire_parametres_vector_index()
    assert p["dim"] == 1024
    assert p["M"] == 32
    assert p["efConstruction"] == 200
    assert p["efSearch"] == 64
    assert p["metric_est_ip"] is True


def test_rappel_calcule_non_constant_et_seuil():
    """Le rappel@10 est calcule face a IndexFlatIP, depasse le seuil declare et reagit a efSearch."""
    p = lire_parametres_vector_index()
    corpus, queries = _vecteurs_clusterises(n=1500, n_queries=100, dim=p["dim"], seed=11)

    res_nominal = bench_palier(
        corpus, queries, k=10,
        M=p["M"], ef_construction=p["efConstruction"], ef_search=p["efSearch"],
        warmup=5, mesurer_ckpt=True,
    )
    assert 0.0 <= res_nominal["recall_at_k"] <= 1.0
    assert res_nominal["recall_at_k"] >= SEUIL_RAPPEL_AT_10
    assert res_nominal["checkpoint_bytes"] is not None and res_nominal["checkpoint_bytes"] > 0
    assert res_nominal["hnsw_p50_ms"] > 0 and res_nominal["flat_p50_ms"] > 0
    assert res_nominal["hnsw_p95_ms"] >= res_nominal["hnsw_p50_ms"]
    assert res_nominal["flat_p95_ms"] >= res_nominal["flat_p50_ms"]

    # Preuve que le rappel n'est PAS une constante (piege ruflo 0.99) :
    # sur un corpus durci avec efSearch=1 et M=4, le rappel chute sous le nominal.
    rng = np.random.default_rng(99)
    c_dur = rng.normal(size=(1500, p["dim"])).astype(np.float32)
    c_dur /= np.linalg.norm(c_dur, axis=1, keepdims=True)
    q_dur = rng.normal(size=(100, p["dim"])).astype(np.float32)
    q_dur /= np.linalg.norm(q_dur, axis=1, keepdims=True)

    res_degrade = bench_palier(
        c_dur, q_dur, k=10, M=4, ef_construction=16, ef_search=1, warmup=2, mesurer_ckpt=False,
    )
    res_fort = bench_palier(
        c_dur, q_dur, k=10, M=p["M"], ef_construction=p["efConstruction"], ef_search=p["efSearch"],
        warmup=2, mesurer_ckpt=False,
    )
    assert res_degrade["recall_at_k"] < res_fort["recall_at_k"]


def test_calculer_rappel_at_k_exactitude():
    """Verifie la formule de rappel@k sur cas limites."""
    exact = np.array([[0, 1, 2, 3, 4, 5, 6, 7, 8, 9]], dtype=np.int64)
    assert calculer_rappel_at_k(exact, exact, k=10)["mean"] == 1.0

    disjoint = np.array([[10, 11, 12, 13, 14, 15, 16, 17, 18, 19]], dtype=np.int64)
    assert calculer_rappel_at_k(disjoint, exact, k=10)["mean"] == 0.0

    moitie = np.array([[0, 2, 4, 6, 8, 20, 21, 22, 23, 24]], dtype=np.int64)
    assert calculer_rappel_at_k(moitie, exact, k=10)["mean"] == 0.5


def test_garde_fts_refuse_balayage_et_count(tmp_path):
    """EXPLAIN QUERY PLAN refuse COUNT(*), lecture d'embedding et scan hors FTS."""
    db = tmp_path / "mini.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, embedding BLOB)")
    conn.execute("CREATE VIRTUAL TABLE rag_chunks_fts USING fts5(text, source, domain)")
    conn.execute("INSERT INTO rag_chunks_fts(text, source, domain) VALUES ('bonjour faiss hnsw', 'test', 'dev')")
    conn.commit()

    plan = verifier_plan_fts(conn, "SELECT rowid, text FROM rag_chunks_fts WHERE rag_chunks_fts MATCH ? LIMIT ?", ("faiss", 5))
    assert plan

    with pytest.raises(ValueError, match="interdite|COUNT"):
        verifier_plan_fts(conn, "SELECT COUNT(*) FROM rag_chunks_fts LIMIT 1", ())

    with pytest.raises(ValueError, match="interdite|embedding"):
        verifier_plan_fts(conn, "SELECT id, embedding FROM rag_chunks LIMIT 5", ())

    with pytest.raises(ValueError, match="LIMIT"):
        verifier_plan_fts(conn, "SELECT rowid, text FROM rag_chunks_fts WHERE rag_chunks_fts MATCH ?", ("faiss",))

    with pytest.raises(ValueError, match="rag_chunks"):
        verifier_plan_fts(conn, "SELECT id, text FROM rag_chunks LIMIT 5", ())

    conn.close()


def test_croisement_et_comparaison_ruflo():
    """Identifie le point de croisement et compare les paliers aux revendications ruflo."""
    paliers = [
        {"N": 2000, "recall_at_k": 0.992, "speedup_p50": 0.60},
        {"N": 5000, "recall_at_k": 0.985, "speedup_p50": 1.40},
        {"N": 20000, "recall_at_k": 0.978, "speedup_p50": 2.10},
    ]
    cr = trouver_point_croisement(paliers, "speedup_p50")
    assert cr["etat"] == "INTERPOLE"
    assert 2000 <= cr["n_croisement"] <= 5000

    comp = comparer_ruflo(paliers, cr)
    assert comp["5k_speedup_p50"]["confirme_docs"] is False
    assert comp["20k_speedup_p50"]["confirme_docs_1_9x"] is True


def test_stat_checkpoint_reel_sans_lecture(tmp_path):
    """stat_checkpoint_reel utilise stat() sans lire le contenu."""
    existant = tmp_path / "faiss_index.bin"
    existant.write_bytes(b"X" * 1234)
    absent = tmp_path / "absent.bin"

    res = stat_checkpoint_reel([existant, absent])
    assert res[0]["exists"] is True and res[0]["size_bytes"] == 1234
    assert res[1]["exists"] is False and res[1]["size_bytes"] is None


def test_refus_demarrage_si_chargement_faiss_index_complet(tmp_path):
    """Le banc refuse de demarrer si un chemin faiss_index.bin complet serait charge."""
    gros_index = tmp_path / "faiss_index.bin"
    gros_index.write_bytes(b"0" * 2048)

    with pytest.raises(RuntimeError, match="interdit"):
        refuser_chargement_index_complet(gros_index, max_size_bytes=512)

    with pytest.raises(RuntimeError, match="interdit"):
        refuser_chargement_index_complet(Path("%NOKIDO_DATA%\faiss_index.bin"))

    with pytest.raises(RuntimeError, match="interdit"):
        executer_banc(paliers=(100,), n_queries=10, index_path=gros_index)

    rc = main(["--paliers", "100", "--queries", "10", "--index-path", str(gros_index)])
    assert rc != 0


def test_ast_aucun_chargement_index_complet():
    """Garantit statiquement que banc_hnsw_recall.py ne charge jamais faiss.read_index ni VectorIndex.load."""
    verifier_absence_chargement_complet()

    with pytest.raises(RuntimeError, match="read_index"):
        verifier_absence_chargement_complet(source_text="import faiss\nidx = faiss.read_index('%NOKIDO_DATA%\faiss_index.bin')\n")

    with pytest.raises(RuntimeError, match="load"):
        verifier_absence_chargement_complet(source_text="vi.load()\n")

    with pytest.raises(RuntimeError, match="RAGEngine"):
        verifier_absence_chargement_complet(source_text="eng = RAGEngine()\n")


def test_plafond_dur_echantillon_borne(tmp_path):
    """Le plafond dur (2 000 chunks) refuse tout depassement avant acces DB ou reseau."""
    assert PLAFOND_ECHANTILLON == 2000

    with pytest.raises(ValueError, match="plafond"):
        valider_bornes_echantillon((2001,), 100)

    with pytest.raises(ValueError, match="plafond"):
        executer_banc(paliers=(2000, 5000), n_queries=100)

    with pytest.raises(ValueError, match="plafond"):
        charger_textes_fts(tmp_path / "absent.db", n_corpus=2001, n_queries=10)

    rc = main(["--paliers", "5000", "--queries", "100"])
    assert rc != 0

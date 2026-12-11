"""NR — GraphStudio.node2vec ne fabrique plus des embeddings nuls en silence.

Constat campagne UI du 23/11 : la page /graph/ affichait node2vec « reussi » avec
tous les points a [0,0]. Cause : `except ImportError` rendait `np.zeros` -- une
absence de capacite deguisee en resultat (UNKNOWN lu comme valeur). Le module
doit lever une erreur nommee ; l'endpoint la rend en 500 avec son message.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

nx = pytest.importorskip("networkx")
studio = pytest.importorskip("forge_graph_studio")


def test_node2vec_absent_rend_des_embeddings_reels(monkeypatch):
    """23/11 : py314 n'a aucune roue gensim moderne (pip ne trouve que 0.10.1, KO avec
    scipy 1.18). La voie matricielle (marches p/q + PPMI + SVD) remplace le paquet."""
    np = pytest.importorskip("numpy")
    monkeypatch.setitem(sys.modules, "node2vec", None)  # import -> ImportError
    gs = studio.GraphStudio.__new__(studio.GraphStudio)
    gs.G = nx.karate_club_graph()
    emb = gs.node2vec(dim=8, walk_length=10, num_walks=5)
    assert emb.shape == (34, 8)
    assert np.isfinite(emb).all()
    assert np.abs(emb).sum() > 0, "embeddings tous nuls : le defaut du 23/11 revient"
    emb2 = gs.node2vec(dim=8, walk_length=10, num_walks=5)
    assert np.allclose(emb, emb2), "graine fixe : deux appels identiques"

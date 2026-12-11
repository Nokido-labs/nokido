"""NR 04/12 (owner, 3e analyse collée) : « savoir combien de savoir Nokido possède sans savoir le retrouver ».
L'épreuve de récupérabilité de forge_veille_serving_audit interroge rag_fts MATCH : elle est LEXICALE. Une source
reçoit désormais un verdict de REPRÉSENTATION distinct : LEXICAL_ONLY / DENSE_PENDING / DENSE_SERVABLE /
HYBRID_SERVABLE / REFUSED_BY_POLICY / NON_RECUPERABLE / UNKNOWN. La politique (forge_tier_policy.is_hot_tier)
sépare l'exclusion VOULUE de la dette de vectorisation ; une épreuve dense non faite ou impossible = UNKNOWN,
jamais un « non »."""
from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_veille_serving_audit as A  # noqa: E402

DDL = """
CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, embedding BLOB,
    domain TEXT, role_hint TEXT, created_at TEXT);
CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, source UNINDEXED, text);
"""
URL = "https://arxiv.org/abs/2101.09077v1"
REPO = "github:hilzlzl/reliable-deep-research/src/evidence.py"
TEXTE = "An Empirical Study of Flaky Tests in Python. We analysed 876186 test cases from 22352 projects."
VEC = b"\x00" * 4096  # 1024 float32
_N = [0]


def _base(tmp_path, source=URL, domain="watch_veille", embedding=VEC):
    _N[0] += 1
    p = tmp_path / ("rep_%d.db" % _N[0])
    c = sqlite3.connect(p)
    c.executescript(DDL)
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?,?,?)",
              ("c1", source, TEXTE, embedding, domain, "veille:x", datetime.now(timezone.utc).isoformat()))
    c.execute("INSERT INTO rag_fts VALUES (?,?,?)", ("c1", source, TEXTE))
    c.commit()
    c.close()
    return str(p)


def _rep(base, source=URL, **kw):
    return A.auditer_source(source, db_path=base, **kw)["representation"]


def test_eligible_sans_vecteur_dense_pending(tmp_path):
    assert _rep(_base(tmp_path, embedding=None), question="flaky tests") == "DENSE_PENDING"


def test_exclu_par_la_politique(tmp_path):
    b = _base(tmp_path, source=REPO, domain="ext_repo", embedding=None)
    assert _rep(b, source=REPO, question="flaky tests") == "REFUSED_BY_POLICY"


def test_hybride(tmp_path):
    assert _rep(_base(tmp_path), question="flaky tests", dense_fn=lambda q: ["c1"]) == "HYBRID_SERVABLE"


def test_dense_seul(tmp_path):
    assert _rep(_base(tmp_path), question="instabilite des essais", dense_fn=lambda q: ["c1"]) == "DENSE_SERVABLE"


def test_vecteur_present_mais_dense_ne_la_ramene_pas(tmp_path):
    assert _rep(_base(tmp_path), question="flaky tests", dense_fn=lambda q: ["autre"]) == "LEXICAL_ONLY"


def test_aucune_voie(tmp_path):
    assert _rep(_base(tmp_path), question="cuisine japonaise", dense_fn=lambda q: []) == "NON_RECUPERABLE"


def test_epreuve_dense_impossible_unknown(tmp_path):
    def panne(q):
        raise ConnectionError("sidecar :8098 muet")
    f = A.auditer_source(URL, db_path=_base(tmp_path), question="flaky tests", dense_fn=panne)
    assert f["representation"] == "UNKNOWN" and any("dense" in m for m in f["manques"]), f


def test_epreuve_dense_non_demandee_unknown(tmp_path):
    assert _rep(_base(tmp_path), question="flaky tests") == "UNKNOWN"


def test_epreuve_dense_par_defaut_un_texte_un_vecteur_plat(monkeypatch):
    """Mesure 04/12 (job_a61353fda912) : _llama8099_call prend une LISTE de textes ; lui passer une chaine embeddait
    chaque CARACTERE (44 vecteurs pour 44 caracteres), Qdrant refusait (« Conversion between multi and regular
    vectors failed ») et les 96 epreuves denses de la mesure rendaient UNKNOWN. Un texte -> UN vecteur plat 1024D."""
    import forge_embed_router as E
    import forge_faiss_sidecar as F
    vus = {}

    def _emb(texts, timeout=60.0):
        vus["texts"] = texts
        return [[0.5] * 1024 for _ in texts]

    def _search(qvec, k=10, host="127.0.0.1", port=8097, timeout=1.5):
        vus["qvec"] = qvec
        return [("c1", 0.9)]
    monkeypatch.setattr(E, "_llama8099_call", _emb)
    monkeypatch.setattr(F, "search_remote", _search)
    assert A._dense_par_defaut("flaky tests in python") == ["c1"]
    assert vus["texts"] == ["flaky tests in python"], vus.get("texts")
    assert len(vus["qvec"]) == 1024 and isinstance(vus["qvec"][0], float)


def test_vecteur_de_mauvaise_dimension_pas_exploitable(tmp_path):
    b = _base(tmp_path, embedding=b"\x00" * 8)
    assert _rep(b, question="flaky tests", dense_fn=lambda q: ["c1"]) == "DENSE_PENDING"

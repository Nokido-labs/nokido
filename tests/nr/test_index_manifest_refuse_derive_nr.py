"""NR : manifeste d'identite de l'index vectoriel, refus si derive.

Base SQLite FACTICE en tmp_path, vecteurs synthetiques. Jamais load() ni embeddings.db reel.
"""
import json
import sqlite3

import numpy as np
import pytest

faiss = pytest.importorskip("faiss")

from app.forge_vector_index import VectorIndex  # noqa: E402

DIM = 8


def _idx(tmp_path, embed_model="m-A", dim=DIM, **kw):
    db = tmp_path / "fake.db"
    sqlite3.connect(str(db)).close()
    return VectorIndex(db_path=db, dim=dim, index_type="flat",
                       checkpoint_path=tmp_path / "ckpt" / "faiss.bin",
                       embed_model=embed_model, **kw)


def _built(tmp_path, **kw):
    vi = _idx(tmp_path, **kw)
    rng = np.random.default_rng(0)
    vi._index = vi._make_faiss_index()
    vi._loaded = True
    for i in range(5):
        v = rng.normal(size=vi.dim).astype(np.float32)
        vi.add(f"c{i}", v)
    return vi


def _manifest(vi):
    return vi._checkpoint.with_name(vi._checkpoint.name + ".manifest.json")


def test_conforme_meme_config(tmp_path):
    a = _built(tmp_path)
    q = np.ones(DIM, dtype=np.float32)
    avant = a._index.search(q.reshape(1, -1) / np.linalg.norm(q), 3)
    a.save_checkpoint()
    m = json.loads(_manifest(a).read_text(encoding="utf-8"))
    assert m["schema"] == "nokido.index_manifest/1"
    assert m["embed_model"] == "m-A" and m["dim"] == DIM and m["n_vecteurs"] == 5
    assert not list(a._checkpoint.parent.glob("*.tmp"))
    b = _idx(tmp_path)
    assert b.load_checkpoint() is True
    assert b.manifest_state == "CONFORME"
    apres = b._index.search(q.reshape(1, -1) / np.linalg.norm(q), 3)
    assert np.array_equal(avant[1], apres[1]) and np.allclose(avant[0], apres[0])


@pytest.mark.parametrize("kw", [{"embed_model": "m-B"}, {"dim": 16}])
def test_derive_refuse(tmp_path, kw, caplog):
    _built(tmp_path).save_checkpoint()
    b = _idx(tmp_path, **kw)
    with caplog.at_level("WARNING"):
        assert b.load_checkpoint() is False
    assert b.manifest_state == "DERIVE"
    assert b._index is None
    assert any(r.levelname == "WARNING" and ("embed_model" in r.message or "dim" in r.message)
               for r in caplog.records)
    assert b.health()["healthy"] is False


def test_manifeste_absent_inconnu_charge(tmp_path):
    a = _built(tmp_path)
    a.save_checkpoint()
    _manifest(a).unlink()
    b = _idx(tmp_path)
    assert b.load_checkpoint() is True
    assert b.manifest_state == "INCONNU"
    assert b._index is not None
    assert b.health()["healthy"] is False


def test_manifeste_corrompu_inconnu_sans_exception(tmp_path):
    a = _built(tmp_path)
    a.save_checkpoint()
    _manifest(a).write_text("{pas du json", encoding="utf-8")
    b = _idx(tmp_path)
    assert b.load_checkpoint() is True
    assert b.manifest_state == "INCONNU"
    assert b.health()["healthy"] is False

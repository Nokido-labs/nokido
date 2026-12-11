"""NR 19/11 : la porte d'import Kaggle compare via l'embedder SOUVERAIN :8099, jamais via la cascade.

Mesure : contrat de tools/forge_kaggle_embed_import.py = « re-embed via l'embedder SOUVERAIN :8099 ». Le code appelait
`forge_embed_router.embed`, cascade complete : quand llama8099 etait saute, la porte comparait contre Cloudflare
(« daily free allocation of 10,000 neurons » epuise -> rc=2, deux relances de chaine perdues) alors que :8099 repondait.
"""
import importlib.util
import sqlite3
import sys
import types
from pathlib import Path

import numpy as np
import pytest

RACINE = Path(__file__).resolve().parents[2]


def _charger(monkeypatch, tmp_path, local, cascade_appelee):
    ids = np.array(["c%03d" % i for i in range(8)])
    rng = np.random.default_rng(0)
    vecs = rng.standard_normal((8, 1024)).astype(np.float16)
    entree = tmp_path / "out"
    entree.mkdir()
    np.savez(entree / "vecs_chaud_1.npz", ids=ids, vecs=vecs)
    db = tmp_path / "e.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, embedding BLOB)")
    con.executemany("INSERT INTO rag_chunks VALUES (?, ?, NULL)", [(str(i), "texte %s" % i) for i in ids])
    con.commit()
    con.close()
    vec_par_texte = {"texte %s" % i: [float(x) for x in v.astype(np.float32)] for i, v in zip(ids, vecs)}

    faux = types.ModuleType("nokido_agent.app.forge_embed_router")

    def _cascade(*a, **kw):
        cascade_appelee.append(1)
        raise AssertionError("la porte ne doit jamais passer par la cascade (Cloudflare)")

    faux.embed = _cascade
    faux._embed_llama8099 = (lambda t, timeout=30.0: vec_par_texte[t]) if local else (lambda t, timeout=30.0: None)
    for nom in ("nokido_agent", "nokido_agent.app"):
        monkeypatch.setitem(sys.modules, nom, sys.modules.get(nom) or types.ModuleType(nom))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_embed_router", faux)
    spec = importlib.util.spec_from_file_location("forge_kaggle_embed_import_nr", RACINE / "tools" / "forge_kaggle_embed_import.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "IN_DIR", entree)
    monkeypatch.setattr(mod, "DB", db)
    monkeypatch.setattr(mod, "GATE_N", 8)
    return mod, db


def test_porte_compare_via_8099_et_importe(monkeypatch, tmp_path):
    cascade = []
    mod, db = _charger(monkeypatch, tmp_path, local=True, cascade_appelee=cascade)
    assert mod.main() == 0
    assert cascade == []
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM rag_chunks WHERE embedding IS NOT NULL").fetchone()[0] == 8


def test_local_injoignable_abstention_sans_cascade(monkeypatch, tmp_path):
    cascade = []
    mod, db = _charger(monkeypatch, tmp_path, local=False, cascade_appelee=cascade)
    assert mod.main() == 2, "local injoignable = abstention (rc 2), aucune ecriture"
    assert cascade == [], "jamais de repli vers la cascade (quota Cloudflare, autre preuve)"
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM rag_chunks WHERE embedding IS NOT NULL").fetchone()[0] == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))

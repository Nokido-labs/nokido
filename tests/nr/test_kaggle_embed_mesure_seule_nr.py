"""NR pilote bge-m3 T4 (owner 02/12 soir, « mesure seule ») : la porte cosinus de forge_kaggle_embed_import se joue
SANS toucher la base RAG -- textes lus dans le lot exporte (jsonl.gz), comparaison a :8099, verdict imprime, aucune
connexion sqlite. Embedder et fichiers simules."""
import gzip
import importlib.util
import json
import sqlite3
from pathlib import Path

import numpy as np

RACINE = Path(__file__).resolve().parents[2]


def _module():
    spec = importlib.util.spec_from_file_location("kei", RACINE / "tools" / "forge_kaggle_embed_import.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _prepare(tmp_path, n=60):
    rng = np.random.default_rng(0)
    ids = np.array(["c%03d" % i for i in range(n)])
    vecs = rng.standard_normal((n, 1024)).astype(np.float16)
    out = tmp_path / "out"
    out.mkdir()
    np.savez(out / "vecs_00.npz", ids=ids, vecs=vecs)
    lot = tmp_path / "lot.jsonl.gz"
    with gzip.open(lot, "wt", encoding="utf-8") as fh:
        for i in ids:
            fh.write(json.dumps({"id": str(i), "text": "texte " + str(i)}) + "\n")
    return out, lot, dict(zip(("texte " + str(i) for i in ids), vecs))


def _brancher(monkeypatch, m, out, table):
    import nokido_agent.app.forge_embed_router as R
    monkeypatch.setattr(m, "IN_DIR", out)
    monkeypatch.setattr(R, "_embed_llama8099", lambda t, timeout=60.0: [float(x) for x in table[t]])

    def _interdit(*a, **k):
        raise AssertionError("connexion a la base en mesure seule")
    monkeypatch.setattr(sqlite3, "connect", _interdit)


def test_mesure_seule_lit_le_lot_et_ne_touche_pas_la_base(monkeypatch, tmp_path, capsys):
    m = _module()
    out, lot, table = _prepare(tmp_path)
    _brancher(monkeypatch, m, out, table)
    monkeypatch.setattr("sys.argv", ["x", "--mesure-seule", "--lot", str(lot)])
    assert m.main() == 0
    sortie = capsys.readouterr().out
    assert "MESURE SEULE" in sortie and "GATE: n=48" in sortie and "written" not in sortie


def test_mesure_seule_echec_de_porte_rend_3(monkeypatch, tmp_path, capsys):
    m = _module()
    out, lot, table = _prepare(tmp_path)
    table = {k: -v for k, v in table.items()}  # vecteurs opposes : cosinus -1
    _brancher(monkeypatch, m, out, table)
    monkeypatch.setattr("sys.argv", ["x", "--mesure-seule", "--lot", str(lot)])
    assert m.main() == 3
    assert "gate FAIL" in capsys.readouterr().out


def test_mesure_seule_sans_lot_refuse(monkeypatch, tmp_path):
    m = _module()
    out, _lot, table = _prepare(tmp_path)
    _brancher(monkeypatch, m, out, table)
    monkeypatch.setattr("sys.argv", ["x", "--mesure-seule"])
    assert m.main() == 2

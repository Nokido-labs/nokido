"""NR forge_maintenance_arret : decision de bascule, FTS5 reconnues, bascule qui GARDE l'ancienne base,
abandon propre si la base est tenue (Windows), aucune ligne perdue."""
import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest

_P = Path(__file__).resolve().parents[2] / "tools" / "forge_maintenance_arret.py"
_spec = importlib.util.spec_from_file_location("forge_maintenance_arret", _P)
ma = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ma)


def _base(p: Path, n: int = 400) -> None:
    c = sqlite3.connect(str(p))
    c.execute("PRAGMA journal_mode=wal")
    c.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, text TEXT)")
    c.execute("CREATE VIRTUAL TABLE rag_chunks_fts USING fts5(text, content='rag_chunks', content_rowid='rowid')")
    c.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text)")
    for i in range(n):
        t = f"fragment {i} " + "x" * 2000
        c.execute("INSERT INTO rag_chunks VALUES(?,?)", (f"id{i}", t))
        c.execute("INSERT INTO rag_fts VALUES(?,?)", (f"id{i}", t))
    c.execute("INSERT INTO rag_chunks_fts(rag_chunks_fts) VALUES('rebuild')")
    c.execute("DELETE FROM rag_chunks WHERE rowid % 2 = 0")  # pages a recuperer
    c.commit()
    c.close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    base, travail = tmp_path / "v" / "embeddings.db", tmp_path / "e"
    base.parent.mkdir()
    _base(base)
    monkeypatch.setattr(ma, "BASE", base)
    monkeypatch.setattr(ma, "TRAVAIL", travail)
    return base, travail


def test_decider_bascule_seuil_et_entrees_nulles():
    assert ma.decider_bascule(100, 90, 0.05) == (True, 0.1)
    assert ma.decider_bascule(100, 98, 0.05)[0] is False
    assert ma.decider_bascule(0, 10, 0.05) == (False, 0.0)


def test_tables_fts5_sans_tables_d_ombre(env):
    c = sqlite3.connect(str(env[0]))
    assert sorted(ma.tables_fts5(c)) == ["rag_chunks_fts", "rag_fts"]
    c.close()


def test_bascule_garde_l_ancienne_et_ne_perd_aucune_ligne(env):
    base, travail = env
    res = ma.executer(basculer=True, seuil=0.01)
    assert res["ok"] and res["etat"] == "BASCULE", res
    assert Path(res["ancienne_gardee"]).exists()
    c = sqlite3.connect(str(base))
    assert c.execute("SELECT count(*) FROM rag_chunks").fetchone()[0] == 200
    assert c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    c.close()


def test_sans_basculer_la_base_reste_en_place(env):
    base, _ = env
    res = ma.executer(basculer=False, seuil=0.01)
    assert res["etat"] == "SANS_BASCULE" and base.exists()
    assert "pragma_optimize" in res["optimise_base"]


@pytest.mark.skipif(sys.platform != "win32", reason="verrou de fichier Windows")
def test_base_tenue_abandon_illisible_et_base_intacte(env):
    base, _ = env
    tenue = open(base, "rb")  # une poignee ouverte = un service pas arrete
    try:
        res = ma.executer(basculer=True, seuil=0.01)
    finally:
        tenue.close()
    assert res["ok"] is False and res["etat"] == "ILLISIBLE"
    assert base.exists()

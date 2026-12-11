"""NR 17/11 : la phase NREM3 ne reconstruit plus d'index FTS d'elle-meme (le 'rebuild' FTS5 reindexe active=0 et
aurait defait ~470 k desactivations + reecrit des Go chaque nuit) ; la purge des fantomes ne balaie plus rag_fts."""
import sqlite3
from pathlib import Path

import pytest

from nokido_agent.app import forge_circadian as fc
from nokido_agent.app import forge_self_correction as fsc


def _boum(*a, **k):
    raise AssertionError("aucune reconstruction / connexion attendue")


@pytest.fixture
def nuit(tmp_path, monkeypatch):
    (tmp_path / "app").mkdir()
    (tmp_path / "RAG").mkdir()
    c = sqlite3.connect(str(tmp_path / "RAG" / "embeddings.db"))
    c.execute("CREATE TABLE rag_chunks(id TEXT)")
    c.execute("CREATE TABLE rag_fts_docsize(id INTEGER)")
    c.execute("CREATE TABLE rag_chunks_fts_docsize(id INTEGER)")
    c.executemany("INSERT INTO rag_chunks VALUES(?)", [(str(i),) for i in range(30_000)])
    c.commit()
    c.close()  # docsize vides : ecart 30 000 > seuil 20 000
    monkeypatch.setattr(fc, "__file__", str(tmp_path / "app" / "forge_circadian.py"))
    monkeypatch.setattr(fc, "current_phase", lambda: fc.Phase.NREM3)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("NOKIDO_FTS_REBUILD", raising=False)
    monkeypatch.setattr(fsc, "rebuild_chunks_fts_index", _boum)
    monkeypatch.setattr(fsc, "rebuild_fts_index", _boum)
    return tmp_path


def test_nrem3_constate_sans_reconstruire(nuit, monkeypatch):
    # pytest REPOSE PYTEST_CURRENT_TEST a la phase d'appel : le retirer dans la fixture ne suffit pas.
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    res = fc._reconstruire_index_fts()
    assert res["fts"] == "constat" and res["ecart_rag_chunks_fts"] == 30_000, res
    assert "suspendu" in res["rebuild"]


def test_interrupteur_explicite_rend_la_reconstruction(nuit, monkeypatch):
    monkeypatch.setenv("NOKIDO_FTS_REBUILD", "1")
    appels = []
    monkeypatch.setattr(fsc, "rebuild_chunks_fts_index", lambda verbeux=False: appels.append(1) or {"ok": True})
    import nokido_agent.tools.forge_fts_repair as fr
    monkeypatch.setattr(fr, "ingestion_active", lambda: [])
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    res = fc._reconstruire_index_fts()
    assert res["fts"] == "reconstruit" and appels == [1], res


def test_purge_fantomes_sans_objet_ne_touche_pas_la_base(monkeypatch):
    """Contenu externe (2026-11-18) : aucun fantome possible, la purge rend sans ouvrir la base."""
    monkeypatch.delenv("NOKIDO_PURGE_FANTOMES", raising=False)
    monkeypatch.setattr(fsc.sqlite3, "connect", _boum)
    res = fsc.purge_rag_fts_fantomes()
    assert res["ok"] is True and res["supprimees"] == 0 and "sans objet" in res["raison"], res

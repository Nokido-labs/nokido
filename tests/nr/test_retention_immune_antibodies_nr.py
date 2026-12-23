"""NR : immune_antibodies est bornee dans le temps par forge_log_retention (firehose, commit 1eb264cd9).

Le declin interne de forge_immune_adaptive ne retire que les anticorps vus < 3 fois : sans cette purge, les
autres s'accumulaient sans borne. Base temporaire, jamais RAG/embeddings.db.
"""
# pylint: disable=redefined-outer-name
from __future__ import annotations

import importlib
import sqlite3
import time

import pytest


@pytest.fixture()
def retention(tmp_path, monkeypatch):
    """Module reel, ROOT redirige vers une base temporaire au schema de forge_immune_adaptive."""
    mod = importlib.import_module("nokido_agent.tools.forge_log_retention")
    (tmp_path / "RAG").mkdir()
    con = sqlite3.connect(str(tmp_path / "RAG" / "embeddings.db"))
    con.execute("CREATE TABLE immune_antibodies (signature_hash TEXT PRIMARY KEY, pattern TEXT, kind TEXT, "
                "count INTEGER, first_seen TEXT, last_seen TEXT, severity REAL, confidence REAL)")
    vieux = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 400 * 86400))
    recent = time.strftime("%Y-%m-%dT%H:%M:%S")
    con.executemany("INSERT INTO immune_antibodies VALUES (?,?,?,?,?,?,?,?)",
                    [("a", "p1", "injection", 50, vieux, vieux, 0.8, 0.9),
                     ("b", "p2", "injection", 50, recent, recent, 0.8, 0.9)])
    con.commit()
    con.close()
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    return mod, tmp_path / "RAG" / "embeddings.db"


def _restants(db):
    con = sqlite3.connect(str(db))
    try:
        return sorted(r[0] for r in con.execute("SELECT signature_hash FROM immune_antibodies"))
    finally:
        con.close()


def test_anticorps_non_revu_depuis_un_an_retire_meme_frequent(retention):
    """Un anticorps vu 50 fois mais pas depuis 400 jours sort ; le recent reste."""
    mod, db = retention
    r = mod._purge_immune_antibodies(False)  # pylint: disable=protected-access
    assert r["immune_antibodies_purged"] == 1, r
    assert _restants(db) == ["b"]


def test_dry_run_ne_retire_rien(retention):
    """Simulation : compte sans supprimer."""
    mod, db = retention
    r = mod._purge_immune_antibodies(True)  # pylint: disable=protected-access
    assert r["immune_antibodies_purged"] == 1 and r["dry_run"] is True
    assert _restants(db) == ["a", "b"]


def test_purge_enregistree_dans_run_retention():
    """La purge est appelee par le cycle de retention, pas seulement definie."""
    src = importlib.import_module("nokido_agent.tools.forge_log_retention").__file__
    with open(src, encoding="utf-8") as f:
        assert '"immune_antibodies": _purge_immune_antibodies(dry)' in f.read()

"""NR 30/11 (faute mesurée, owner « relis le dépôt du défi ») : une ingestion par défaut (fiche-dépôt) a DÉSACTIVÉ les 89
chunks du contenu de anthropics/original_performance_takehome (active=0, superseded_by=<fiche>, sortis du FTS, job_e3056cf6845d) ;
la ré-ingestion `--integral` les a SAUTÉS par existence d'id (job_3b52e653a658 : skipped_dedup 89, inserted 0) -> le contenu
restait hors recherche.

Contrat : `index()` RÉACTIVE un chunk existant désactivé PAR LA FICHE de ce dépôt (active=1, superseded_by NULL, entrée FTS
rétablie) ; un chunk désactivé pour une autre raison reste désactivé (jamais ressusciter une rétractation) ; un chunk actif
reste « déjà présent ».
"""
import sqlite3
import sys
from pathlib import Path

_R = Path(__file__).resolve().parents[2]
for _p in (str(_R / "tools"), str(_R)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import forge_ingest_github_repo as G  # noqa: E402

SLUG = "o/r"


def _base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, created_at INTEGER, "
              "active INTEGER DEFAULT 1, superseded_by TEXT)")
    c.execute("CREATE VIRTUAL TABLE rag_chunks_fts USING fts5(text, source, domain, content='rag_chunks', "
              "content_rowid='rowid')")
    return c


def _poser(c, cid, src, texte, active, sup, indexer):
    c.execute("INSERT INTO rag_chunks (id, source, text, domain, created_at, active, superseded_by) VALUES (?,?,?,?,0,?,?)",
              (cid, src, texte, "ext_repo", active, sup))
    if indexer:
        rid = c.execute("SELECT rowid FROM rag_chunks WHERE id=?", (cid,)).fetchone()[0]
        c.execute("INSERT INTO rag_chunks_fts(rowid, text, source, domain) VALUES (?,?,?,?)", (rid, texte, src, "ext_repo"))


def _brancher(monkeypatch, c, lignes):
    monkeypatch.setattr(G, "lignes_a_indexer", lambda fichiers, slug: lignes)
    monkeypatch.setattr(G, "filtrer_injections", lambda ls: (ls, []))
    monkeypatch.setattr(G, "write_retry", lambda op: op(c))


def _fts(c, mot):
    return [r[0] for r in c.execute("SELECT source FROM rag_chunks_fts WHERE rag_chunks_fts MATCH ?", (mot,))]


def test_integral_reactive_ce_que_la_fiche_a_remplace(monkeypatch):
    c = _base()
    fiche = "github:%s/%s" % (SLUG, G.FICHE_NOM)
    _poser(c, "c1", "github:o/r/problem.py", "enable_pause machine", 0, fiche, indexer=False)
    _brancher(monkeypatch, c, [("c1", "github:o/r/problem.py", "enable_pause machine")])
    r = G.index([], SLUG, "ext_repo")
    assert r.get("reactives") == 1 and r["inserted"] == 0
    assert c.execute("SELECT active, superseded_by FROM rag_chunks WHERE id='c1'").fetchone() == (1, None)
    assert _fts(c, "enable_pause") == ["github:o/r/problem.py"]


def test_retractation_d_une_autre_cause_reste_desactivee(monkeypatch):
    c = _base()
    _poser(c, "c2", "github:o/r/perf_takehome.py", "kernel builder", 0, "verite:retractation", indexer=False)
    _brancher(monkeypatch, c, [("c2", "github:o/r/perf_takehome.py", "kernel builder")])
    r = G.index([], SLUG, "ext_repo")
    assert r.get("reactives", 0) == 0 and r["skipped_dedup"] == 1
    assert c.execute("SELECT active FROM rag_chunks WHERE id='c2'").fetchone() == (0,)
    assert _fts(c, "kernel") == []


def test_chunk_actif_reste_deja_present(monkeypatch):
    c = _base()
    _poser(c, "c3", "github:o/r/Readme.md", "readme cycles", 1, None, indexer=True)
    _brancher(monkeypatch, c, [("c3", "github:o/r/Readme.md", "readme cycles")])
    r = G.index([], SLUG, "ext_repo")
    assert r["skipped_dedup"] == 1 and r.get("reactives", 0) == 0
    assert _fts(c, "readme") == ["github:o/r/Readme.md"]

"""NR 30/11 : un INSERT OR IGNORE sur un id EXISTANT ne doit ni desindexer la ligne ni corrompre rag_fts.

Mesure du 30/11 (base jetable, triggers de production, job_1afb2408cf7a) : le trigger BEFORE INSERT `rag_fts_bi`
emettait le 'delete' FTS5 AVANT que la contrainte d'unicite fasse IGNORER la ligne -> la ligne restait active mais
sortait de l'index, et `integrity-check` rendait « database disk image is malformed » des le 1er OR IGNORE (meme texte
identique, cas d'une re-ingestion). Recasse de V: apres le rebuild du 27/11 (temoins mcp, config). ~35 ecrivains
`INSERT OR IGNORE INTO rag_chunks` (cliquet du 01/10), dont tools/forge_ingest_github_repo.py.
Le DDL vit dans tools/forge_rag_fts_migration.py (TRIGGERS) : le NR passe par son `appliquer`, chemin reel.
"""
import importlib.util
import sqlite3
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


def _migration():
    spec = importlib.util.spec_from_file_location("forge_rag_fts_migration",
                                                  RACINE / "tools" / "forge_rag_fts_migration.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


INS = "INSERT %s INTO rag_chunks(id, text, source, domain) VALUES (?, ?, ?, ?)"


def _base(tmp_path, n=20):
    con = sqlite3.connect(tmp_path / "rag.db", isolation_level=None)
    con.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, active INTEGER DEFAULT 1)")
    r = _migration().appliquer(con, reconstruire=True)
    assert r.get("ok", True) is not False, r
    for k in range(n):
        con.execute(INS % "", ("t%d" % k, "mcp config texte %d" % k, "s", "d"))
    return con


def _sain(con):
    con.execute("INSERT INTO rag_fts(rag_fts, rank) VALUES('integrity-check', 1)")   # leve si malformed
    actifs = con.execute("SELECT count(*) FROM rag_chunks WHERE coalesce(active, 1) = 1 AND text LIKE '%mcp%'").fetchone()[0]
    trouves = len(con.execute("SELECT rowid FROM rag_fts WHERE rag_fts MATCH '\"mcp\"'").fetchall())
    assert trouves == actifs, (trouves, actifs)


SCENARIOS = {
    "or_ignore_x1": [("OR IGNORE", "t3", "mcp config autre")],
    "or_ignore_x2": [("OR IGNORE", "t3", "mcp config autre")] * 2,
    "or_ignore_meme_texte": [("OR IGNORE", "t3", "mcp config texte 3")],
    "or_ignore_puis_replace": [("OR IGNORE", "t3", "mcp config autre"), ("OR REPLACE", "t3", "mcp config v3")],
    "replace_x2": [("OR REPLACE", "t3", "mcp config autre")] * 2,
    "replace_du_rowid_maximal": [("OR REPLACE", "t19", "mcp config dernier")],
}


@pytest.mark.parametrize("nom", sorted(SCENARIOS))
def test_insertions_sur_id_existant_gardent_l_index_sain(tmp_path, nom):
    con = _base(tmp_path)
    for mode, cid, texte in SCENARIOS[nom]:
        con.execute(INS % mode, (cid, texte, "s", "d"))
    _sain(con)


def test_attente_bornee_a_une_ligne(tmp_path):
    """Gate anti-croissance (b388ef6e6) : des OR IGNORE en serie ne doivent pas accumuler l'attente."""
    con = _base(tmp_path)
    for k in range(10):
        con.execute(INS % "OR IGNORE", ("t%d" % k, "mcp config bis", "s", "d"))
    assert con.execute("SELECT count(*) FROM rag_fts_attente").fetchone()[0] <= 1
    con.execute(INS % "", ("neuf", "mcp config neuf", "s", "d"))
    assert con.execute("SELECT count(*) FROM rag_fts_attente").fetchone()[0] <= 1
    _sain(con)


def _repair():
    spec = importlib.util.spec_from_file_location("forge_fts_repair", RACINE / "tools" / "forge_fts_repair.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _base_chunks(tmp_path, n=20):
    """rag_chunks_fts (contenu externe sur rag_chunks, sans filtre active) avec le DDL REEL de forge_fts_repair."""
    rep = _repair()
    con = sqlite3.connect(tmp_path / "rag_chunks.db", isolation_level=None)
    con.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, active INTEGER DEFAULT 1)")
    con.execute("CREATE VIRTUAL TABLE rag_chunks_fts USING fts5(text, source, domain, content='rag_chunks', content_rowid='rowid')")
    for ddl in getattr(rep, "_ATTENTE_DDL", ()):
        con.execute(ddl)
    for ddl in rep._TRIGGERS.values():
        con.execute(ddl)
    for k in range(n):
        con.execute(INS % "", ("t%d" % k, "mcp config texte %d" % k, "s", "d"))
    return con


def _sain_chunks(con):
    con.execute("INSERT INTO rag_chunks_fts(rag_chunks_fts, rank) VALUES('integrity-check', 1)")
    lignes = con.execute("SELECT count(*) FROM rag_chunks WHERE text LIKE '%mcp%'").fetchone()[0]
    trouves = len(con.execute("SELECT rowid FROM rag_chunks_fts WHERE rag_chunks_fts MATCH '\"mcp\"'").fetchall())
    assert trouves == lignes, (trouves, lignes)


@pytest.mark.parametrize("nom", sorted(SCENARIOS))
def test_rag_chunks_fts_insertions_sur_id_existant_gardent_l_index_sain(tmp_path, nom):
    """Meme defaut sur l'autre table FTS : rag_chunks_fts_bi (tools/forge_fts_repair.py) emettait le 'delete' en BEFORE."""
    con = _base_chunks(tmp_path)
    for mode, cid, texte in SCENARIOS[nom]:
        con.execute(INS % mode, (cid, texte, "s", "d"))
    _sain_chunks(con)


def test_firehose_ne_signale_pas_l_attente_bornee():
    """Gate firehose (b388ef6e6, 71b421974) : rag_fts_attente est bornee par schema, declaree dans forge_log_retention."""
    spec = importlib.util.spec_from_file_location("forge_firehose_guard", RACINE / "tools" / "forge_firehose_guard.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    alertes = m.scan(["tools/forge_rag_fts_migration.py", "tools/forge_fts_repair.py"])
    assert not [a for a in alertes if "_attente" in a], alertes


def test_or_ignore_puis_desactivation_puis_suppression(tmp_path):
    con = _base(tmp_path)
    con.execute(INS % "OR IGNORE", ("t3", "mcp config autre", "s", "d"))
    con.execute("UPDATE rag_chunks SET active = 0 WHERE id = 't3'")
    _sain(con)
    con.execute("UPDATE rag_chunks SET active = 1 WHERE id = 't3'")
    con.execute("DELETE FROM rag_chunks WHERE id = 't4'")
    con.execute(INS % "", ("t4", "mcp config revenu", "s", "d"))
    _sain(con)

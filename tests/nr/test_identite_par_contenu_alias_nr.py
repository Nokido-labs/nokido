"""NR 19/11 : un fragment identique a un porteur unique et des sources alias.

Choix owner 19/11 : identite des fragments par CONTENU. Avant : id = sha256(source + texte[:120]), donc le meme texte
sous deux sources = deux lignes rag_chunks, deux entrees lexicales, deux vecteurs (23,1 % des places du top 10 lexical,
58,6 % des lignes de la tranche a vectoriser) ; `store_chunks` jetait la copie et PERDAIT sa source.
Tests ecrits par l'executeur Codex (tache c59438fb, vus rouges : job_fb7d80545b41), completes a l'integration.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "tools"))

import forge_ingest_pipeline as fip  # noqa: E402
import forge_docset_ingest as fdi  # noqa: E402


def _base(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT, author TEXT, ingested_at TEXT, meta TEXT, embedding BLOB)")
    con.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(text, source)")
    con.commit()
    return con


def test_aliaser_conserve_un_seul_fragment_et_ses_sources(tmp_path):
    con = _base(tmp_path / "alias.db")
    fip.assurer_tables_contenu(con)
    lignes = [("id-a", "source-a", "Texte commun", "test"), ("id-b", "source-b", "Texte commun", "test")]
    inserer, alias = fip.aliaser_ou_garder(con, lignes)
    assert [row[0] for row in inserer] == ["id-a"]
    assert alias == 1
    con.execute("INSERT INTO rag_chunks(id, source, text, domain) VALUES(?,?,?,?)", (inserer[0][0], inserer[0][1], inserer[0][2], inserer[0][3]))
    assert con.execute("SELECT count(*) FROM rag_chunks").fetchone()[0] == 1
    assert con.execute("SELECT source FROM rag_alias_source ORDER BY source").fetchall() == [("source-b",)]
    con.close()


def test_empreintes_distinctes_gardent_deux_fragments(tmp_path):
    con = _base(tmp_path / "distinct.db")
    fip.assurer_tables_contenu(con)
    inserer, alias = fip.aliaser_ou_garder(con, [("a", "s1", "texte un", "d"), ("b", "s2", "texte deux", "d")])
    assert len(inserer) == 2
    assert alias == 0
    con.close()


def test_le_porteur_qui_repasse_n_est_pas_son_propre_alias(tmp_path):
    con = _base(tmp_path / "repasse.db")
    fip.assurer_tables_contenu(con)
    fip.aliaser_ou_garder(con, [("id-a", "source-a", "Texte commun", "test")])
    inserer, alias = fip.aliaser_ou_garder(con, [("id-a", "source-a", "Texte commun", "test")])
    assert alias == 0 and [r[0] for r in inserer] == ["id-a"]
    assert con.execute("SELECT count(*) FROM rag_alias_source").fetchone()[0] == 0
    # la meme source qui represente la meme copie ne compte qu'une fois
    fip.aliaser_ou_garder(con, [("id-b", "source-b", "Texte commun", "test")])
    _ins, encore = fip.aliaser_ou_garder(con, [("id-b", "source-b", "Texte commun", "test")])
    assert encore == 0
    assert con.execute("SELECT count(*) FROM rag_alias_source").fetchone()[0] == 1
    con.close()


def test_store_chunks_pose_un_alias_pour_la_copie(tmp_path, monkeypatch):
    db = tmp_path / "store.db"
    con = _base(db)
    con.close()
    monkeypatch.setenv("LAFORGE_RAG_ALIAS_CONTENU", "1")
    chunks = [fip.RefinedChunk("a", "Texte commun", "source-a", "test", "", meta={}), fip.RefinedChunk("b", "Texte commun", "source-b", "test", "", meta={})]
    assert fip.store_chunks(chunks, db_path=db) == 1
    con = sqlite3.connect(db)
    assert con.execute("SELECT count(*) FROM rag_chunks").fetchone()[0] == 1
    assert con.execute("SELECT source FROM rag_alias_source").fetchall() == [("source-b",)]
    assert con.execute("SELECT porteur_id FROM rag_contenu").fetchall() == [("a",)]
    con.close()


def test_store_chunks_aliase_aussi_une_copie_d_un_fragment_deja_en_base(tmp_path, monkeypatch):
    # « au fil de l'eau » : le porteur est entre AVANT ce chantier, sans ligne rag_contenu ; la copie qui arrive le nomme.
    db = tmp_path / "ancien.db"
    con = _base(db)
    con.close()
    monkeypatch.setenv("LAFORGE_RAG_ALIAS_CONTENU", "0")
    assert fip.store_chunks([fip.RefinedChunk("vieux", "Texte ancien", "source-a", "test", "", meta={})], db_path=db) == 1
    monkeypatch.setenv("LAFORGE_RAG_ALIAS_CONTENU", "1")
    assert fip.store_chunks([fip.RefinedChunk("neuf", "Texte ancien", "source-b", "test", "", meta={})], db_path=db) == 0
    con = sqlite3.connect(db)
    assert con.execute("SELECT count(*) FROM rag_chunks").fetchone()[0] == 1
    assert con.execute("SELECT porteur_id FROM rag_contenu").fetchall() == [("vieux",)]
    assert con.execute("SELECT source FROM rag_alias_source").fetchall() == [("source-b",)]
    con.close()


def test_interrupteur_zero_garde_le_comportement_historique(tmp_path, monkeypatch):
    db = tmp_path / "off.db"
    con = _base(db)
    con.close()
    monkeypatch.setenv("LAFORGE_RAG_ALIAS_CONTENU", "0")
    chunks = [fip.RefinedChunk("a", "Texte commun", "source-a", "test", "", meta={}), fip.RefinedChunk("b", "Texte commun", "source-b", "test", "", meta={})]
    assert fip.store_chunks(chunks, db_path=db) == 1
    con = sqlite3.connect(db)
    assert con.execute("SELECT count(*) FROM rag_chunks").fetchone()[0] == 1
    assert not con.execute("SELECT 1 FROM sqlite_master WHERE name='rag_contenu'").fetchone()
    con.close()


def test_docset_alias_contenu_sur_base_factice(tmp_path, monkeypatch):
    db = tmp_path / "docset.db"
    con = _base(db)
    fip.assurer_tables_contenu(con)
    con.close()
    monkeypatch.setattr(fdi, "DB", db)
    monkeypatch.setenv("LAFORGE_RAG_ALIAS_CONTENU", "1")
    con = sqlite3.connect(db)
    lot = [("doc-a", "docset:Faux#a", "Texte doc commun", "reference", "now"), ("doc-b", "docset:Faux#b", "Texte doc commun", "reference", "now")]
    inserted = fdi._ecrire_nouveaux(con, lot)
    assert inserted == 1
    assert con.execute("SELECT count(*) FROM rag_chunks").fetchone()[0] == 1
    assert con.execute("SELECT source FROM rag_alias_source").fetchall() == [("docset:Faux#b",)]
    con.close()


def test_docset_interrupteur_zero_insere_les_deux(tmp_path, monkeypatch):
    db = tmp_path / "docset_off.db"
    con = _base(db)
    con.close()
    monkeypatch.setenv("LAFORGE_RAG_ALIAS_CONTENU", "0")
    con = sqlite3.connect(db)
    lot = [("doc-a", "docset:Faux#a", "Texte doc commun", "reference", "now"), ("doc-b", "docset:Faux#b", "Texte doc commun", "reference", "now")]
    assert fdi._ecrire_nouveaux(con, lot) == 2
    con.close()

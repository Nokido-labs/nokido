"""NR « repli sans rang sur rag_fts malformed » (decision owner 2026-12-03).

Mesure (job_3a83c330db23, job_2d438b242900) : UN posting orphelin (rowid 12824319, sans ligne docsize ni
rag_chunks) fait echouer `ORDER BY rank` / `bm25(rag_fts)` sur les termes qu'il porte (writeups, learning) ;
les formes sans rang repondent. Rebuild au prochain STOP ; d'ici la, les lecteurs classes rejouent SANS rang
(resultats non classes plutot que rien), par UN point central : forge_rag_truth.executer_fts_classe.
"""
from __future__ import annotations

import sqlite3

import pytest

from nokido_agent.app import forge_rag_truth as rt


def _base_orpheline():
    c = sqlite3.connect(":memory:")
    c.executescript(
        "CREATE TABLE rag_chunks(id TEXT, text TEXT, source TEXT, domain TEXT, active INTEGER);"
        "CREATE VIEW v_rag_fts AS SELECT rowid AS rid, id AS chunk_id, text, source, domain FROM rag_chunks;"
        "CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED, domain UNINDEXED,"
        " content='v_rag_fts', content_rowid='rid');")
    for i, t in enumerate(["alpha writeups learning", "beta writeups", "gamma learning writeups"], start=1):
        c.execute("INSERT INTO rag_chunks(rowid, id, text, source, domain, active) VALUES (?,?,?,?,?,1)",
                  (i, "c%d" % i, t, "s%d" % i, "d"))
        c.execute("INSERT INTO rag_fts(rowid, chunk_id, text, source, domain) VALUES (?,?,?,?,?)",
                  (i, "c%d" % i, t, "s%d" % i, "d"))
    # L'orphelin du 03/12 : la ligne de contenu et sa ligne docsize ont disparu, les postings sont restes.
    c.execute("DELETE FROM rag_chunks WHERE rowid = 3")
    c.execute("DELETE FROM rag_fts_docsize WHERE id = 3")
    return c


def test_precondition_le_rang_casse_sur_l_orphelin():
    c = _base_orpheline()
    with pytest.raises(sqlite3.DatabaseError):
        c.execute("SELECT rowid FROM rag_fts WHERE rag_fts MATCH ? ORDER BY rank LIMIT 5", ("writeups",)).fetchall()


def test_le_repli_rend_des_resultats_sans_rang():
    c = _base_orpheline()
    rows = rt.executer_fts_classe(
        c, "SELECT rowid FROM rag_fts WHERE rag_fts MATCH ? ORDER BY rank LIMIT 2", ("writeups",))
    assert [r[0] for r in rows] == [1, 2]


def test_le_repli_neutralise_bm25_dans_la_selection():
    c = _base_orpheline()
    rows = rt.executer_fts_classe(
        c, "SELECT rowid, bm25(rag_fts) AS rank FROM rag_fts WHERE rag_fts MATCH ? "
           "ORDER BY bm25(rag_fts) LIMIT 2", ("writeups",))
    assert [r[0] for r in rows] == [1, 2]


def test_sans_defaut_le_classement_est_garde():
    c = _base_orpheline()
    rows = rt.executer_fts_classe(c, "SELECT rowid FROM rag_fts WHERE rag_fts MATCH ? ORDER BY rank", ("beta",))
    assert [r[0] for r in rows] == [2]


def test_le_repli_est_visible_du_consommateur():
    """Revue du pair 04/12 : un score bm25 remplace par 0 ne doit pas se lire comme un score calcule. Le resultat
    porte `classe` : vrai = classement bm25 reel, faux = repli sans rang."""
    c = _base_orpheline()
    degrade = rt.executer_fts_classe(c, "SELECT rowid FROM rag_fts WHERE rag_fts MATCH ? ORDER BY rank", ("writeups",))
    assert degrade.classe is False
    normal = rt.executer_fts_classe(c, "SELECT rowid FROM rag_fts WHERE rag_fts MATCH ? ORDER BY rank", ("beta",))
    assert normal.classe is True and list(normal) == [(2,)]


def test_corruption_hors_classement_n_est_pas_masquee():
    """« malformed » hors classement (la requete SANS rang casse aussi) : l'erreur remonte, rien n'est rendu.
    Test de CARACTERISATION (deja vert avant le marquage) : il fige le resserrement demande par le pair."""
    class _Casse:
        def execute(self, sql, params=()):
            raise sqlite3.DatabaseError("database disk image is malformed")

    with pytest.raises(sqlite3.DatabaseError):
        rt.executer_fts_classe(_Casse(), "SELECT rowid FROM rag_fts WHERE rag_fts MATCH ? ORDER BY rank", ("x",))


def test_l_outil_rag_affiche_le_repli():
    from pathlib import Path

    reg = (Path(__file__).resolve().parents[2] / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8")
    debut = reg.index("def _rag_bm25_search")
    corps = reg[debut:reg.index("def _noter_rag_citable", debut)]
    assert 'getattr(rows, "classe", True)' in corps
    assert "NON_CLASSE" in corps and "lexical NON CLASSE" in corps


def test_une_autre_erreur_n_est_pas_avalee():
    c = _base_orpheline()
    with pytest.raises(sqlite3.OperationalError):
        rt.executer_fts_classe(c, "SELECT * FROM table_absente ORDER BY rank", ())


# Exceptions NOMMEES (cliquet) : un nouveau lecteur classe de rag_fts doit passer par executer_fts_classe.
_EXCEPTIONS = {
    "forge_rag_truth.py": "porte le repli lui-meme",
    "forge_ingest_ai_prompts_landscape.py": "ingestion ponctuelle, controle de rang voulu brut",
    "forge_fts_trigram.py": "banc de comparaison BM25 vs trigram, veut l'erreur brute",
    "forge_rag_fts_migration.py": "outil de schema, pas un lecteur",
    "forge_fts_repair.py": "outil de reconstruction, pas un lecteur",
}


def test_cliquet_les_lecteurs_classes_passent_par_le_repli():
    import re
    from pathlib import Path
    racine = Path(rt.__file__).resolve().parents[1]
    motif = re.compile(r"ORDER\s+BY\s+bm25\(rag_fts\)|rag_fts\s+MATCH[^\"']*[\"']?\s*[\"']?\s*ORDER\s+BY\s+rank"
                       r"|bm25\(rag_fts\)\s+(?:AS|as)\s+rank")
    fautifs = []
    for d in ("app", "tools"):
        for f in sorted((racine / d).glob("forge_*.py")):
            if f.name in _EXCEPTIONS:
                continue
            src = f.read_text(encoding="utf-8", errors="replace")
            if motif.search(src) and "executer_fts_classe" not in src:
                fautifs.append(f.name)
    assert not fautifs, "lecteurs classes de rag_fts sans repli central : %s" % fautifs


def test_sql_sans_rang():
    assert rt.sql_sans_rang("SELECT a, bm25(rag_fts) AS rank FROM rag_fts WHERE rag_fts MATCH ? "
                            "ORDER BY bm25(rag_fts) LIMIT ?") == \
        "SELECT a, 0 AS rank FROM rag_fts WHERE rag_fts MATCH ? LIMIT ?"
    assert rt.sql_sans_rang("SELECT x FROM rag_fts WHERE rag_fts MATCH ? ORDER BY rank DESC LIMIT 3") == \
        "SELECT x FROM rag_fts WHERE rag_fts MATCH ? LIMIT 3"


# --- 03/12 : cause racine presumee de l'orphelin -- la recette de veille inserait A LA MAIN dans rag_fts ---------

def _base_trigger():
    """Schema vivant reduit : rag_fts external content sur v_rag_fts, indexe par trigger AFTER INSERT."""
    c = sqlite3.connect(":memory:")
    c.executescript(
        "CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, active INTEGER);"
        "CREATE VIEW v_rag_fts AS SELECT rowid AS rid, id AS chunk_id, text, source, domain FROM rag_chunks "
        "WHERE coalesce(active, 1) = 1;"
        "CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED, domain UNINDEXED, "
        "content='v_rag_fts', content_rowid='rid');"
        "CREATE TRIGGER rag_fts_ai AFTER INSERT ON rag_chunks BEGIN INSERT INTO rag_fts(rowid, chunk_id, text, "
        "source, domain) SELECT new.rowid, new.id, new.text, new.source, new.domain WHERE coalesce(new.active,1)=1; END;")
    return c


def test_le_trigger_indexe_deja_rag_fts_sans_aide():
    c = _base_trigger()
    c.execute("INSERT INTO rag_chunks VALUES ('a', 'homeostasie allostasie motivation', 'watch:x', 'veille', 1)")
    assert c.execute("SELECT count(*) FROM rag_fts WHERE rag_fts MATCH 'allostasie'").fetchone()[0] == 1


def test_precondition_l_insert_manuel_cree_un_posting_orphelin():
    """La recette d'avant le 03/12 (ecrire_chunk PUIS INSERT INTO rag_fts) : rowid inconnu de la vue."""
    c = _base_trigger()
    c.execute("INSERT INTO rag_chunks VALUES ('a', 'homeostasie allostasie motivation', 'watch:x', 'veille', 1)")
    c.execute("INSERT INTO rag_fts (chunk_id, text, source, domain) VALUES ('a', 'homeostasie allostasie motivation', "
              "'watch:x', 'veille')")
    vus = {r[0] for r in c.execute("SELECT rowid FROM rag_fts WHERE rag_fts MATCH 'allostasie'")}
    reels = {r[0] for r in c.execute("SELECT rid FROM v_rag_fts")}
    assert vus - reels, "l'insertion manuelle doit produire un rowid hors de la vue (orphelin)"


def test_cliquet_aucune_skill_ne_prescrit_l_insert_manuel():
    import re
    from pathlib import Path
    racine = Path(__file__).resolve().parents[2]
    rx = re.compile(r"y ins[ée]rer `\(chunk_id|INSERT INTO rag_fts \(chunk_id, text, source, domain\) VALUES", re.I)
    fautifs = [str(p.relative_to(racine)) for base in ("docs/skills", ".agents/skills")
               for p in (racine / base).rglob("SKILL.md") if rx.search(p.read_text(encoding="utf-8", errors="replace"))]
    assert not fautifs, fautifs

"""forge_rag_fts_migration.py — `rag_fts` en CONTENU EXTERNE (GO owner 2026-11-17, docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md).

Mesure 17/11 (copie E:) : rag_fts autonome = 14,79 Go dont 11 Go de 2e copie du texte ; contenu externe = 4,81 Go,
qualite dans le bruit (juge aveugle local). Meme NOM et memes COLONNES que l'actuel : les lecteurs ne changent pas.
L'index est tenu par des triggers sur rag_chunks (calques sur rag_chunks_fts_bi/_ai/_ad/_au deja en base) qui suivent
aussi `active` : seuls les fragments actifs sont indexes. Les ecrivains qui font encore INSERT/DELETE sur rag_fts
doivent etre retires (sinon index FAUX). (30/11 : le cliquet cite ici, test_rag_fts_ecrivains_cliquet_nr.py, n'existe
pas ; le cliquet OR IGNORE est tests/nr/test_golden_insert_or_ignore_rag_nr.py, et
tests/nr/test_rag_fts_or_ignore_ne_casse_pas_nr.py garde les triggers.)

POURQUOI UN MODULE NEUF : le DDL doit vivre a UN endroit (migration de V:, base factice des NR, seed, forge_graph_rag) ;
aucun module ne portait le schema de rag_fts (introspect + recensement 17/11).

Usage : --verifier <base>   (lecture seule : schema conforme ? lignes indexees = actifs ?)
        --basculer <base> <secours.db>   (STOP seul : secours verifie, retrait de l'autonome, schema cible)
La BASCULE de V: est un geste a part, a un STOP seul (plan, etape 3) : ce module ne la lance pas seul.
"""
from __future__ import annotations

__FORGE_COLOR__ = "memoire/fts-contenu-externe"

import json
import sqlite3
import sys

VUE = ("CREATE VIEW v_rag_fts AS SELECT rowid AS rid, id AS chunk_id, text, source, domain "
       "FROM rag_chunks WHERE coalesce(active, 1) = 1")
TABLE = ("CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED, domain UNINDEXED, "
         "content='v_rag_fts', content_rowid='rid')")
_DEL_OLD = ("INSERT INTO rag_fts(rag_fts, rowid, chunk_id, text, source, domain) "
            "SELECT 'delete', old.rowid, old.id, old.text, old.source, old.domain WHERE coalesce(old.active, 1) = 1;")
_INS_NEW = ("INSERT INTO rag_fts(rowid, chunk_id, text, source, domain) "
            "SELECT new.rowid, new.id, new.text, new.source, new.domain WHERE coalesce(new.active, 1) = 1;")
# 30/11 (NR tests/nr/test_rag_fts_or_ignore_ne_casse_pas_nr.py) : le 'delete' de l'ancienne entree ne s'emet plus en
# BEFORE INSERT. Un BEFORE INSERT tire AVANT la contrainte d'unicite : sous INSERT OR IGNORE la ligne etait ensuite
# IGNOREE, restait active mais sortait de l'index, et rag_fts devenait « malformed » (recasse de V: apres le rebuild du
# 27/11). Le BEFORE met l'ancienne ligne de cote ; l'AFTER INSERT -- qui ne tire QUE si la ligne est vraiment inseree,
# donc remplacee -- emet le 'delete'. L'attente n'a qu'UN emplacement (slot = 1, INSERT OR REPLACE) : un seul ecrivain
# SQLite, la paire BEFORE/AFTER d'une ligne n'est jamais entrelacee avec une autre ; la ligne laissee par un IGNORE est
# inerte (l'AFTER filtre sur id) et ecrasee au prochain INSERT -> table bornee a 1 ligne par le schema (gate
# anti-croissance du 30/11 sur b388ef6e6).
ATTENTE = ("CREATE TABLE IF NOT EXISTS rag_fts_attente(slot INTEGER PRIMARY KEY CHECK (slot = 1), id TEXT, rid INTEGER, "
           "chunk_id TEXT, text TEXT, source TEXT, domain TEXT)")
TRIGGERS = {
    # INSERT OR REPLACE : sans recursive_triggers, le REPLACE ne declenche pas _ad -> l'ancienne entree est retiree
    # par rag_fts_ai a partir de rag_fts_attente.
    "rag_fts_bi": ("CREATE TRIGGER rag_fts_bi BEFORE INSERT ON rag_chunks BEGIN "
                   "DELETE FROM rag_fts_attente WHERE id = new.id; "
                   "INSERT OR REPLACE INTO rag_fts_attente(slot, id, rid, chunk_id, text, source, domain) "
                   "SELECT 1, id, rowid, id, text, source, domain FROM rag_chunks "
                   "WHERE id = new.id AND coalesce(active, 1) = 1; END"),
    "rag_fts_ai": ("CREATE TRIGGER rag_fts_ai AFTER INSERT ON rag_chunks BEGIN "
                   "INSERT INTO rag_fts(rag_fts, rowid, chunk_id, text, source, domain) "
                   "SELECT 'delete', rid, chunk_id, text, source, domain FROM rag_fts_attente WHERE id = new.id; "
                   f"DELETE FROM rag_fts_attente WHERE id = new.id; {_INS_NEW} END"),
    "rag_fts_ad": f"CREATE TRIGGER rag_fts_ad AFTER DELETE ON rag_chunks BEGIN {_DEL_OLD} END",
    # 05/12 soir (NR tests/nr/test_rag_fts_update_or_replace_nr.py) : UPDATE OR REPLACE SET id=<id existant> supprime la
    # ligne en conflit SANS trigger -> postings orphelins -> « malformed ». Meme motif que bi/ai : le BEFORE met de cote
    # la ligne qui va etre ecrasee, l'AFTER (qui ne tire que si l'UPDATE a eu lieu ; jamais sous OR IGNORE) la retire.
    "rag_fts_bu": ("CREATE TRIGGER rag_fts_bu BEFORE UPDATE OF id ON rag_chunks WHEN new.id IS NOT old.id BEGIN "
                   "DELETE FROM rag_fts_attente WHERE id = new.id; "
                   "INSERT OR REPLACE INTO rag_fts_attente(slot, id, rid, chunk_id, text, source, domain) "
                   "SELECT 1, id, rowid, id, text, source, domain FROM rag_chunks "
                   "WHERE id = new.id AND coalesce(active, 1) = 1; END"),
    "rag_fts_au": (f"CREATE TRIGGER rag_fts_au AFTER UPDATE OF id, text, source, domain, active ON rag_chunks BEGIN "
                   "INSERT INTO rag_fts(rag_fts, rowid, chunk_id, text, source, domain) "
                   "SELECT 'delete', rid, chunk_id, text, source, domain FROM rag_fts_attente "
                   "WHERE id = new.id AND rid IS NOT new.rowid; "
                   "DELETE FROM rag_fts_attente WHERE id = new.id AND rid IS NOT new.rowid; "
                   f"{_DEL_OLD} {_INS_NEW} END"),
}


def appliquer(con: sqlite3.Connection, reconstruire: bool = True) -> dict:
    """Pose vue + table + triggers sur une base SANS rag_fts autonome (base factice, copie, ou V: au STOP).
    Refuse si un rag_fts autonome existe encore : le retirer (apres secours) est un geste explicite du plan."""
    sql = con.execute("SELECT sql FROM sqlite_master WHERE name='rag_fts'").fetchone()
    if sql and "content='v_rag_fts'" not in (sql[0] or ""):
        return {"ok": False, "etat": "REFUSE", "raison": "rag_fts autonome present : secours puis retrait d'abord"}
    con.execute("BEGIN IMMEDIATE")
    if not sql:
        con.execute("DROP VIEW IF EXISTS v_rag_fts")
        con.execute(VUE)
        con.execute(TABLE)
    con.execute(ATTENTE)
    for nom, ddl in TRIGGERS.items():
        con.execute(f"DROP TRIGGER IF EXISTS {nom}")
        con.execute(ddl)
    if reconstruire:
        con.execute("INSERT INTO rag_fts(rag_fts) VALUES('rebuild')")
    con.execute("COMMIT")
    return verifier(con, profond=reconstruire)


def migrer_base_factice(con: sqlite3.Connection) -> dict:
    """BASES FACTICES (tests) SEULEMENT : ajoute rag_chunks.active s'il manque, retire un rag_fts
    d'ancien format VIDE, puis appliquer(). Refuse si ce rag_fts porte des lignes : une vraie base
    ne passe jamais par ici (la migration reelle = basculer, a l'arret, apres secours)."""
    iso, con.isolation_level = con.isolation_level, None
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(rag_chunks)")}
        if "active" not in cols:
            con.execute("ALTER TABLE rag_chunks ADD COLUMN active INTEGER DEFAULT 1")
        sql = con.execute("SELECT sql FROM sqlite_master WHERE name='rag_fts'").fetchone()
        if sql and "content='v_rag_fts'" not in (sql[0] or ""):
            if con.execute("SELECT 1 FROM rag_fts LIMIT 1").fetchone():
                return {"ok": False, "etat": "REFUSE", "raison": "rag_fts ancien NON vide : pas une base factice"}
            con.execute("DROP TABLE rag_fts")
        return appliquer(con)
    finally:
        con.isolation_level = iso


def verifier(con: sqlite3.Connection, profond: bool = False) -> dict:
    """Schema conforme + lignes indexees (docsize : petit). JAMAIS de COUNT sur rag_chunks (cliquet
    test_soin_cible_et_cliquet_count_nr, 18/11 : la v1 en faisait un = balayage de ~10 M lignes sur V:).
    `profond` : commande FTS5 'integrity-check' (index == vue de contenu) -- lit tout le contenu, donc reservee a la
    bascule au STOP (meme fenetre que le rebuild) et aux bases factices."""
    noms = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('trigger','view','table')")}
    manquants = [n for n in ("v_rag_fts", "rag_fts", *TRIGGERS) if n not in noms]
    if manquants:
        return {"ok": False, "etat": "NON_CONFORME", "manquants": manquants}
    res = {"ok": True, "indexees": con.execute("SELECT count(*) FROM rag_fts_docsize").fetchone()[0],
           "integrite": "non verifiee"}
    if profond:
        try:
            con.execute("INSERT INTO rag_fts(rag_fts, rank) VALUES('integrity-check', 1)")
            res["integrite"] = "ok"
        except sqlite3.DatabaseError as e:
            res.update(ok=False, integrite=f"ECHEC : {e}")
    return res


def basculer(chemin: str, secours: str) -> dict:
    """Bascule d'une base PORTANT un rag_fts autonome (V: au STOP seul, ou une copie). Etapes : verrou EXCLUSIF (un
    service qui tient la base = abandon propre, rien touche) ; secours de rag_fts_content dans `secours` (autre
    volume), verifie par comptage ; retrait de l'index autonome ; schema cible + 'rebuild' ; verifier. La compaction
    (rendre les ~10 Go) est le travail de tools/forge_maintenance_arret.py, apres."""
    import os
    import time as _t
    t0 = _t.time()
    c = sqlite3.connect(chemin, timeout=5, isolation_level=None)
    try:
        try:
            # FILET, pas preuve : en WAL, EXCLUSIVE ecarte les ECRIVAINS, pas les lecteurs. La garantie vient du
            # moment d'execution (STOP seul, services arretes), d'ou l'appel depuis tools/nokido_stop.ps1.
            c.execute("BEGIN EXCLUSIVE")
            c.execute("ROLLBACK")
        except sqlite3.OperationalError as e:
            return {"ok": False, "etat": "ILLISIBLE", "raison": f"base tenue par un autre processus : {e}"}
        sql = c.execute("SELECT sql FROM sqlite_master WHERE name='rag_fts'").fetchone()
        if sql and "content='v_rag_fts'" in (sql[0] or ""):
            # 05/12 soir (NR test_basculer_sur_base_deja_migree_repose_triggers_et_reconstruit) : deja migree, le
            # drapeau du STOP vaut REPARATION -- reposer les triggers du module (rag_fts_bu ajoute le 05/12) et
            # reconstruire. Avant : DEJA_MIGREE sans rien toucher, un index casse le restait jusqu'au geste manuel.
            res = appliquer(c)
            return {**res, "etat": "REPARE" if res.get("ok") else res.get("etat", "ECHEC"),
                    "duree_s": round(_t.time() - t0)}
        if not sql:
            return {"ok": False, "etat": "REFUSE", "raison": "aucun rag_fts : base inattendue"}
        if os.path.exists(secours):
            return {"ok": False, "etat": "REFUSE", "raison": f"secours deja present : {secours} (ne pas ecraser)"}
        n_src = c.execute("SELECT count(*) FROM rag_fts_content").fetchone()[0]
        c.execute(f"ATTACH DATABASE '{secours}' AS sec")
        c.execute("CREATE TABLE sec.rag_fts_content AS SELECT * FROM main.rag_fts_content")
        c.execute("CREATE TABLE sec.ddl_origine (sql TEXT)")
        c.execute("INSERT INTO sec.ddl_origine VALUES (?)", (sql[0],))
        n_sec = c.execute("SELECT count(*) FROM sec.rag_fts_content").fetchone()[0]
        c.execute("DETACH DATABASE sec")
        if n_sec != n_src:
            return {"ok": False, "etat": "REFUSE", "raison": f"secours incomplet {n_sec}/{n_src} : rien retire"}
        c.execute("BEGIN IMMEDIATE")
        c.execute("DROP TABLE rag_fts")
        c.execute("COMMIT")
        res = appliquer(c)
    finally:
        c.close()
    return {**res, "secours": secours, "secours_lignes": n_src, "duree_s": round(_t.time() - t0)}


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "--basculer":
        res = basculer(argv[1], argv[2])
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    if len(argv) == 2 and argv[0] == "--verifier":
        c = sqlite3.connect(f"file:{argv[1]}?mode=ro", uri=True)
        try:
            res = verifier(c)
        finally:
            c.close()
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

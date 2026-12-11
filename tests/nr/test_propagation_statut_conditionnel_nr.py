"""NR RIEMANN-a : propagation du statut conditionnel DANS forge_rag_truth, sur base FACTICE
au schema de `rag_chunks` (les faits SONT les lignes de rag_chunks ; aucune table parallele).
Jamais %NOKIDO_DATA%\embeddings.db, jamais RAGEngine."""
import json
import sqlite3

import pytest

from app import forge_rag_truth as t

ETABLI, REFUTE, REVENDIQUE = "ETABLI", "REFUTE", "REVENDIQUE"
CONDITIONNEL, ETABLI_RESERVE = "CONDITIONNEL", "ETABLI_SOUS_RESERVE"
REFUTEE, ILLISIBLE = "HYPOTHESE_REFUTEE", "ILLISIBLE"


def _fait(c, i, statut, deps=()):
    c.execute("INSERT INTO rag_chunks (id, text, meta, retraction_status) VALUES (?,?,?,?)",
              (i, "t", json.dumps({"statut_declare": statut}), statut))
    for h in deps:
        c.execute("INSERT INTO rag_chunk_deps VALUES (?,?)", (i, h))


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, meta TEXT,
            active INT DEFAULT 1, superseded_by TEXT, version INT, retraction_status TEXT);
        CREATE TABLE rag_chunk_deps (dependant_id TEXT NOT NULL, hypothese_id TEXT NOT NULL,
            PRIMARY KEY (dependant_id, hypothese_id)) WITHOUT ROWID;
        CREATE INDEX idx_rag_chunk_deps_hyp ON rag_chunk_deps(hypothese_id);
    """)
    _fait(c, "H", REVENDIQUE)
    _fait(c, "D1", CONDITIONNEL, ["H"])
    _fait(c, "D2", CONDITIONNEL, ["H"])
    _fait(c, "I", ETABLI)
    yield c
    c.close()


def eff(c, i):
    return c.execute("SELECT retraction_status FROM rag_chunks WHERE id=?", (i,)).fetchone()[0]


def test_refutation_marque_dependants_sans_toucher_independant(conn):
    t.changer_statut_propage(conn, "H", REFUTE)
    assert eff(conn, "D1") == REFUTEE and eff(conn, "D2") == REFUTEE
    assert eff(conn, "I") == ETABLI
    # rien supprime ; `active` jamais touche
    assert conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0] == 4
    assert conn.execute("SELECT COUNT(*) FROM rag_chunk_deps").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM rag_chunks WHERE active=1").fetchone()[0] == 4


def test_retablissement_revient_a_l_etat_anterieur(conn):
    t.changer_statut_propage(conn, "H", REFUTE)
    t.changer_statut_propage(conn, "H", REVENDIQUE)
    assert eff(conn, "D1") == CONDITIONNEL and eff(conn, "D2") == CONDITIONNEL


def test_etabli_donne_etabli_sous_reserve(conn):
    t.changer_statut_propage(conn, "H", ETABLI)
    assert eff(conn, "D1") == ETABLI_RESERVE


def test_propagation_deux_niveaux(conn):
    _fait(conn, "E", CONDITIONNEL, ["D1"])
    t.changer_statut_propage(conn, "H", REFUTE)
    assert eff(conn, "E") == REFUTEE
    t.changer_statut_propage(conn, "H", REVENDIQUE)
    assert eff(conn, "E") == CONDITIONNEL


def test_cycle_illisible_sans_boucle(conn):
    _fait(conn, "A", CONDITIONNEL, ["H", "B"])
    _fait(conn, "B", CONDITIONNEL, ["A"])
    t.changer_statut_propage(conn, "H", ETABLI)  # doit terminer
    assert eff(conn, "A") == ILLISIBLE and eff(conn, "B") == ILLISIBLE


def test_statut_illisible_ne_bascule_aucun_dependant(conn):
    t.changer_statut_propage(conn, "H", REFUTE)
    r = t.changer_statut_propage(conn, "H", "n'importe quoi")
    assert r["illisible"] and r["modifies"] == []
    assert eff(conn, "H") == ILLISIBLE
    assert eff(conn, "D1") == REFUTEE  # inchange, jamais range du cote sain


def test_hypothese_inconnue_ne_bascule_rien(conn):
    # statut effectif d'une hypothese autre illisible (ex. 'retracted' existant) -> dependant inchange
    _fait(conn, "X", "retracted")
    _fait(conn, "D3", CONDITIONNEL, ["H", "X"])
    t.changer_statut_propage(conn, "H", REFUTE)
    assert eff(conn, "D3") == CONDITIONNEL


def test_plans_indexes_aucun_balayage(conn):
    assert t.REQUETES_PROPAGATION, "requetes a verifier non declarees"
    for sql in t.REQUETES_PROPAGATION:
        plan = " ".join(r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + sql, ("x",) * sql.count("?")))
        assert "SCAN" not in plan, (sql, plan)
        assert "INDEX" in plan or "PRIMARY KEY" in plan, (sql, plan)

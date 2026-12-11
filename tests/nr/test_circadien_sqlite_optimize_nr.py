"""NR 16/11 (accord owner, A/B job_8352139089af) : embeddings.db n'avait AUCUNE statistique de planification
(sqlite_stat1 absente, 131 tables, 204 index) ; la doc SQLite ingeree recommande PRAGMA optimize periodique pour les
connexions longues. Premier passage manuel : 78 s, 223 lignes de stats, 1 plan sur 13 change (index equivalent).
L'entretien vit dans le programme REELLEMENT tire (PHASE_PROGRAM NREM3), pas dans forge_circadian_loop (sans appelant).
"""
import sqlite3

from nokido_agent.app import forge_circadian as fc


def test_nrem3_porte_l_optimisation_du_planificateur():
    noms = [a.name for a in fc.PHASE_PROGRAM[fc.Phase.NREM3]]
    assert "sqlite_optimize" in noms, "aucune action d'optimisation du planificateur SQLite au sommeil profond : %s" % noms


def test_optimiser_cree_les_statistiques(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE t(a INTEGER, b TEXT)")
    c.execute("CREATE INDEX i_a ON t(a)")
    c.executemany("INSERT INTO t VALUES(?, ?)", [(i % 7, "x%d" % i) for i in range(2000)])
    c.commit()
    r = fc._optimiser_planificateur_sur(c)
    assert r["optimize"] == "fait", r
    assert c.execute("SELECT count(*) FROM sqlite_stat1").fetchone()[0] >= 1
    c.close()


def test_jamais_depuis_un_test():
    assert fc._optimiser_planificateur()["optimize"] == "sous pytest"

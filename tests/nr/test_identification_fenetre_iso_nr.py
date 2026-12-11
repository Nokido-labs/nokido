"""NR score sante 02/12 : 2 requetes anonymes de 09 h 36 comptees « sur 1 h » par le bilan de 21 h 32 (-5).
network_log.ts est ecrit en ISO avec 'T' (datetime.now().isoformat()) ; la borne SQLite datetime('now','localtime',..)
a un ESPACE. En comparaison de chaines 'T' > ' ' : toute ligne du jour passait la borne, la fenetre d'1 h couvrait
la journee entiere. La borne se calcule au meme format que l'ecrivain."""
import sqlite3
from datetime import datetime, timedelta

try:
    from nokido_agent.app import forge_health_diagnostic as H
except ImportError:  # pragma: no cover
    from app import forge_health_diagnostic as H


def _base(tmp_path, lignes):
    db = tmp_path / "embeddings.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE network_log (id INTEGER PRIMARY KEY, ts TEXT, agent TEXT, meta TEXT)")
    c.executemany("INSERT INTO network_log (ts, agent, meta) VALUES (?, ?, NULL)", lignes)
    c.commit()
    c.close()
    return db


def test_une_requete_anonyme_vieille_de_3_h_n_est_pas_dans_la_fenetre_d_1_h(tmp_path):
    maintenant = datetime.now()
    db = _base(tmp_path, [((maintenant - timedelta(hours=3)).isoformat(timespec="milliseconds"), "no_auth"),
                          ((maintenant - timedelta(minutes=10)).isoformat(timespec="milliseconds"), "CLAUDE")])
    r = H.audit_identification(1, db=db)
    assert r["lisible"] is True
    assert r["anonymes_1h"] == 0 and r["total_1h"] == 1


def test_une_requete_anonyme_recente_est_comptee(tmp_path):
    maintenant = datetime.now()
    db = _base(tmp_path, [((maintenant - timedelta(minutes=5)).isoformat(timespec="milliseconds"), "no_auth")])
    assert H.audit_identification(1, db=db)["anonymes_1h"] == 1

"""NR score sante 02/12 (owner « 100/100 ») : 325 fiches biblio_raw queued/unverified pendant que NokidoBiblioWorker
dort (budget de repos : ne sans intention). Le TRAVAIL en attente porte l'intention de reveil de son consommateur,
meme patron que la veille (reveiller_si_travail_en_attente, 7749c6a49). Base en memoire, reveil simule."""
import sqlite3
from pathlib import Path

try:
    from nokido_agent.app import forge_biblio_worker as W
except ImportError:  # pragma: no cover
    from app import forge_biblio_worker as W


def _base(statuts):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE biblio_raw (id INTEGER PRIMARY KEY, status TEXT, created_at TEXT)")
    c.executemany("INSERT INTO biblio_raw (status, created_at) VALUES (?, '2026-12-02')", [(s,) for s in statuts])
    return c


def test_fiches_en_attente_reveillent_le_worker():
    vu = []
    r = W.reveiller_si_biblio_en_attente(conn=_base(["queued", "unverified", "reviewed"]),
                                         reveil=lambda: vu.append(1) or "DEMANDE")
    assert r == {"etat": "DEMANDE", "fiches_en_attente": 2} and vu == [1]


def test_rien_en_attente_ne_reveille_personne():
    vu = []
    r = W.reveiller_si_biblio_en_attente(conn=_base(["reviewed", "cold_rag"]), reveil=lambda: vu.append(1))
    assert r["etat"] == "RIEN_EN_ATTENTE" and vu == []


def test_file_illisible_ne_reveille_pas():
    class Cassee:
        def execute(self, *a):
            raise sqlite3.OperationalError("database is locked")
    vu = []
    r = W.reveiller_si_biblio_en_attente(conn=Cassee(), reveil=lambda: vu.append(1))
    assert r["etat"] == "ILLISIBLE" and r["fiches_en_attente"] is None and vu == []


def test_reveil_en_echec_est_nomme():
    def _ko():
        raise OSError("superviseur injoignable")
    r = W.reveiller_si_biblio_en_attente(conn=_base(["queued"]), reveil=_ko)
    assert r["etat"] == "REVEIL_ECHOUE" and "superviseur" in r["motif"]


def test_l_homeostasie_appelle_le_reveil_biblio():
    src = (Path(W.__file__).resolve().parent / "forge_homeostasis_orchestrator.py").read_text(encoding="utf-8")
    assert "reveiller_si_biblio_en_attente" in src

"""NR 02/12 (owner « corrige ca ») : 54 fiches biblio_raw bloquees en `searching` depuis juin-aout -- le worker tue en
plein traitement ne les remettait jamais en file (_poll_batch ne lit que queued/unverified). Une fiche `searching`
plus vieille que le delai est REMISE en file, une fiche en cours reste, une date illisible n'est pas devinee."""
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

try:
    from nokido_agent.app import forge_biblio_worker as W
except ImportError:  # pragma: no cover
    from app import forge_biblio_worker as W


def _base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE biblio_raw (id INTEGER PRIMARY KEY, status TEXT, rejection_reason TEXT, updated_at TEXT)")
    vieux = "2026-07-01 10:00:00"
    recent = (datetime.utcnow() - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
    c.executemany("INSERT INTO biblio_raw (id, status, updated_at) VALUES (?, ?, ?)",
                  [(1, "searching", vieux), (2, "searching", recent), (3, "searching", "pas une date"),
                   (4, "reviewed", vieux)])
    return c


def test_fiche_searching_perimee_remise_en_file():
    """La fiche bloquee depuis juillet repart en queued, avec sa raison."""
    c = _base()
    r = W.remettre_en_file_searching_perimes(c, age_s=3600)
    assert r == {"remises": 1, "en_cours": 1, "illisibles": 1}
    assert c.execute("SELECT status, rejection_reason FROM biblio_raw WHERE id=1").fetchone()[0] == "queued"
    assert "searching_perime" in c.execute("SELECT rejection_reason FROM biblio_raw WHERE id=1").fetchone()[0]


def test_fiche_en_cours_et_date_illisible_intactes():
    """Le traitement en cours et la date illisible ne bougent pas ; les autres statuts non plus."""
    c = _base()
    W.remettre_en_file_searching_perimes(c, age_s=3600)
    etats = dict(c.execute("SELECT id, status FROM biblio_raw").fetchall())
    assert etats[2] == "searching" and etats[3] == "searching" and etats[4] == "reviewed"


def test_la_boucle_du_worker_remet_en_file():
    """run_loop appelle la remise en file (sinon le correctif ne tourne jamais)."""
    src = Path(W.__file__).read_text(encoding="utf-8")
    debut = src.index("def run_loop")
    assert "remettre_en_file_searching_perimes" in src[debut:]

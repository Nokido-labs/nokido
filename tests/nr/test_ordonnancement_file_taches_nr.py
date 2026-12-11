"""NR 26/11 : ordonnancement de la file (ordre d'arrivee, motif d'attente nomme, dependance echouee = echec nomme)."""
import sqlite3
from tools import forge_task_executor as ex


def _base(monkeypatch):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, job_id TEXT, status TEXT, depend_de TEXT,"
              " cause_echec TEXT, result TEXT, updated_at TEXT, lease_until TEXT, created_at TEXT,"
              " motif_attente TEXT)")
    monkeypatch.setattr(ex, "_taille_lot_sous_pression", lambda: 10)
    return c


def _ins(c, id_, status, created, motif=None, dep=None, cause=None):
    c.execute("INSERT INTO tasks (id,description,agent,job_id,status,depend_de,cause_echec,created_at,motif_attente)"
              " VALUES (?,?,?,?,?,?,?,?,?)", (id_, "d", "A", "j", status, dep, cause, created, motif))


def test_ordre_arrivee_malgre_motif_attente(monkeypatch):
    c = _base(monkeypatch)
    _ins(c, "vieille", "pending", "2026-11-25T20:40:00", motif="attente de capacité : RAM 85.7%")
    _ins(c, "recente", "pending", "2026-11-26T10:00:00")
    ids = [r[0] for r in ex._fetch_batch_brut(c, "A")]
    assert ids == ["vieille", "recente"]


def test_dependance_failed_echec_nomme(monkeypatch):
    c = _base(monkeypatch)
    _ins(c, "dep", "failed", "2026-11-25T10:00:00")
    _ins(c, "fils", "pending", "2026-11-25T11:00:00", dep='["dep"]')
    assert ex._fetch_batch(c, "A") == []
    st, res, cause = c.execute("SELECT status, result, cause_echec FROM tasks WHERE id='fils'").fetchone()
    assert st == "failed" and "DEPENDANCE_ECHOUEE:dep" in (res or "")
    assert cause == "DEPENDANCE_ECHOUEE:dep"


def test_dependance_cancelled_echec_nomme(monkeypatch):
    c = _base(monkeypatch)
    _ins(c, "dep", "cancelled", "2026-11-25T10:00:00")
    _ins(c, "fils", "pending", "2026-11-25T11:00:00", dep='["dep"]')
    ex._fetch_batch(c, "A")
    assert c.execute("SELECT status FROM tasks WHERE id='fils'").fetchone()[0] == "failed"


def test_dependance_en_cours_attente_nommee(monkeypatch):
    c = _base(monkeypatch)
    _ins(c, "dep", "pending", "2026-11-25T10:00:00")
    _ins(c, "fils", "pending", "2026-11-25T11:00:00", dep='["dep"]')
    ex._fetch_batch(c, "A")
    st, motif = c.execute("SELECT status, motif_attente FROM tasks WHERE id='fils'").fetchone()
    assert st == "pending" and motif and "dep" in motif

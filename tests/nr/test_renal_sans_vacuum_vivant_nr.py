"""NR 17/11 : forge_renal_clearance ne VACUUM plus la base vivante et ne BALAIE plus rag_chunks.

Mines mesurees : run_cycle(dry_run=False) faisait un VACUUM sur place des que la base depassait 500 Mo (56 Go,
V: 30 Go libres) ; deduplicate_rag faisait COUNT(DISTINCT text) sur ~10 M lignes, appele au demarrage du demon
tools/nokido_homeostasis.py ; le __main__ lancait les deux.
"""
import sqlite3
from pathlib import Path

from nokido_agent.app import forge_renal_clearance as rc
from nokido_agent.tools import forge_maintenance_arret as ma


def _interdit(*a, **k):
    raise AssertionError("aucune connexion SQLite attendue")


def test_deduplicate_rag_ne_touche_pas_la_base(tmp_path, monkeypatch):
    db = tmp_path / "embeddings.db"
    sqlite3.connect(str(db)).close()
    monkeypatch.setattr(rc.sqlite3, "connect", _interdit)
    assert rc.RenalClearance(db_path=db).deduplicate_rag() == -1


def test_grosse_base_arme_la_maintenance_sans_vacuum(tmp_path, monkeypatch):
    db = tmp_path / "embeddings.db"
    sqlite3.connect(str(db)).close()
    drapeau = tmp_path / "maintenance" / "vacuum_v.wanted"
    monkeypatch.setattr(ma, "DRAPEAU", drapeau)
    monkeypatch.setattr(rc.RenalClearance, "__init__", lambda self, db_path=None: setattr(self, "db_path", db))
    monkeypatch.setattr(rc.RenalClearance, "purge_obsolete_bak", lambda self, *a: 0)
    monkeypatch.setattr(rc.sqlite3, "connect", _interdit)
    res = rc.run_cycle(dry_run=False, do_vacuum=True, dedup_chunks=False)
    assert res["vacuumed"] is False
    assert res["vacuum_arme_a_l_arret"] == str(drapeau) and drapeau.exists()
    assert '"basculer": false' in drapeau.read_text(encoding="utf-8")


def test_armement_ne_retire_pas_une_bascule_owner(tmp_path, monkeypatch):
    db = tmp_path / "embeddings.db"
    sqlite3.connect(str(db)).close()
    drapeau = tmp_path / "vacuum_v.wanted"
    drapeau.write_text('{"basculer": true}', encoding="utf-8")
    monkeypatch.setattr(ma, "DRAPEAU", drapeau)
    monkeypatch.setattr(rc.RenalClearance, "__init__", lambda self, db_path=None: setattr(self, "db_path", db))
    monkeypatch.setattr(rc.RenalClearance, "purge_obsolete_bak", lambda self, *a: 0)
    rc.run_cycle(dry_run=False, do_vacuum=True)
    assert '"basculer": true' in drapeau.read_text(encoding="utf-8")


def test_main_a_blanc_par_defaut():
    src = Path(rc.__file__).read_text(encoding="utf-8")
    assert "run_cycle(dry_run=False, do_vacuum=True, dedup_chunks=True)" not in src
    assert 'dry_run="--apply" not in sys.argv' in src

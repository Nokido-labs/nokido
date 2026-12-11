"""NR 16/11 : l'abandon de write_retry NOMME la base verrouillée.

Mesure du 16/11 (job_144be7284e64, 6 358 journaux, 7 jours) : 1 479 « database is locked », dont 1 471 sans
aucun nom de base (BiblioWorker 557, ChainExecutor 284, post_commit 175…). Impossible de dire quelle base
est disputée, donc de choisir le remède (writer unique, WAL, Turso/libSQL). Une erreur de verrou qui ne dit
pas QUEL fichier est une source qui se tait.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_db_path  # noqa: E402


def test_abandon_nomme_le_fichier(tmp_path):
    db = tmp_path / "base_disputee_nr.db"
    sqlite3.connect(str(db)).close()

    def op(_conn):
        raise sqlite3.OperationalError("database is locked")

    with pytest.raises(sqlite3.OperationalError) as exc:
        forge_db_path.write_retry(op, attempts=1, base_delay=0.0, timeout=0.1, path=str(db))
    assert "base_disputee_nr.db" in str(exc.value)


def test_erreur_non_verrou_remonte_intacte(tmp_path):
    db = tmp_path / "autre.db"
    sqlite3.connect(str(db)).close()

    def op(_conn):
        raise sqlite3.OperationalError("no such table: t")

    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        forge_db_path.write_retry(op, attempts=2, base_delay=0.0, timeout=0.1, path=str(db))

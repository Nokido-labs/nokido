# -*- coding: utf-8 -*-
"""NR 15/11 : une tache laissee en attente (faute de modele servable) ne monopolise pas la tete de file.
Elle est MARQUEE (lease_until futur), created_at n'est JAMAIS reecrit ; la selection la range apres les
eligibles puis la reprend une fois le delai ecoule."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, job_id TEXT, status TEXT,"
              " created_at TEXT, lease_until TEXT)")
    c.execute("INSERT INTO tasks VALUES ('L','x','CODEX','jl','pending','2026-11-15T10:00:00',NULL)")
    c.execute("INSERT INTO tasks VALUES ('S','x','CODEX','js','pending','2026-11-15T11:00:00',NULL)")
    c.commit()
    return c


def _ids(c):
    return [r[0] for r in T._fetch_batch_brut(c, "CODEX")]


def test_tache_differee_passe_en_fin_de_file(conn):
    assert _ids(conn) == ["L", "S"]
    T._differer_tache(conn, "L")
    assert _ids(conn) == ["S", "L"]  # S n'est plus derriere L ; L reste presente (aucune perte)


def test_created_at_jamais_reecrit(conn):
    T._differer_tache(conn, "L")
    assert conn.execute("SELECT created_at FROM tasks WHERE id='L'").fetchone()[0] == "2026-11-15T10:00:00"
    assert conn.execute("SELECT lease_until FROM tasks WHERE id='L'").fetchone()[0] is not None


def test_reprise_apres_delai(conn):
    T._differer_tache(conn, "L", delai_s=-5)  # delai ecoule
    assert _ids(conn) == ["L", "S"]

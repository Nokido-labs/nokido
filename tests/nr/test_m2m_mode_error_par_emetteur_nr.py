"""NR -- IDN-M2M-011 : bascule en `error` PAR EMETTEUR (liste d'agents activés), avant toute bascule globale.

Mesure réelle 16/12 (hub pid 22088, m2m_origine_taux) : 4 émetteurs actifs, 100 % non signés. Une bascule globale
couperait tout le courrier ; la spec veut durcir un émetteur à la fois. Interrupteur lu à CHAQUE appel :
LAFORGE_M2M_ORIGINE_ERROR_ISS = liste séparée par des virgules (casse ignorée).
"""
from __future__ import annotations

import importlib
import pathlib
import sqlite3
import sys

import pytest

RACINE = pathlib.Path(__file__).resolve().parents[2]
if str(RACINE / "app") not in sys.path:
    sys.path.insert(0, str(RACINE / "app"))
m2m = importlib.import_module("forge_m2m_protocol")


@pytest.fixture
def conn(tmp_path):
    c = sqlite3.connect(str(tmp_path / "m.db"))
    c.execute("CREATE TABLE agent_messages(id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, correlation_id TEXT, "
              "method TEXT, payload TEXT, result TEXT, status TEXT, created_at TEXT, enveloppe TEXT)")
    c.commit()
    return c


def _n(c):
    return c.execute("SELECT COUNT(*) FROM agent_messages").fetchone()[0]


def test_emetteur_liste_est_en_error(monkeypatch):
    monkeypatch.delenv("LAFORGE_M2M_ORIGINE_MODE", raising=False)
    monkeypatch.setenv("LAFORGE_M2M_ORIGINE_ERROR_ISS", "HUB, Antigravity")
    assert m2m.mode_origine("HUB") == "error"
    assert m2m.mode_origine("antigravity") == "error"
    assert m2m.mode_origine("CLAUDE") == "observe"


def test_global_error_reste_global(monkeypatch):
    monkeypatch.setenv("LAFORGE_M2M_ORIGINE_MODE", "error")
    monkeypatch.delenv("LAFORGE_M2M_ORIGINE_ERROR_ISS", raising=False)
    assert m2m.mode_origine("CLAUDE") == "error"


def test_ecrire_refuse_le_non_signe_du_seul_emetteur_liste(monkeypatch, conn):
    monkeypatch.delenv("LAFORGE_M2M_ORIGINE_MODE", raising=False)
    monkeypatch.setenv("LAFORGE_M2M_ORIGINE_ERROR_ISS", "HUB")
    r_hub = m2m.ecrire_message(conn, id="h1", from_agent="HUB", to_agent="CLAUDE", method="m", payload={"a": 1})
    r_cl = m2m.ecrire_message(conn, id="c1", from_agent="CLAUDE", to_agent="HUB", method="m", payload={"a": 1})
    assert r_hub["ecrit"] is False and r_hub["mode"] == "error" and r_hub["verdict"] == "M2M_NON_SIGNE"
    assert r_cl["ecrit"] is True and r_cl["mode"] == "observe"
    assert _n(conn) == 1


def test_sans_variable_tout_reste_observe(monkeypatch):
    monkeypatch.delenv("LAFORGE_M2M_ORIGINE_MODE", raising=False)
    monkeypatch.delenv("LAFORGE_M2M_ORIGINE_ERROR_ISS", raising=False)
    assert m2m.mode_origine("HUB") == "observe"
    assert m2m.mode_origine() == "observe"

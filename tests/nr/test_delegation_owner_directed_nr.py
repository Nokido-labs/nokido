"""NR DLG-001 (16/12) : destination OWNER_DIRECTED jamais remplacee en silence. Point d'entree reel : handle_task_assign."""
from __future__ import annotations

import sqlite3

from tests.nr import test_couture_essai_rsi_dispatcher_nr as C
from app import forge_mcp_registry as R


def _tire(desc, args):
    return "OPENCODE_GLM", {"essai": "rsi_test", "task_id": "essai_0123456789abcdef", "rang_essai": 1,
                            "prob": 0.5}, None


def test_owner_directed_reste_antigravity_essai_non_applique(tmp_path, monkeypatch):
    reg, db, appels = C._reg(tmp_path, monkeypatch, _tire)
    monkeypatch.setattr(R, "_previol_destination", lambda a: {"etat": "DISPONIBLE", "motif": "ok"})
    r = C._assign(reg, {"agent": "ANTIGRAVITY", "task": "consigne moderee", "mode": "OWNER_DIRECTED"})
    assert r["ok"] and r["agent"] == "ANTIGRAVITY" and r["mode"] == "OWNER_DIRECTED"
    assert "essai_rsi" not in r and appels == []
    assert sqlite3.connect(str(db)).execute("SELECT agent FROM tasks").fetchone() == ("ANTIGRAVITY",)


def test_alias_hors_essai_garde_la_destination(tmp_path, monkeypatch):
    reg, db, appels = C._reg(tmp_path, monkeypatch, _tire)
    monkeypatch.setattr(R, "_previol_destination", lambda a: {"etat": "DISPONIBLE", "motif": "ok"})
    r = C._assign(reg, {"agent": "ANTIGRAVITY", "task": "x", "hors_essai": "directive owner"})
    assert r["agent"] == "ANTIGRAVITY" and appels == []


def test_sans_mode_le_tirage_reste_applicable(tmp_path, monkeypatch):
    reg, db, appels = C._reg(tmp_path, monkeypatch, _tire)
    r = C._assign(reg, {"agent": "ANTIGRAVITY", "task": "consigne moderee"})
    assert r["agent"] == "OPENCODE_GLM" and r["mode"] == "OPTIMIZE"


def test_cible_indisponible_refus_et_proposition_sans_ecriture(tmp_path, monkeypatch):
    reg, db, appels = C._reg(tmp_path, monkeypatch, _tire)
    monkeypatch.setattr(R, "_previol_destination",
                        lambda a: {"etat": "INDISPONIBLE", "motif": "hors quota (census local)"})
    r = C._assign(reg, {"agent": "ANTIGRAVITY", "task": "x", "mode": "OWNER_DIRECTED"})
    assert r["ok"] is False and "INDISPONIBLE" in r["error"] and r["proposition"]
    assert r["agent_demande"] == "ANTIGRAVITY"
    assert sqlite3.connect(str(db)).execute("SELECT count(*) FROM tasks").fetchone() == (0,)
    assert appels == []


def test_cible_indisponible_gardee_sur_demande_explicite(tmp_path, monkeypatch):
    reg, db, appels = C._reg(tmp_path, monkeypatch, _tire)
    monkeypatch.setattr(R, "_previol_destination", lambda a: {"etat": "INDISPONIBLE", "motif": "m"})
    r = C._assign(reg, {"agent": "ANTIGRAVITY", "task": "x", "mode": "OWNER_DIRECTED", "accepter_indisponible": True})
    assert r["ok"] and r["agent"] == "ANTIGRAVITY"

"""NR 048 -- tools/forge_taux_autonomie_locale.py est borne au perimetre forge_llm_router.

Etude docs/audits/ETUDE_048_VOIES_LOCALES_2026-12-16.md par. 3 : brancher les ~83 voies locales hors routeur
gonflerait le taux par asymetrie d'instrumentation ; le capteur dit donc SON perimetre, et un evenement
signe par une autre session que `llm_router` n'entre ni dans local ni dans cloud.
Isole : base factice sur tmp_path, catalogue de slots injecte, zero reseau, zero base vivante.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_taux_autonomie_locale as M  # noqa: E402

MAINTENANT = "2026-12-16 15:00:00"


@pytest.fixture(autouse=True)
def _catalogue(monkeypatch):
    monkeypatch.setattr(M, "SLOTS_LOCAUX", frozenset({"llamacpp"}))
    monkeypatch.setattr(M, "SLOTS_CLOUD", frozenset({"groq"}))


def _db(tmp_path: Path, lignes) -> Path:
    db = tmp_path / "token_usage.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE token_events (ts TEXT NOT NULL, provider TEXT NOT NULL, session_id TEXT, "
                "input_tok INTEGER NOT NULL, output_tok INTEGER NOT NULL, cost REAL)")
    con.executemany("INSERT INTO token_events VALUES (?, ?, ?, 10, 5, 0.0)", lignes)
    con.commit()
    con.close()
    return db


def test_positif_routeur_compte_et_perimetre_expose(tmp_path):
    db = _db(tmp_path, [("2026-12-16 14:00:00", "llamacpp", "llm_router"),
                        ("2026-12-16 14:10:00", "groq", "llm_router"),
                        ("2026-12-16 14:20:00", "groq", None)])
    r = M.mesurer_autonomie_locale(db, fenetre_h=24, maintenant=MAINTENANT)
    assert r["etat"] == "OK"
    assert (r["local"], r["cloud"], r["illisible"]) == (1, 2, 0)  # session absente : comportement inchange
    assert r["perimetre"] == M.PERIMETRE == "forge_llm_router"
    assert r["hors_perimetre"] == M.HORS_PERIMETRE and "hors forge_llm_router" in M.HORS_PERIMETRE


def test_negatif_session_hors_routeur_jamais_local_ni_cloud(tmp_path):
    db = _db(tmp_path, [("2026-12-16 14:00:00", "llamacpp", "bench"),
                        ("2026-12-16 14:10:00", "groq", "forge_ping_monitor"),
                        ("2026-12-16 14:20:00", "llamacpp", "llm_router")])
    r = M.mesurer_autonomie_locale(db, fenetre_h=24, maintenant=MAINTENANT)
    assert (r["local"], r["cloud"], r["illisible"]) == (1, 0, 2)
    assert r["taux_local"] == 1.0


def test_negatif_session_vide_traitee_comme_absente(tmp_path):
    r = M.taux_autonomie_locale([{"ts": "2026-12-16 14:00:00", "slot": "groq", "session_id": "  "}],
                                fenetre_s=86400, maintenant=MAINTENANT)
    assert (r["cloud"], r["illisible"]) == (1, 0)


def test_negatif_base_absente_illisible_avec_perimetre(tmp_path):
    r = M.mesurer_autonomie_locale(tmp_path / "absente" / "token_usage.db", fenetre_h=24, maintenant=MAINTENANT)
    assert r["etat"] == "ILLISIBLE"
    assert r["taux_local"] is None
    assert r["perimetre"] == "forge_llm_router" and r["hors_perimetre"] == M.HORS_PERIMETRE

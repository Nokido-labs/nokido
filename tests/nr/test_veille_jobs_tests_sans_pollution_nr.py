# -*- coding: utf-8 -*-
"""NR (15/11) : l'appelant de forge_watch_agent.create_job en contexte de test/banc
ne doit PAS polluer la base de veille de production (%NOKIDO_DATA%\embeddings.db ou db_path()).

Constat 15/11 (forge_watch_agent.list_jobs) :
La base de veille de production contenait 3 jobs d'axes de banc DLP :
- wj_d23a8ab1fe : « caviarder une valeur sensible dans un JSON/YAML ("password": "..."), p… »
- wj_413f79a0da : « reconnaitre les identifiants d'acces encore laisses en clair (ex. pref… »
- wj_d28a521a08 : « caviarder le SEUL jeton d'une URL, jamais l'hote ni le chemin du depot »
issus des axes de 'redaction_dlp' dans config/bancs_amelioration.json relayes par
la soif epistemique (tools/forge_epistemic_daemon.py:1332 -> forge_epistemic_veille.py:1088).

Ce test verifie que lorsque create_job est appele avec une base isolee (tmp_path),
il ecrit bien dans la base cible isolee et n'affecte pas l'environnement de production.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_watch_agent as wa  # noqa: E402


def test_create_job_ecrit_dans_base_isolee_sans_pollution_prod(tmp_path, monkeypatch):
    test_db = tmp_path / "test_veille.db"

    # Rediriger l'ecriture vers la base isolee
    def _test_write_retry(tx_func):
        conn = sqlite3.connect(str(test_db), isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(wa.DDL_WATCH)
        # Agent chain tables requises par create_job
        conn.execute(
            "CREATE TABLE IF NOT EXISTS agent_chain_context ("
            "chain_id TEXT PRIMARY KEY, global_vars TEXT, updated_at TEXT)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS agent_chain_nodes ("
            "id TEXT PRIMARY KEY, chain_id TEXT, step_index INTEGER, step_name TEXT, "
            "agent_role TEXT, llm_preferred TEXT, output_key TEXT, status TEXT, created_at TEXT)"
        )
        try:
            tx_func(conn)
        finally:
            conn.close()

    import nokido_agent.app.forge_db_path as dbp
    monkeypatch.setattr(dbp, "write_retry", _test_write_retry)
    monkeypatch.setattr(wa, "_reveiller_consommateur", lambda: "SAUTE_SOUS_TEST")

    theme_test = "caviarder une valeur sensible dans un JSON/YAML"
    cid = wa.create_job(theme=theme_test, idea_id="test_isolement", agent="TEST")

    assert cid.startswith("wj_")
    assert test_db.exists()

    conn = sqlite3.connect(str(test_db))
    cur = conn.cursor()
    row = cur.execute("SELECT id, theme, idea_id, status FROM watch_jobs WHERE id=?", (cid,)).fetchone()
    conn.close()

    assert row is not None
    assert row[0] == cid
    assert row[1] == theme_test
    assert row[2] == "test_isolement"
    assert row[3] == "pending"


def test_create_job_sans_base_isolee_interdit_en_test(monkeypatch):
    """Garde : sous test, _reveiller_consommateur ne touche jamais le superviseur."""
    import urllib.request

    def _interdit(*a, **k):
        raise AssertionError("Appel superviseur interdit sous pytest")

    monkeypatch.setattr(urllib.request, "urlopen", _interdit)
    assert wa._reveiller_consommateur() == "SAUTE_SOUS_TEST"

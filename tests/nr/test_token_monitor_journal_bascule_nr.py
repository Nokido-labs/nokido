# -*- coding: utf-8 -*-
"""NR — comptabilite des jetons et alerte TOKENS apres bascule des journaux (27/11).

Deux defauts mesures dans `sandbox/jobs/job_3ebdea2ee055.err` :
  1. `forge_token_monitor.migrer()` faisait `from forge_llm_usage_adapters import ...`
     (import plat) alors que les appelants importent `nokido_agent.app.forge_token_monitor`
     avec seulement la racine du depot dans `sys.path` -> `ModuleNotFoundError`.
     Meme defaut latent dans `_CheminJournal._resoudre()` pour `forge_db_path`.
  2. Apres activation de `sandbox/journaux.switch`, `forge_token_monitor.DB`
     pointe vers `sandbox/journal_token_usage.db`, mais l'alerte TOKENS de
     `log_call()` ecrivait `INSERT INTO network_log` sur cette connexion alors
     que `network_log` vit dans la base RAG (`forge_db_path.db_path()`).
"""
from __future__ import annotations

import importlib
import logging
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _sans_app_dans_sys_path(monkeypatch) -> None:
    """Retire `ROOT/app` de `sys.path` et garantit `ROOT` present."""
    app_canon = os.path.normcase(os.path.realpath(str(ROOT / "app")))
    filtres = []
    for entree in sys.path:
        if not entree:
            continue
        try:
            canon = os.path.normcase(os.path.realpath(entree))
        except OSError:
            filtres.append(entree)
            continue
        if canon != app_canon:
            filtres.append(entree)
    if str(ROOT) not in filtres:
        filtres.insert(0, str(ROOT))
    monkeypatch.setattr(sys, "path", filtres)


def _creer_base_network_log(chemin: Path) -> None:
    """Cree une base isolee portant la table `network_log` (schema nokido_hub)."""
    conn = sqlite3.connect(str(chemin), timeout=5)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS network_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL, channel TEXT NOT NULL,
                direction TEXT NOT NULL, tool TEXT, method TEXT,
                provider TEXT, model TEXT, agent TEXT, ring INTEGER,
                latency_ms REAL, status TEXT,
                payload_in TEXT, payload_out TEXT,
                meta TEXT, client_ip TEXT, session_id TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_nl_ts ON network_log(ts DESC)")
        conn.commit()
    finally:
        conn.close()


def test_migrer_reussit_sans_app_dans_sys_path(tmp_path, monkeypatch):
    _sans_app_dans_sys_path(monkeypatch)
    monkeypatch.delitem(sys.modules, "forge_llm_usage_adapters", raising=False)
    monkeypatch.delitem(sys.modules, "nokido_agent.app.forge_llm_usage_adapters", raising=False)

    tm = importlib.import_module("nokido_agent.app.forge_token_monitor")
    db_journal = tmp_path / "journal_token_usage.db"
    conn = sqlite3.connect(str(db_journal), timeout=5)
    try:
        ajoutees = tm.migrer(conn)
        colonnes = {r[1] for r in conn.execute("PRAGMA table_info(token_usage)")}
    finally:
        conn.close()

    for col in ("cache_read_tokens", "served_model", "attempts"):
        assert col in ajoutees
    for col in ("id", "ts", "agent_id", "provider", "model", "total_tokens",
                "cache_read_tokens", "provenance", "served_model", "attempts"):
        assert col in colonnes


def test_chemin_journal_resout_sans_app_dans_sys_path(tmp_path, monkeypatch):
    _sans_app_dans_sys_path(monkeypatch)
    monkeypatch.delitem(sys.modules, "forge_db_path", raising=False)
    monkeypatch.delitem(sys.modules, "nokido_agent.app.forge_db_path", raising=False)

    cible = tmp_path / "journal_token_usage.db"
    monkeypatch.setenv("LAFORGE_JOURNAL_TOKEN_USAGE_DB", str(cible))

    tm = importlib.import_module("nokido_agent.app.forge_token_monitor")
    assert os.path.normcase(os.path.realpath(str(tm.DB))) == os.path.normcase(
        os.path.realpath(str(cible))
    )


def test_log_call_bascule_ecrit_usage_dans_journal_et_alerte_dans_rag(
    tmp_path, monkeypatch, caplog
):
    _sans_app_dans_sys_path(monkeypatch)
    monkeypatch.delitem(sys.modules, "forge_llm_usage_adapters", raising=False)
    monkeypatch.delitem(sys.modules, "nokido_agent.app.forge_llm_usage_adapters", raising=False)

    rag_db = tmp_path / "rag.db"
    _creer_base_network_log(rag_db)

    sandbox_dir = tmp_path / "sandbox"
    sandbox_dir.mkdir()
    switch = sandbox_dir / "journaux.switch"
    switch.write_text("1\n", encoding="utf-8")

    fdb = importlib.import_module("nokido_agent.app.forge_db_path")
    monkeypatch.setattr(fdb, "_ROOT", tmp_path)
    monkeypatch.setattr(fdb, "_JOURNAUX_SWITCH", switch)
    monkeypatch.delenv("LAFORGE_JOURNAL_TOKEN_USAGE_DB", raising=False)
    monkeypatch.setenv("LAFORGE_DB", str(rag_db))

    tm = importlib.import_module("nokido_agent.app.forge_token_monitor")
    with caplog.at_level(logging.WARNING, logger="Nokido.TokenMonitor"):
        tm.log_call(
            agent_id="forge_agent_proxy",
            provider="gemini",
            model="gemini-2.5-flash",
            prompt_tokens=9000,
            completion_tokens=500,
            latency_ms=250.0,
            source="agent_proxy",
            session_id="sess_bascule",
            alerter=True,
        )

    journal_db = sandbox_dir / "journal_token_usage.db"
    assert journal_db.is_file()

    j_conn = sqlite3.connect(str(journal_db), timeout=5)
    try:
        usage_rows = j_conn.execute(
            "SELECT total_tokens, model, session_id FROM token_usage"
        ).fetchall()
        nl_tables = j_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='network_log'"
        ).fetchall()
    finally:
        j_conn.close()

    assert usage_rows == [(9500, "gemini-2.5-flash", "sess_bascule")]
    assert nl_tables == []

    r_conn = sqlite3.connect(str(rag_db), timeout=5)
    try:
        nl_rows = r_conn.execute(
            "SELECT channel, status, agent, provider, model, session_id FROM network_log"
        ).fetchall()
    finally:
        r_conn.close()

    assert nl_rows == [
        ("TOKENS", "WARN", "forge_agent_proxy", "gemini", "gemini-2.5-flash", "sess_bascule")
    ]
    assert "NON GARANTI" not in caplog.text
    assert "alerte TOKENS NON ecrite" not in caplog.text


def test_alerte_tokens_sans_table_network_log_previent_et_garde_usage(
    tmp_path, monkeypatch, caplog
):
    rag_db = tmp_path / "rag_vide.db"
    sqlite3.connect(str(rag_db), timeout=5).close()
    journal_db = tmp_path / "journal_token_usage.db"

    monkeypatch.setenv("LAFORGE_DB", str(rag_db))
    monkeypatch.setenv("LAFORGE_JOURNAL_TOKEN_USAGE_DB", str(journal_db))

    tm = importlib.import_module("nokido_agent.app.forge_token_monitor")
    with caplog.at_level(logging.WARNING, logger="Nokido.TokenMonitor"):
        tm.log_call(
            agent_id="forge_agent_proxy",
            provider="gemini",
            model="gemini-2.5-flash",
            prompt_tokens=9000,
            completion_tokens=500,
            latency_ms=250.0,
            source="agent_proxy",
            session_id="sess_sans_table",
            alerter=True,
        )

    j_conn = sqlite3.connect(str(journal_db), timeout=5)
    try:
        usage_count = j_conn.execute("SELECT COUNT(*) FROM token_usage").fetchone()[0]
        j_nl = j_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='network_log'"
        ).fetchall()
    finally:
        j_conn.close()

    r_conn = sqlite3.connect(str(rag_db), timeout=5)
    try:
        r_nl = r_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='network_log'"
        ).fetchall()
    finally:
        r_conn.close()

    assert usage_count == 1
    assert j_nl == []
    assert r_nl == []
    assert "alerte TOKENS NON ecrite" in caplog.text
    assert "no such table: network_log" in caplog.text
    assert "rag_vide.db" in caplog.text


def test_alerte_tokens_base_rag_absente_ne_cree_pas_fichier_et_previent(
    tmp_path, monkeypatch, caplog
):
    rag_absent = tmp_path / "rag_inexistant.db"
    journal_db = tmp_path / "journal_token_usage.db"

    monkeypatch.setenv("LAFORGE_DB", str(rag_absent))
    monkeypatch.setenv("LAFORGE_JOURNAL_TOKEN_USAGE_DB", str(journal_db))

    tm = importlib.import_module("nokido_agent.app.forge_token_monitor")
    with caplog.at_level(logging.WARNING, logger="Nokido.TokenMonitor"):
        tm.log_call(
            agent_id="forge_agent_proxy",
            provider="gemini",
            model="gemini-2.5-flash",
            prompt_tokens=9000,
            completion_tokens=500,
            latency_ms=250.0,
            source="agent_proxy",
            session_id="sess_absent",
            alerter=True,
        )

    j_conn = sqlite3.connect(str(journal_db), timeout=5)
    try:
        usage_count = j_conn.execute("SELECT COUNT(*) FROM token_usage").fetchone()[0]
    finally:
        j_conn.close()

    assert usage_count == 1
    assert not rag_absent.exists()
    assert "alerte TOKENS NON ecrite" in caplog.text
    assert "rag_inexistant.db" in caplog.text


def test_compat_monkeypatch_db_et_alerter_false(tmp_path, monkeypatch):
    single_db = tmp_path / "single.db"
    _creer_base_network_log(single_db)

    tm = importlib.import_module("nokido_agent.app.forge_token_monitor")
    monkeypatch.setattr(tm, "DB", single_db)

    tm.log_call(
        agent_id="forge_agent_proxy",
        provider="gemini",
        model="gemini-2.5-flash",
        prompt_tokens=9000,
        completion_tokens=500,
        latency_ms=250.0,
        source="agent_proxy",
        session_id="sess_1",
        alerter=False,
    )

    conn = sqlite3.connect(str(single_db), timeout=5)
    try:
        assert conn.execute("SELECT COUNT(*) FROM token_usage").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM network_log").fetchone()[0] == 0
    finally:
        conn.close()

    tm.log_call(
        agent_id="forge_agent_proxy",
        provider="gemini",
        model="gemini-2.5-flash",
        prompt_tokens=9000,
        completion_tokens=500,
        latency_ms=250.0,
        source="agent_proxy",
        session_id="sess_2",
        alerter=True,
    )

    conn = sqlite3.connect(str(single_db), timeout=5)
    try:
        assert conn.execute("SELECT COUNT(*) FROM token_usage").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM network_log").fetchone()[0] == 1
    finally:
        conn.close()


def test_adapters_migrer_reussit_sans_app_dans_sys_path(tmp_path, monkeypatch):
    _sans_app_dans_sys_path(monkeypatch)
    monkeypatch.delitem(sys.modules, "forge_token_monitor", raising=False)
    monkeypatch.delitem(sys.modules, "nokido_agent.app.forge_token_monitor", raising=False)
    monkeypatch.delitem(sys.modules, "forge_llm_usage_adapters", raising=False)
    monkeypatch.delitem(sys.modules, "nokido_agent.app.forge_llm_usage_adapters", raising=False)

    adapters = importlib.import_module("nokido_agent.app.forge_llm_usage_adapters")
    db_journal = tmp_path / "journal_via_adapter.db"
    conn = sqlite3.connect(str(db_journal), timeout=5)
    try:
        ajoutees = adapters.migrer(conn)
        colonnes = {r[1] for r in conn.execute("PRAGMA table_info(token_usage)")}
    finally:
        conn.close()

    assert "cache_read_tokens" in ajoutees
    assert {"id", "total_tokens", "cache_read_tokens", "served_model"} <= colonnes

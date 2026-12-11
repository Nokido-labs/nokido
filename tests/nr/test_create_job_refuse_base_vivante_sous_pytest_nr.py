# -*- coding: utf-8 -*-
"""NR 06/12 : des tests creaient de VRAIES veilles. Mesure job_c9b84ed6997e : 20 veilles SOIF_EPISTEMIQUE le 06/12,
16 par un rejeu NR (job_dfa88d4d7f48) et 4 par un diagnostic (job_bbf406d88048) -- run_once atteignait les lacunes
reelles puis create_job ecrivait dans la base vivante. Le test fautif est isole (8b5bfcca9) mais d'autres le font
aussi : garde GLOBAL (doctrine : interrupteur lu a chaque appel, jamais site par site) -- sous pytest, create_job
refuse d'ecrire dans la base vivante par defaut. Une base redirigee (LAFORGE_DB vers un fichier de test) reste admise."""
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_watch_agent as W  # noqa: E402

_SCHEMA = """
CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, theme TEXT, idea_id TEXT, step TEXT, status TEXT, agent TEXT,
                         created_at TEXT, updated_at TEXT);
CREATE TABLE agent_chain_context (chain_id TEXT PRIMARY KEY, global_vars TEXT, updated_at TEXT);
CREATE TABLE agent_chain_nodes (id TEXT PRIMARY KEY, chain_id TEXT, step_index INTEGER, step_name TEXT,
                                agent_role TEXT, llm_preferred TEXT, output_key TEXT, status TEXT, created_at TEXT);
"""


def _base(tmp_path, monkeypatch):
    db = tmp_path / "embeddings.db"
    c = sqlite3.connect(db)
    c.executescript(_SCHEMA)
    c.commit()
    c.close()
    monkeypatch.setenv("LAFORGE_DB", str(db))
    monkeypatch.setattr(W, "_reveiller_consommateur", lambda: None)
    return db


def _compte(db):
    c = sqlite3.connect(db)
    try:
        return c.execute("SELECT COUNT(*) FROM watch_jobs").fetchone()[0]
    finally:
        c.close()


def test_sous_pytest_la_base_vivante_est_refusee(tmp_path, monkeypatch):
    db = _base(tmp_path, monkeypatch)
    # la base temporaire JOUE la base vivante : aucune ecriture reelle, meme en phase rouge
    monkeypatch.setattr(W, "_base_vivante_defaut", lambda: str(db.resolve()), raising=False)
    with pytest.raises(RuntimeError, match="base vivante"):
        W.create_job("theme de test", idea_id="nr_base_vivante", agent="TEST")
    assert _compte(db) == 0


def test_une_base_redirigee_reste_admise(tmp_path, monkeypatch):
    db = _base(tmp_path, monkeypatch)
    monkeypatch.setattr(W, "_base_vivante_defaut", lambda: str(tmp_path / "autre" / "embeddings.db"),
                        raising=False)
    cid = W.create_job("theme de test", idea_id="nr_base_vivante", agent="TEST")
    assert cid.startswith("wj_") and _compte(db) == 1

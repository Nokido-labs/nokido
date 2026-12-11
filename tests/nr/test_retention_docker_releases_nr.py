# -*- coding: utf-8 -*-
"""NR 06/12 : docker_releases (forge_chain_executor, une ligne par chaine) n'avait aucune purge -- avertissement
firehose a chaque commit de l'executeur (anti-regression incident 47 Go). La purge des chaines
(_purge_watch_chains, liste blanche des chaines PROUVEES reussies) emporte desormais la relache de la chaine purgee,
et les relaches anciennes orphelines ; une relache `pending` (intention en cours) n'est JAMAIS purgee."""
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_log_retention as L  # noqa: E402

VIEUX = "2020-01-01T00:00:00+00:00"


def _base(tmp_path):
    db = tmp_path / "RAG" / "embeddings.db"
    db.parent.mkdir(parents=True)
    c = sqlite3.connect(db)
    c.executescript("""
        CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, status TEXT);
        CREATE TABLE agent_chain_nodes (id TEXT PRIMARY KEY, chain_id TEXT, status TEXT, created_at TEXT);
        CREATE TABLE agent_chain_context (chain_id TEXT PRIMARY KEY, global_vars TEXT, updated_at TEXT);
        CREATE TABLE docker_releases (chain_id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'pending',
                                      requested_at TEXT, released_at TEXT);
    """)
    c.execute("INSERT INTO watch_jobs VALUES ('wj_vieille', 'completed')")
    c.execute("INSERT INTO agent_chain_nodes VALUES ('n1', 'wj_vieille', 'completed', ?)", (VIEUX,))
    c.execute("INSERT INTO agent_chain_context VALUES ('wj_vieille', '{}', ?)", (VIEUX,))
    c.execute("INSERT INTO docker_releases VALUES ('wj_vieille', 'released', ?, ?)", (VIEUX, VIEUX))
    c.execute("INSERT INTO docker_releases VALUES ('wj_orpheline', 'released', ?, ?)", (VIEUX, VIEUX))
    c.execute("INSERT INTO docker_releases VALUES ('wj_en_cours', 'pending', ?, NULL)", (VIEUX,))
    c.commit()
    c.close()
    return db


def test_la_purge_des_chaines_emporte_leurs_relaches_docker(tmp_path, monkeypatch):
    db = _base(tmp_path)
    monkeypatch.setattr(L, "ROOT", tmp_path)
    r = L._purge_watch_chains(dry=False)
    c = sqlite3.connect(db)
    restes = {x[0] for x in c.execute("SELECT chain_id FROM docker_releases")}
    c.close()
    assert restes == {"wj_en_cours"}, (r, restes)
    assert r.get("docker_releases_purged") == 2


def test_dry_run_ne_touche_rien(tmp_path, monkeypatch):
    db = _base(tmp_path)
    monkeypatch.setattr(L, "ROOT", tmp_path)
    r = L._purge_watch_chains(dry=True)
    c = sqlite3.connect(db)
    n = c.execute("SELECT COUNT(*) FROM docker_releases").fetchone()[0]
    c.close()
    assert n == 3 and r.get("docker_releases_purged") == 2

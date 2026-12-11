"""NR 06/12 (ecart TDD de d4bf92626, canari v3 job_18923c91a998).

_call_ingest posait context["ingest_ecarts"] dans le dict EN MEMOIRE du noeud : le canari relu depuis
agent_chain_context rendait None alors que 2 PMC avaient ete ecartes hors critere. Les voisins persistent par
self.update_context (refine_ecartes, crawl4ai, crawl_fait) ; les motifs d'ecart doivent faire de meme.
"""
from __future__ import annotations

import asyncio
import sqlite3

from nokido_agent.app import forge_chain_executor as E
from nokido_agent.app import forge_watch_agent as W


def test_call_ingest_persiste_les_motifs_d_ecart(monkeypatch):
    def faux_ingest(conn, chain_id, theme, results, critere=None):
        W._ECARTS_INGEST[chain_id] = {"hors_critere_lacune": 2, "sans_corps": 1}
        return 0

    monkeypatch.setattr(W, "_step_ingest", faux_ingest)
    monkeypatch.setattr(W, "_audit_chunks_quality", lambda conn, theme, threshold=0.55: {"dropped": 0})
    monkeypatch.setattr(W, "_get_conn", lambda: sqlite3.connect(":memory:"))
    ex = object.__new__(E.ChainExecutor)
    persiste = {}
    monkeypatch.setattr(ex, "update_context", lambda cid, upd: persiste.setdefault(cid, {}).update(upd), raising=False)
    n = asyncio.run(ex._call_ingest({"chain_id": "wj_test"}, {"theme": "torpeur", "crawled_results": []}))
    assert n == 0
    assert persiste.get("wj_test", {}).get("ingest_ecarts") == {"hors_critere_lacune": 2, "sans_corps": 1}, persiste

# -*- coding: utf-8 -*-
"""NR 06/12 (5e critique ChatGPT, ordre 1 ; prerequis owner avant toute digestion massive) : FILTRE PAR CRITERE DE
LACUNE AVANT INGESTION.

Canari aval torpeur (job_d8cc59caad11) : la veille soif sur la torpeur a ingere PMC3480633 (pleine conscience, 375
morceaux) et PMC5517413 (thyroide, 394 morceaux) -- hors sujet. Cause : create_job(urls=) prend la chaine courte
crawl -> ingest sans `refine` (pertinence fixee a 10) et rien ne verifie titre ni resume contre le besoin.

Contrat : le critere de la lacune (memes termes que l'instrument aval) voyage dans le contexte de la chaine
(`critere_lacune`) ; `_step_ingest` n'ingere un document que si son titre + le debut de son texte (zone du resume)
contient TOUS les termes. Sans critere : comportement inchange.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_watch_agent as W  # noqa: E402

CRITERE = {"termes": ["torpor", "metabolic"], "source": "lacune:nr"}
_PROSE = " Further sections discuss methods, cohorts and statistics in detail." * 40


def _refined():
    return [
        {"url": "https://pmc.example/torpeur", "title": "Daily torpor and metabolic depression in mammals",
         "relevance": 10, "content": "Daily torpor and metabolic depression in mammals. Abstract: torpor lowers the "
                                     "metabolic rate." + _PROSE},
        {"url": "https://pmc.example/thyroide", "title": "Thyroid hormone in pregnancy", "relevance": 10,
         "content": "Thyroid hormone in pregnancy. Abstract: maternal thyroid function." + _PROSE},
        # les termes n'apparaissent que LOIN dans le corps (references, discussion) : hors titre et resume
        {"url": "https://pmc.example/pleine-conscience", "title": "Mindfulness and stress", "relevance": 10,
         "content": "Mindfulness and stress. Abstract: mindfulness reduces stress." + _PROSE * 3
                    + " See also torpor and metabolic studies."},
    ]


def _base():
    c = sqlite3.connect(":memory:")
    c.executescript(W.DDL_WATCH)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT,"
              " author TEXT, ingested_at TEXT, created_at TEXT, embedding BLOB, sequence_id INTEGER, meta TEXT,"
              " hash TEXT, canonical_id TEXT, embedding_model TEXT, active INTEGER DEFAULT 1)")
    c.commit()
    return c


@pytest.fixture(autouse=True)
def _calme(monkeypatch):
    monkeypatch.setattr(W, "_broadcast", lambda evt: None, raising=False)
    monkeypatch.delenv("LAFORGE_VEILLE_EMBED_INLINE", raising=False)


def _sources(c):
    return {r[0] for r in c.execute("SELECT DISTINCT source FROM rag_chunks")}


def test_le_critere_ecarte_les_documents_hors_titre_et_resume():
    c = _base()
    W._step_ingest(c, "wj_crit", "torpeur", _refined(), critere=CRITERE)
    assert _sources(c) == {"https://pmc.example/torpeur"}


def test_sans_critere_le_comportement_est_inchange():
    c = _base()
    W._step_ingest(c, "wj_sans", "torpeur", _refined())
    assert len(_sources(c)) == 3


def test_le_critere_voyage_dans_le_contexte_de_la_chaine(monkeypatch):
    ecrits = []

    class _Conn:
        def execute(self, sql, params=()):
            ecrits.append((sql, params))

    import nokido_agent.app.forge_db_path as dbp
    monkeypatch.setattr(dbp, "write_retry", lambda fn: fn(_Conn()))
    monkeypatch.setattr(W, "verifier_gate_digestion", lambda *a, **k: (True, ""))
    monkeypatch.setattr(W, "_reveiller_consommateur", lambda: None)
    W.create_job("torpeur", urls=["https://pmc.example/torpeur"], critere=CRITERE)
    ctx = [json.loads(p[1]) for s, p in ecrits if "agent_chain_context" in s]
    assert ctx and ctx[0]["critere_lacune"]["termes"] == ["torpor", "metabolic"]


def test_un_critere_sans_terme_est_refuse(monkeypatch):
    monkeypatch.setattr(W, "verifier_gate_digestion", lambda *a, **k: (True, ""))
    with pytest.raises(ValueError):
        W.create_job("torpeur", urls=["https://pmc.example/torpeur"], critere={"termes": []})

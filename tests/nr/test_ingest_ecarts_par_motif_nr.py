# -*- coding: utf-8 -*-
"""NR 06/12 : le canari torpeur wj_e828bbb9a1 a ingere 0 morceau, noeud ingest « degraded », AUCUN motif : 8 gardes
d'ecart incrementaient n_skipped seul ; leur logger.warning n'atteint pas le journal du consommateur (tail vide).
Il a fallu deux mesures (job_bdfa15a15a15, job_8b8c1d69a810) pour trancher filtre / doublon / crawl. Contrat : les
ecarts sont comptes PAR MOTIF pour la chaine (_ECARTS_INGEST[job_id]), relus par l'executeur dans le contexte."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_watch_agent as W  # noqa: E402


def test_ecarts_comptes_par_motif():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT)")
    conn.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, theme TEXT, idea_id TEXT, step TEXT, status TEXT, "
                 "keywords_json TEXT, search_results_json TEXT, refined_json TEXT, n_ingested INTEGER, "
                 "n_stored INTEGER, agent TEXT, created_at TEXT, updated_at TEXT, error TEXT)")
    conn.execute("INSERT INTO watch_jobs (id, theme, step, status) VALUES ('wj_nr_ecarts', 'theme', 'ingest', "
                 "'running')")
    prose = ("Cette phrase de prose decrit un sujet sans aucun rapport avec la lacune visee par le critere. " * 80)
    refined = [
        {"url": "https://a.test/1", "relevance": 0, "content": prose},
        {"url": "https://a.test/2", "relevance": 10, "content": "court"},
        {"url": "https://a.test/3", "relevance": 10, "title": "Autre sujet", "content": prose},
    ]
    n = W._step_ingest(conn, "wj_nr_ecarts", "theme", refined,
                       critere={"termes": ["torpor"], "source": "lacune:test"})
    assert n == 0
    assert W._ECARTS_INGEST.get("wj_nr_ecarts") == {"pertinence": 1, "sans_corps": 1, "hors_critere_lacune": 1}

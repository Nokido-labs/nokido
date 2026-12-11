"""NR 05/12 (recette colonies wj_1f69af393e) : 551 fragments sur 6 sources, mais _step_digest lisait
`source IN (...) ORDER BY rowid LIMIT 120` -> les 120 premiers = la 1re source seule ; le tri multi-sources (22edba834)
ne voyait jamais les 5 autres (brouillon : « 34 retenus de 1/1 source »). Regle : comptage par l'index des sources
(couvrant, aucun texte lu), quota REPARTI entre sources, lecture par source bornee. Base FACTICE, 0 acces a V:."""
import json
import sqlite3

from nokido_agent.app import forge_watch_agent as wa

THEME = "evolution agentique colonies CORAL AEVO"
URLS = ["https://a.example/coral", "https://b.example/aevo", "https://c.example/colonies"]
PHRASES = {
    "A": "SOURCE_A explains colony agents sharing an archive of programs and mutating them with language models.",
    "B": "SOURCE_B describes asynchronous evolution where many agents improve code against a verifier score.",
    "C": "SOURCE_C reports ablations on population size, tree search budget and feedback for agentic colonies.",
}


def _base(n_a=150, n_b=4, n_c=4):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT)")
    c.execute("CREATE INDEX idx_domain ON rag_chunks(domain)")
    c.execute("CREATE INDEX idx_rag_chunks_role_hint ON rag_chunks(role_hint)")
    c.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, theme TEXT, status TEXT, step TEXT, n_ingested INT, "
              "n_stored INT, created_at TEXT, updated_at TEXT, refined_json TEXT)")
    ref = json.dumps({"candidats": [{"t": u, "u": u} for u in URLS], "refus": []})
    c.execute("INSERT INTO watch_jobs VALUES (?,?,?,?,?,?,?,?,?)",
              ("wj_c", THEME, "ingere_non_digere", "done", 1, 1, "2026-12-05", "", ref))
    for cle, url, n in (("A", URLS[0], n_a), ("B", URLS[1], n_b), ("C", URLS[2], n_c)):
        for i in range(n):  # la 1re source est inseree D'ABORD : c'est elle que l'ordre rowid servait seule
            c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?)",
                      ("%s_%03d" % (cle, i), PHRASES[cle], url, "watch_veille", "veille:" + THEME[:30]))
    return c


def test_quota_reparti_entre_sources():
    assert wa._repartir_quota({"a": 150, "b": 4, "c": 4}, 120) == {"a": 112, "b": 4, "c": 4}
    assert wa._repartir_quota({"a": 100, "b": 100}, 120) == {"a": 60, "b": 60}
    assert wa._repartir_quota({"a": 3}, 120) == {"a": 3}
    assert wa._repartir_quota({}, 120) == {}


def test_toutes_les_sources_du_job_sont_lues():
    rows = wa._lire_sources_du_job(_base(), URLS)
    assert {r[1] for r in rows} == set(URLS), {r[1] for r in rows}
    # 06/12 (owner « corriger durablement l'ingestion de veille » ; NR test_digest_lecture_integrale_nr) : la borne
    # n'est plus 120 fragments muets mais la borne haute DITE au brouillon
    assert len(rows) <= wa._digest_max_lecture()


def test_le_brouillon_porte_les_trois_sources(tmp_path):
    r = wa._step_digest(_base(), "wj_c", THEME, docs_dir=tmp_path)
    txt = open(r["draft_path"], encoding="utf-8").read()
    assert all(m in txt for m in ("SOURCE_A", "SOURCE_B", "SOURCE_C")), "une source manque au brouillon"
    assert r.get("provenance") == "sources_du_job"


def test_plans_par_index_jamais_scan():
    c = _base()
    for sql, args in ((wa._SQL_DIGEST_COMPTE.format(ph="?,?"), tuple(URLS[:2])),
                      (wa._SQL_DIGEST_UNE_SOURCE, (URLS[0], 5))):
        plan = [str(x[-1]) for x in c.execute("EXPLAIN QUERY PLAN " + sql, args)]
        assert not wa._plan_lecture_refuse(plan) and "idx_rag_source" in " ".join(plan), plan

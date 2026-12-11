"""NR 01/12 : la lecture des fragments par _step_digest n'etait PAS selective, et melangeait les veilles.

Mesure (%NOKIDO_DATA%\embeddings.db, job_400678f6764c) : `WHERE domain='watch_veille' AND role_hint=?` -> plan
`USING INDEX idx_domain (domain=?)` alors que idx_rag_chunks_role_hint (~101 lignes/valeur) et idx_rag_source existent :
tout le domaine parcouru en rowid jusqu'a 120 correspondances (piege du 19/11 « USING INDEX mais 5,1 Go lus »).
Et role_hint = theme[:30] est partage par 21 prefixes de themes distincts (job_8b408f52fac1).
Regle : lire par les SOURCES de la veille (refined_json.candidats[].u) avec `+domain` ; repli role_hint avec `+domain`,
provenance dite ; la garde refuse idx_domain comme un SCAN. Base FACTICE, 0 acces a V:."""
import json
import sqlite3

from nokido_agent.app import forge_watch_agent as wa

RH = "veille:integer hash function Jenkins "


def _base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT)")
    c.execute("CREATE INDEX idx_domain ON rag_chunks(domain)")
    c.execute("CREATE INDEX idx_rag_chunks_role_hint ON rag_chunks(role_hint)")
    c.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, theme TEXT, status TEXT, step TEXT, n_ingested INT, "
              "n_stored INT, created_at TEXT, updated_at TEXT, refined_json TEXT)")
    ref_a = json.dumps({"candidats": [{"t": "prospector", "u": "https://github.com/skeeto/hash-prospector"}], "refus": []})
    ref_b = json.dumps({"candidats": [{"t": "arxiv", "u": "http://arxiv.org/abs/2105.00790v2"}], "refus": []})
    for jid, th, ref in (("wj_a", "integer hash function Jenkins 32-bit mix A", ref_a),
                         ("wj_b", "integer hash function Jenkins 32-bit mix B", ref_b)):
        c.execute("INSERT INTO watch_jobs VALUES (?,?,?,?,?,?,?,?,?)",
                  (jid, th, "ingere_non_digere", "done", 1, 1, "2026-12-01", "", ref))
    prose = " explains invertible integer hash mixing with xorshift multiply steps and avalanche measures for 32-bit keys."
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?)",
              ("c_a", "SOURCE_A" + prose, "https://github.com/skeeto/hash-prospector", "watch_veille", RH))
    c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?)",
              ("c_b", "SOURCE_B" + prose, "http://arxiv.org/abs/2105.00790v2", "watch_veille", RH))
    # stats qui font croire idx_domain ultra-selectif : le planificateur le prendrait sans `+domain`
    c.execute("ANALYZE")
    c.execute("DELETE FROM sqlite_stat1 WHERE idx='idx_domain'")
    c.execute("INSERT INTO sqlite_stat1 VALUES ('rag_chunks','idx_domain','1000000 1')")
    c.execute("ANALYZE sqlite_master")
    return c


def test_le_brouillon_ne_lit_que_les_sources_de_sa_veille(tmp_path):
    r = wa._step_digest(_base(), "wj_a", "integer hash function Jenkins 32-bit mix A", docs_dir=tmp_path)
    txt = open(r["draft_path"], encoding="utf-8").read()
    assert "SOURCE_A" in txt and "SOURCE_B" not in txt
    assert r.get("provenance") == "sources_du_job"


def test_plans_de_lecture_sans_idx_domain():
    c = _base()
    for sql, args in ((wa._SQL_DIGEST_SOURCES.format(ph="?"), ("https://x",)), (wa._SQL_DIGEST_ROLE, (RH,))):
        plan = " ".join(str(r[-1]) for r in c.execute("EXPLAIN QUERY PLAN " + sql, args))
        assert "idx_domain" not in plan and "SCAN" not in plan, plan


def test_repli_role_hint_dit_sa_provenance(tmp_path):
    c = _base()
    c.execute("UPDATE watch_jobs SET refined_json=NULL WHERE id='wj_a'")
    r = wa._step_digest(c, "wj_a", "integer hash function Jenkins 32-bit mix A", docs_dir=tmp_path)
    assert r.get("provenance") == "role_hint_partage"


def test_garde_refuse_un_plan_par_idx_domain():
    assert wa._plan_lecture_refuse(["SEARCH rag_chunks USING INDEX idx_domain (domain=?)"])
    assert wa._plan_lecture_refuse(["SCAN rag_chunks"])
    assert not wa._plan_lecture_refuse(["SEARCH rag_chunks USING INDEX idx_rag_source (source=?)"])

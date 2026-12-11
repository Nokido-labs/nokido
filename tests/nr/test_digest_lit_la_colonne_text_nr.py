"""NR 25/11 : le noeud digest (forge_watch_agent._step_digest) lisait `content`, colonne absente de rag_chunks (l'ingest
ecrit `text`, forge_watch_agent.py:2149) ; l'erreur SQL etait avalee -> chunks_lus=0 sur 263 ingeres, 4 brouillons
vides (wj_134ac3e6ad...). Base FACTICE au schema reel, 0 acces a V:."""
import sqlite3

from nokido_agent.app import forge_watch_agent as wa

THEME = "equality saturation e-graph egg egglog rewrite rules extraction"


def _base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, role_hint TEXT)")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, status TEXT, step TEXT, n_ingested INT, n_stored INT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_test', 'running', 'digest', 2, 2)")
    for i in range(2):
        c.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,?)",
                  ("c%d" % i, "egg extraction par cout minimal, regle %d" % i, "https://ex/%d" % i,
                   "watch_veille", "veille:" + THEME[:30]))
    return c


def test_digest_lit_les_fragments_ingeres(tmp_path):
    r = wa._step_digest(_base(), "wj_test", THEME, docs_dir=tmp_path)
    assert r["ok"] and r["n_chunks"] == 2, r
    assert "egg extraction par cout minimal" in open(r["draft_path"], encoding="utf-8").read()

"""NR 25/11 (morphologie cible, lot 1, choix owner) : une colonne manquante de rag_chunks fait ECHOUER l'etape au lieu
de rendre un resultat vide silencieux (cas reel : _step_digest lisait une colonne absente, 4 brouillons vides).
_step_ingest portait deja la garde (PRAGMA table_info) ; _step_digest la recoit. Base factice, 0 acces a V:."""
import sqlite3

from nokido_agent.app import forge_watch_agent as wa


def _base_sans_text():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, contenu TEXT, source TEXT, domain TEXT, role_hint TEXT)")
    c.execute("CREATE TABLE watch_jobs (id TEXT PRIMARY KEY, status TEXT, step TEXT, n_ingested INT, n_stored INT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_x', 'running', 'digest', 5, 5)")
    return c


def test_digest_echoue_sur_schema_incomplet(tmp_path):
    r = wa._step_digest(_base_sans_text(), "wj_x", "theme quelconque", docs_dir=tmp_path)
    assert r["ok"] is False and "schema" in r["reason"] and "text" in r["reason"], r
    assert not list((tmp_path / "brouillons").glob("*.md")) if (tmp_path / "brouillons").exists() else True


def test_ingest_garde_deja_presente():
    c = _base_sans_text()
    try:
        wa._step_ingest(c, "wj_x", "theme", [])
    except RuntimeError as e:
        assert "schema" in str(e)
    else:
        raise AssertionError("_step_ingest doit refuser un schema incomplet")

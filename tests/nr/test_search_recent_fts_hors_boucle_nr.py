"""NR -- `hub action=search_recent` : rag_fts (jamais LIKE) et lecture HORS de la boucle du hub.

Mesure 13/12 12:19:38 (logs/loop_lag.log, coagulation sev=high) : lag 4812 ms, pile dans
ToolRegistry.handle_search_recent. La requete `text LIKE '%topic%'` passait par idx_domain, qui ne couvre pas le
predicat : SQLite lisait le TEXTE de tous les chunks `mcp_result` (regle d'or 1 : jamais de LIKE primitif sur le RAG)
et le faisait SUR la boucle d'evenements. Base factice au schema de production (rag_fts contenu externe sur v_rag_fts) ;
chaque test observe un comportement, jamais le source.
"""
import asyncio
import sqlite3
import threading
from types import SimpleNamespace

from nokido_agent.app import forge_mcp_registry as reg
from nokido_agent.app.forge_mcp_registry import ToolRegistry

_SCHEMA = """
CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, active INTEGER DEFAULT 1);
CREATE INDEX idx_domain ON rag_chunks(domain);
CREATE VIEW v_rag_fts AS SELECT rowid AS rid, id AS chunk_id, text, source, domain
  FROM rag_chunks WHERE coalesce(active, 1) = 1;
CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED, domain UNINDEXED,
  content='v_rag_fts', content_rowid='rid');
"""


def _base(tmp_path):
    p = tmp_path / "rag.db"
    c = sqlite3.connect(p)
    c.executescript(_SCHEMA)
    c.executemany("INSERT INTO rag_chunks(id, source, text, domain) VALUES(?, ?, ?, ?)", [
        ("a", "mcp_result:AGY:t1", "avis de copilot sur la CI", "mcp_result"),
        ("b", "veille:x", "copilot hors du domaine des resultats", "veille"),
        ("c", "mcp_result:AGY:t2", "rien a voir", "mcp_result"),
    ])
    c.execute("INSERT INTO rag_fts(rag_fts) VALUES('rebuild')")
    c.commit()
    c.close()
    return p


def _soi(db):
    soi = ToolRegistry.__new__(ToolRegistry)
    soi.db_path = db
    return soi


def test_un_sujet_passe_par_rag_fts_sans_aucun_like(tmp_path, monkeypatch):
    db = _base(tmp_path)
    vues = []
    vrai = sqlite3.connect

    def _connect(*a, **kw):
        c = vrai(*a, **kw)
        c.set_trace_callback(vues.append)
        return c

    monkeypatch.setattr(reg.sqlite3, "connect", _connect)
    sortie = asyncio.run(ToolRegistry.handle_search_recent(_soi(db), {"topic": "copilot"}, "OWNER", 0))
    assert "mcp_result:AGY:t1" in sortie, sortie
    assert "veille:x" not in sortie, "le filtre de domaine reste tenu : %s" % sortie
    assert vues and not any(" LIKE " in s.upper() for s in vues), vues
    assert any("RAG_FTS" in s.upper() and "MATCH" in s.upper() for s in vues), vues


def test_sans_sujet_les_plus_recents_du_domaine(tmp_path):
    sortie = asyncio.run(ToolRegistry.handle_search_recent(_soi(_base(tmp_path)), {"limit": 1}, "OWNER", 0))
    assert "mcp_result:AGY:t2" in sortie and "veille:x" not in sortie, sortie


def test_la_lecture_ne_bloque_pas_la_boucle_du_hub(tmp_path):
    """Synchronisation, pas de chronometre (revue Copilot web 13/12 : 10 battements en 600 ms = fragile sous charge
    CI). La lecture lente ATTEND que la boucle ait battu 3 fois ; lecture executee SUR la boucle => la boucle ne peut
    plus battre, l'attente expire et la lecture rend 'bloque'. Deterministe : aucun seuil de temps a tenir."""
    soi = _soi(_base(tmp_path))
    boucle_a_battu = threading.Event()
    soi._search_recent_sync = lambda *_a: "ok" if boucle_a_battu.wait(10) else "bloque"

    async def _scenario():
        async def _pouls():
            for _ in range(3):
                await asyncio.sleep(0)
            boucle_a_battu.set()
        pouls = asyncio.create_task(_pouls())
        r = await ToolRegistry.handle_search_recent(soi, {"topic": "x"}, "OWNER", 0)
        pouls.cancel()
        return r

    assert asyncio.run(_scenario()) == "ok", "boucle figee pendant la lecture : la lecture tourne SUR la boucle du hub"


def test_la_limite_est_bornee(tmp_path):
    vu = {}
    soi = _soi(_base(tmp_path))
    soi._search_recent_sync = lambda topic, limit: vu.setdefault("limit", limit) and "ok"
    asyncio.run(ToolRegistry.handle_search_recent(soi, {"limit": 100000}, "OWNER", 0))
    assert vu["limit"] <= 50, vu

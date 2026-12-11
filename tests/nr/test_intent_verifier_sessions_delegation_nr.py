"""22/11 (roadmap v2 L3-bis) : une session lancee par l'executeur de taches porte des CONSIGNES de delegation dans le
role « user » (tenu par Claude ou le hub, pas par l'owner). Si un tour owner d'une session contient un marqueur de
delegation, AUCUN tour de cette session n'est un enonce owner.
"""
# pylint: disable=wrong-import-position,protected-access,import-error
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_intent_verifier as V  # noqa: E402
from nokido_agent.tools import forge_intent_miner as M  # noqa: E402


def _base_indexee(tmp_path, lignes):
    db = tmp_path / "embeddings.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, created_at INTEGER, "
                "active INTEGER DEFAULT 1)")
    con.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    con.executemany("INSERT INTO rag_chunks (id, source, text, created_at) VALUES (?, ?, ?, ?)", lignes)
    con.commit()
    con.close()
    return db


def test_session_de_delegation_ecartee(tmp_path, monkeypatch):
    db = _base_indexee(tmp_path, [
        ("a1", "conv_codex/a/0", "[user] [LIVRABLE_CONTRAT] {} il faut ajouter le test", 1795380000),
        ("a2", "conv_codex/a/1", "[user] il faut corriger le hub", 1795380100),
        ("b1", "conv_claude_m/b/x",
         "[user] il faut reconstruire l'organisation des roadmaps avec les dependances", 1795390000),
    ])
    monkeypatch.setattr(M, "RAG_DB", str(db))
    V.SESSIONS_DELEGATION = 0
    ens = V._enonces()
    textes = " ".join(str(e.get("texte") or e.get("enonce") or e) for e in ens)
    assert "corriger le hub" not in textes
    assert "ajouter le test" not in textes
    assert len(ens) == 1, ens
    assert V.SESSIONS_DELEGATION == 1

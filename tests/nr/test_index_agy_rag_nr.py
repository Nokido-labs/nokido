"""NR -- l'indexeur RAG AGY : schema reel (USER_EXPLICIT/MODEL/SYSTEM) et echec jamais masque."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
import forge_conv_indexer as ci  # noqa: E402


def _db(tmp_path):
    db = tmp_path / "r.db"
    c = sqlite3.connect(db, isolation_level=None)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, "
              "ingested_at TEXT, created_at TEXT, active INT DEFAULT 1, retraction_status TEXT)")
    # Monde migre (2026-11-18) : rag_fts a contenu externe, tenu par les triggers rag_fts_*.
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import forge_rag_fts_migration as mig
    etat = mig.appliquer(c)
    assert etat.get("ok"), etat
    c.close()
    return db


def _brain(tmp_path):
    logs = tmp_path / "brain" / "u1" / ".system_generated" / "logs"
    logs.mkdir(parents=True)
    rows = [
        {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "created_at": "2026-10-24T10:00:00Z",
         "content": "question sur le routeur de la forge, longue assez"},
        {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "created_at": "2026-10-24T10:00:01Z",
         "content": "reponse detaillee sur le routeur de la forge et son comportement observe en production", "thinking": "SECRETPENSEE"},
    ]
    (logs / "transcript.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return tmp_path / "brain"


def test_agy_indexe_fts_et_roles_normalises(tmp_path, monkeypatch):
    db = _db(tmp_path)
    monkeypatch.setattr(ci, "RAG_DB", db)
    # Isolation (28/11, mesure job_0d3ba99a1900) : sans ces deux patches, index_agy_sessions
    # aspirait les VRAIS slots sandbox/profils_headless/agy_* (1 094 sessions, 16 534 chunks)
    # dont le contenu cite litteralement « [USER_EXPLICIT] » -> faux rouge.
    monkeypatch.setattr(ci, "AGY_SLOTS_ROOT", tmp_path / "slots_vides")
    monkeypatch.setattr(ci, "ROOT", tmp_path / "racine_vide")
    r = ci.index_agy_sessions(brain_dir=_brain(tmp_path))
    assert r["slots"] == [], r
    assert r["ok"] and r["inserted"] >= 1, r
    cx = sqlite3.connect(db)
    txt = " ".join(x[0] for x in cx.execute("SELECT text FROM rag_chunks"))
    assert "[user]" in txt and "[assistant]" in txt, txt
    assert "USER_EXPLICIT" not in txt and "SECRETPENSEE" not in txt
    # source est UNINDEXED depuis la migration : on prouve le lexical par MATCH sur le TEXTE,
    # puis on verifie que la ligne trouvee est bien une source agy.
    trouves = cx.execute("SELECT source FROM rag_fts WHERE rag_fts MATCH 'routeur'").fetchall()
    assert any("agy" in (s or "") for (s,) in trouves), trouves


def test_echec_agy_ne_marque_pas_la_passe_complete(tmp_path, monkeypatch):
    db = _db(tmp_path)
    monkeypatch.setattr(ci, "RAG_DB", db)
    monkeypatch.setattr(ci, "doit_differer", lambda *a, **k: (False, "test"))
    monkeypatch.setattr(ci, "index_gemini_sessions", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(ci, "index_codex_sessions", lambda *a, **k: {"ok": True})
    # Ajoute le 23/11 (ef6a338f9) sans stub ici : lisait la vraie opencode.db de l'owner.
    monkeypatch.setattr(ci, "index_opencode_sessions", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(ci, "index_agy_sessions", lambda *a, **k: {"ok": False, "error": "acces refuse"})
    etat = tmp_path / "etat.json"
    ci.index_incremental(etat, tmp_path / "vide")
    assert "_derniere_complete" not in json.loads(etat.read_text(encoding="utf-8"))

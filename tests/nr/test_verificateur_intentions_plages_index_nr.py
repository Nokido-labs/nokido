"""F1 (21/11) : `forge_intent_verifier._enonces()` lit les conversations par PLAGES de `idx_rag_source`
(plan SEARCH verifie avant execution), exclut les fiches `agy_veille:*` (M12) et retrouve un tour owner
au milieu d'un chunk multi-lignes (M2 : regex sans re.M). Base factice uniquement.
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

_DEMANDE = "Il faut ajouter une lecture indexee du verificateur pour les conversations"
_VEILLE = "Il faut surveiller la fiche de veille numero quarante deux sans jamais l'oublier"


def _base(tmp_path, monkeypatch):
    db = tmp_path / "embeddings.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, created_at INTEGER)")
    con.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    con.executemany("INSERT INTO rag_chunks VALUES (?,?,?,?)", [
        ("a", "conv_claude_m/s1/abc", "[assistant] ok\n[user] 2026-11-21\n" + _DEMANDE + "\n[assistant] fait", 1),
        ("b", "agy_veille:fiche_1.md", "[user] " + _VEILLE, 2),
        ("c", "memory:x", "[user] Il faut ignorer la memoire qui n'est pas une conversation du tout", 3),
    ])
    con.commit()
    con.close()
    monkeypatch.setattr(M, "RAG_DB", str(db))


def test_plan_indexe_accepte_et_tour_en_milieu_de_bloc_retrouve(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    textes = [e["texte"] for e in V._enonces()]
    assert any("lecture indexee" in t for t in textes), textes


def test_fiches_agy_veille_exclues(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    textes = " ".join(e["texte"] for e in V._enonces())
    assert "fiche de veille" not in textes
    assert "memoire" not in textes

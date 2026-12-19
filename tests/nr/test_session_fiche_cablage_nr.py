"""GRC-005 cablage (spec grille cognitive) : l'arete session -> fiche livree par AGY (e809143e7) etait INERTE en
production (fiches_dir=None par defaut, aucun appelant ne le passait). Mesure 15/12 (job_090c86e40b1e) : 1731 fiches
sur 1753 portent originSessionId. Sans fiches_dir, construire lit les dossiers memory/ des projets qu'il indexe."""
import json
from pathlib import Path

from tools import forge_symptom_index


def _projet(racine: Path, nom: str, sid: str) -> Path:
    p = racine / nom
    p.mkdir(parents=True)
    ev = {"type": "assistant", "timestamp": "2026-12-15T10:00:00Z",
          "message": {"content": [{"type": "text", "text": "session minimale"}]}}
    (p / ("%s.jsonl" % sid)).write_text(json.dumps(ev) + "\n", encoding="utf-8")
    return p


def test_sans_fiches_dir_les_memoires_des_projets_sont_lues(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_symptom_index, "construire_rag", lambda *a, **kw: [])
    p = _projet(tmp_path, "C--projet-a", "abcd1234-0000-0000-0000-000000000001")
    (p / "memory").mkdir()
    (p / "memory" / "decision_x.md").write_text(
        "---\nname: x\noriginSessionId: abcd1234-0000-0000-0000-000000000001\n---\nC\n", encoding="utf-8")
    res = forge_symptom_index.construire(tmp_path)
    par_id = {s["session"]: s for s in res["sessions"]}
    assert par_id["abcd1234"]["fiches"] == ["memory:decision_x"]


def test_un_projet_unique_lit_sa_propre_memoire(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_symptom_index, "construire_rag", lambda *a, **kw: [])
    p = _projet(tmp_path, "C--projet-b", "ef567890-0000-0000-0000-000000000002")
    (p / "memory").mkdir()
    (p / "memory" / "feedback_y.md").write_text(
        "---\nname: y\noriginSessionId: ef567890-0000-0000-0000-000000000002\n---\nC\n", encoding="utf-8")
    res = forge_symptom_index.construire(p)
    par_id = {s["session"]: s for s in res["sessions"]}
    assert par_id["ef567890"]["fiches"] == ["memory:feedback_y"]

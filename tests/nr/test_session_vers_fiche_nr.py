import json
from pathlib import Path

from tools import forge_symptom_index


def _ecrire_session(dossier: Path, sid: str, texte: str, repetitions: int = 1) -> Path:
    p = dossier / f"{sid}.jsonl"
    ev = {"type": "assistant", "timestamp": "2026-12-15T10:00:00Z", "message": {"content": [{"type": "text", "text": texte}]}}
    ligne = json.dumps(ev) + "\n"
    p.write_text(ligne * repetitions, encoding="utf-8")
    return p


def test_session_vers_fiche_positif_nr(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_symptom_index, "construire_rag", lambda *a, **kw: [])
    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    fiches_dir = tmp_path / "fiches"
    fiches_dir.mkdir()

    _ecrire_session(sessions_dir, "abcd1234-0000-0000-0000-000000000001", "session minimale")
    (fiches_dir / "project_test_grc005.md").write_text(
        "---\nname: test\noriginSessionId: abcd1234-0000-0000-0000-000000000001\n---\nContenu\n",
        encoding="utf-8",
    )

    res = forge_symptom_index.construire(sessions_dir, fiches_dir=fiches_dir)
    assert res["etat"] == "ok"
    par_id = {s["session"]: s for s in res["sessions"]}
    assert "abcd1234" in par_id
    assert par_id["abcd1234"]["fiches"] == ["memory:project_test_grc005"]


def test_session_sans_fiche_nr(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_symptom_index, "construire_rag", lambda *a, **kw: [])
    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    fiches_dir = tmp_path / "fiches"
    fiches_dir.mkdir()

    _ecrire_session(
        sessions_dir,
        "ef567890-0000-0000-0000-000000000002",
        "forge_symptome_test",
        repetitions=5,
    )

    res = forge_symptom_index.construire(sessions_dir, fiches_dir=fiches_dir)
    assert res["etat"] == "ok"
    par_id = {s["session"]: s for s in res["sessions"]}
    assert "ef567890" in par_id
    assert par_id["ef567890"]["fiches"] == []


def test_fiche_sans_origin_session_id_nr(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_symptom_index, "construire_rag", lambda *a, **kw: [])
    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    fiches_dir = tmp_path / "fiches"
    fiches_dir.mkdir()

    _ecrire_session(
        sessions_dir,
        "11223344-0000-0000-0000-000000000003",
        "forge_symptome_test",
        repetitions=5,
    )
    (fiches_dir / "fiche_orpheline.md").write_text(
        "---\nname: orpheline\n---\nSans originSessionId\n",
        encoding="utf-8",
    )

    res = forge_symptom_index.construire(sessions_dir, fiches_dir=fiches_dir)
    assert res["etat"] == "ok"
    assert len(res["sessions"]) == 1
    assert res["sessions"][0]["session"] == "11223344"
    assert res["sessions"][0]["fiches"] == []

"""NR proprioception lot 4 : rendus delegues preserves SANS collision (hermetique, tmp_path)."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as fte  # noqa: E402

TID = "t_lot4_1"


def _setup(tmp_path, monkeypatch, agent="MAMMOUTH_HEADLESS") -> Path:
    db_path = tmp_path / "tasks.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, "
                 "reaffectations TEXT)")
    conn.execute("INSERT INTO tasks VALUES (?, ?, 'running', 'tache test', NULL)", (TID, agent))
    conn.commit()
    conn.close()
    monkeypatch.setattr(fte, "_db", lambda: sqlite3.connect(db_path))
    monkeypatch.setattr(fte, "_candidat_eligible", lambda a, desc=None: True)
    monkeypatch.setattr(fte, "surface_capable", lambda a, ex: True)
    monkeypatch.setattr(fte, "autoriser_essai_half_open", lambda a: (True, None))
    monkeypatch.setattr(fte, "_repli_gratuit_seul", lambda: False)
    monkeypatch.setattr(fte, "_noter_indisponibilite", lambda *a, **kw: None)
    monkeypatch.setattr(fte, "_vers_moins_chargee", lambda conn, task, desc, vers, vivants: vers)
    monkeypatch.setattr(fte, "_RACINE_DEPOT", tmp_path / "depot")
    return db_path


def _trace(db_path):
    c = sqlite3.connect(db_path)
    try:
        return json.loads(c.execute("SELECT reaffectations FROM tasks WHERE id=?", (TID,)).fetchone()[0])
    finally:
        c.close()


def test_meme_agent_reaffecte_deux_fois_deux_fichiers_distincts(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    p1, c1 = fte._preserver_rendu_delegue(TID, "MAMMOUTH", "premier rendu")
    p2, c2 = fte._preserver_rendu_delegue(TID, "MAMMOUTH", "second rendu")
    assert c1 is None and c2 is None
    assert p1 != p2
    assert p1.endswith(f"{TID}__MAMMOUTH__1.txt") and p2.endswith(f"{TID}__MAMMOUTH__2.txt")
    assert Path(p1).read_text(encoding="utf-8") == "premier rendu"
    assert Path(p2).read_text(encoding="utf-8") == "second rendu"
    assert Path(p1).is_absolute() and Path(p2).is_absolute()
    # un autre agent repart a 1
    p3, _ = fte._preserver_rendu_delegue(TID, "CODEX", "autre")
    assert p3.endswith(f"{TID}__CODEX__1.txt")


def test_reaffecter_porte_rendu_preserve_true_dans_la_trace(tmp_path, monkeypatch):
    db = _setup(tmp_path, monkeypatch)
    vers = fte._reaffecter({"id": TID, "agent": "MAMMOUTH_HEADLESS", "description": "tache test"}, "AUCUN EFFET",
                           ordre=["ANTIGRAVITY_GCP"], rendu="un rendu")
    assert vers == "ANTIGRAVITY_GCP"   # 30/11 : Claude headless jamais en repli (_JAMAIS_EN_REPLI)
    e = _trace(db)[-1]
    assert e["rendu_preserve"] is True
    assert Path(e["rendu_fichier"]).is_absolute() and Path(e["rendu_fichier"]).exists()


def test_echec_ecriture_rendu_preserve_false_avec_cause(tmp_path, monkeypatch):
    db = _setup(tmp_path, monkeypatch)
    def _boom(*a, **kw):
        raise PermissionError("dossier en lecture seule")

    monkeypatch.setattr(Path, "write_text", _boom)
    vers = fte._reaffecter({"id": TID, "agent": "MAMMOUTH_HEADLESS", "description": "tache test"}, "AUCUN EFFET",
                           ordre=["ANTIGRAVITY_GCP"], rendu="un rendu")
    monkeypatch.undo()
    assert vers == "ANTIGRAVITY_GCP"   # jamais bloquant
    e = _trace(db)[-1]
    assert e["rendu_preserve"] is False
    assert "PermissionError" in e["rendu_preserve_cause"]
    assert "rendu_fichier" not in e
    assert not list((tmp_path / "depot").rglob("*.txt"))


def test_rendu_vide_aucun_fichier(tmp_path, monkeypatch):
    db = _setup(tmp_path, monkeypatch)
    for vide in ("", "   \n\t "):
        chemin, cause = fte._preserver_rendu_delegue(TID, "MAMMOUTH", vide)
        assert chemin is None and cause
    fte._reaffecter({"id": TID, "agent": "MAMMOUTH_HEADLESS", "description": "tache test"}, "AUCUN EFFET",
                    ordre=["ANTIGRAVITY_GCP"], rendu="")
    assert _trace(db)[-1]["rendu_preserve"] is False
    assert not list((tmp_path / "depot").rglob("*.txt"))


def test_chemin_absolu_independant_du_cwd(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    for cwd in (tmp_path, tmp_path / "ailleurs"):
        cwd.mkdir(exist_ok=True)
        monkeypatch.chdir(cwd)
        chemin, _ = fte._preserver_rendu_delegue(TID, "MAMMOUTH", "texte")
        assert Path(chemin).is_absolute()
        assert str(Path(chemin).resolve()).startswith(str((tmp_path / "depot").resolve()))
    assert not (tmp_path / "ailleurs" / "sandbox").exists()
    assert not (tmp_path / "sandbox").exists()

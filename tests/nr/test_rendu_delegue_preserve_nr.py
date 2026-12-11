"""NR : preservation du rendu d'un delegue avant reaffectation."""
from __future__ import annotations

import logging
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as fte  # noqa: E402


def _setup_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "tasks.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, reaffectations TEXT)"
    )
    conn.execute(
        "INSERT INTO tasks (id, agent, status, description, reaffectations) VALUES (?, ?, ?, ?, ?)",
        ("t_preserve_1", "MAMMOUTH_HEADLESS", "running", "tache test", None),
    )
    conn.commit()
    conn.close()
    return db_path


def _patch_reaffecter(monkeypatch, db_path: Path):
    monkeypatch.setattr(fte, "_RACINE_DEPOT", db_path.parent)
    monkeypatch.setattr(fte, "_db", lambda: sqlite3.connect(db_path))
    monkeypatch.setattr(fte, "_candidat_eligible", lambda a, desc=None: True)
    monkeypatch.setattr(fte, "surface_capable", lambda a, ex: True)
    monkeypatch.setattr(fte, "autoriser_essai_half_open", lambda a: (True, None))
    monkeypatch.setattr(fte, "_repli_gratuit_seul", lambda: False)
    monkeypatch.setattr(fte, "_noter_indisponibilite", lambda *a, **kw: None)
    monkeypatch.setattr(fte, "_vers_moins_chargee", lambda conn, task, desc, vers, vivants: vers)


def test_rendu_preserve_existe_et_caviarde_jeton(tmp_path, monkeypatch, caplog):
    monkeypatch.chdir(tmp_path)
    db_path = _setup_db(tmp_path)
    _patch_reaffecter(monkeypatch, db_path)

    faux_jeton = "ghp_" + "a1B2c3D4e5" * 4
    detail = f"Debut du rendu\nSecret: {faux_jeton}\nFin du rendu"
    task = {"id": "t_preserve_1", "agent": "MAMMOUTH_HEADLESS", "description": "tache test"}

    with caplog.at_level(logging.WARNING):
        vers = fte._reaffecter(task, "AUCUN EFFET", ordre=["ANTIGRAVITY_GCP"], rendu=detail)

    assert vers == "ANTIGRAVITY_GCP"   # 30/11 : Claude headless jamais en repli (_JAMAIS_EN_REPLI)
    fichier = tmp_path / "sandbox" / "rendus_delegues" / "t_preserve_1__MAMMOUTH_HEADLESS__1.txt"
    assert fichier.exists()
    contenu = fichier.read_text(encoding="utf-8")
    assert "Debut du rendu" in contenu
    assert "Fin du rendu" in contenu
    assert faux_jeton not in contenu
    assert any("REAFFECTEE" in r.message and "rendu preserve :" in r.message for r in caplog.records)


def test_rendu_preserve_borne_50000_caracteres(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db_path = _setup_db(tmp_path)
    _patch_reaffecter(monkeypatch, db_path)

    detail = "DEBUT_" + ("X" * 50_000) + "_FIN"
    task = {"id": "t_preserve_1", "agent": "MAMMOUTH_HEADLESS", "description": "tache test"}

    vers = fte._reaffecter(task, "AUCUN EFFET", ordre=["ANTIGRAVITY_GCP"], rendu=detail)
    assert vers == "ANTIGRAVITY_GCP"

    fichier = tmp_path / "sandbox" / "rendus_delegues" / "t_preserve_1__MAMMOUTH_HEADLESS__1.txt"
    contenu = fichier.read_text(encoding="utf-8")
    assert len(contenu) <= 20_000
    assert contenu.startswith("DEBUT_")
    assert contenu.endswith("_FIN")
    assert "caracteres retires" in contenu


def test_rendu_preserve_echec_ecriture_non_bloquant(tmp_path, monkeypatch, caplog):
    monkeypatch.chdir(tmp_path)
    db_path = _setup_db(tmp_path)
    _patch_reaffecter(monkeypatch, db_path)

    def _boom(*args, **kwargs):
        raise PermissionError("dossier en lecture seule")

    monkeypatch.setattr(Path, "write_text", _boom)
    task = {"id": "t_preserve_1", "agent": "MAMMOUTH_HEADLESS", "description": "tache test"}

    with caplog.at_level(logging.WARNING):
        vers = fte._reaffecter(task, "AUCUN EFFET", ordre=["ANTIGRAVITY_GCP"], rendu="du texte")

    assert vers == "ANTIGRAVITY_GCP"
    assert any("PermissionError" in r.message for r in caplog.records)

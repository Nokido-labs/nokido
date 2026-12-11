"""NR 30/11 (décision owner « Bloquer ce repli ») : le repli AUTOMATIQUE (`_reaffecter`) ne passe JAMAIS une tâche à
CLAUDE_HEADLESS_OAUTH ni à CLAUDE_HEADLESS.

Payé le 30/11 : P1a.1 (job_24340bae), assignée à ANTIGRAVITY_GCP, exécutée par CLAUDE_HEADLESS_OAUTH via le repli du
palier FORT, alors que l'owner réserve cette surface à l'escalade ciblée et exceptionnelle (26/11, 28/11). Une
assignation DIRECTE à ces agents (escalade explicite) ne passe pas par `_reaffecter` et reste possible.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as T  # noqa: E402

CLAUDES = ["CLAUDE_HEADLESS_OAUTH", "CLAUDE_HEADLESS"]


def _base(tmp_path, monkeypatch, desc, agent="ANTIGRAVITY_GCP"):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, result TEXT, "
              "updated_at TEXT, reaffectations TEXT, classe TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t1', ?, 'running', ?, NULL, NULL, NULL, NULL)", (agent, desc))
    c.commit(); c.close()
    monkeypatch.setattr(T, "_db", lambda: sqlite3.connect(db))
    monkeypatch.setattr(T, "_noter_indisponibilite", lambda *a, **k: None)
    monkeypatch.setattr(T, "marquer_surface_indisponible", lambda *a, **k: None)
    monkeypatch.setattr(T, "_candidat_eligible", lambda a, d=None, t=None: True)
    monkeypatch.setattr(T, "autoriser_essai_half_open", lambda a: (True, ""))
    monkeypatch.setattr(T, "_vers_moins_chargee", lambda conn, task, d, vers, vivants: vers)
    monkeypatch.setattr(T, "_preserver_rendu_delegue", lambda *a, **k: (None, "test"))
    monkeypatch.setattr(T, "_repli_gratuit_seul", lambda: False)
    return db


def _agent(db):
    c = sqlite3.connect(db)
    r = c.execute("SELECT agent, status FROM tasks WHERE id='t1'").fetchone()
    c.close()
    return r


def test_repli_saute_claude_vers_la_surface_suivante(tmp_path, monkeypatch):
    desc = "consigne:X.md@abc — taille: M"
    db = _base(tmp_path, monkeypatch, desc)
    task = {"id": "t1", "agent": "ANTIGRAVITY_GCP", "description": desc}
    assert T._reaffecter(task, "print_timeout", ordre=CLAUDES + ["ANTIGRAVITY"]) == "ANTIGRAVITY"
    assert _agent(db)[0] == "ANTIGRAVITY"


def test_palier_fort_sans_autre_surface_reste_chez_son_agent(tmp_path, monkeypatch):
    desc = "consigne:X.md@abc — taille: L\nCAPACITE_MINIMALE FORT"
    db = _base(tmp_path, monkeypatch, desc)
    task = {"id": "t1", "agent": "ANTIGRAVITY_GCP", "description": desc}
    assert T._reaffecter(task, "print_timeout", ordre=CLAUDES + ["ANTIGRAVITY_GCP"]) is None
    assert _agent(db) == ("ANTIGRAVITY_GCP", "running")

# -*- coding: utf-8 -*-
"""NR 15/11 : (a) une cible inscrite indisponible au registre n'est jamais choisie par la reaffectation ;
(b) un rapport livre qui cite des chemins .py inexistants au commit livre -> RAPPORT_INVENTE (pas done)."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


def _git(d, *a):
    return subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=60, check=True).stdout.strip()


@pytest.fixture
def base(monkeypatch):
    rep = Path(tempfile.mkdtemp())
    chemin = rep / "tasks.db"
    c = sqlite3.connect(chemin)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT, result TEXT,"
              " updated_at TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t1', 'x', 'CODEX', 'pending', NULL, NULL)")
    c.commit()
    c.close()
    reg = rep / "indispo.json"
    monkeypatch.setattr(T, "_FICHIER_INDISPO", reg)
    T.reinitialiser_surfaces_indisponibles()
    monkeypatch.setattr(T, "_db", lambda: sqlite3.connect(chemin))
    monkeypatch.setattr(T, "_lire_registre", lambda: {"agents": {}})
    monkeypatch.setattr(T, "_executeur_bat", lambda agent, **k: agent in ("MISTRAL", "WORKER_CODE"))
    monkeypatch.setattr(T, "_harness_vivant", lambda *a, **k: (True, "ok"))
    return chemin, reg


def _statut(chemin):
    c = sqlite3.connect(chemin)
    return c.execute("SELECT agent, status FROM tasks WHERE id='t1'").fetchone()


def test_cible_indisponible_jamais_choisie(base):
    chemin, reg = base
    reg.write_text(json.dumps({"MISTRAL": {"marque": time.time(), "motif": "FABRICATION",
                                           "jusqu_a": time.time() + 86400}}), encoding="utf-8")
    assert T._reaffecter({"id": "t1", "agent": "CODEX"}, "quota") == "WORKER_CODE"


def test_aucune_cible_fiable_laisse_pending(base):
    chemin, reg = base
    fut = time.time() + 86400
    reg.write_text(json.dumps({n: {"marque": time.time(), "motif": "FABRICATION", "jusqu_a": fut}
                               for n in ("MISTRAL", "WORKER_CODE")}), encoding="utf-8")
    assert T._reaffecter({"id": "t1", "agent": "CODEX"}, "quota") is None
    assert _statut(chemin) == ("CODEX", "pending")


def _depot(rapport: str):
    d = Path(tempfile.mkdtemp())
    _git(d, "init", "-q")
    (d / "app").mkdir()
    (d / "app" / "reel.py").write_text("x = 1\n", encoding="utf-8")
    (d / "README").write_text("r", encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "init")
    avant = _git(d, "rev-parse", "HEAD")
    (d / "docs" / "rapports").mkdir(parents=True)
    (d / "docs" / "rapports" / "r.md").write_text(rapport, encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "rapport")
    return str(d), avant


def test_rapport_aux_chemins_inexistants_est_invente():
    d, avant = _depot("Violations dans app/main.py:12, app/utils.py:3, app/service.py et app/reel.py\n")
    m = T._rapport_invente(d, (avant, 0))
    assert m and "RAPPORT_INVENTE" in m
    assert "app/main.py" in m and "app/utils.py" in m and "app/service.py" in m


def test_rapport_aux_chemins_reels_inchange():
    d, avant = _depot("Voir app/reel.py:1 : rien a signaler.\n")
    assert T._rapport_invente(d, (avant, 0)) is None


def test_verdict_juge_rapport_invente_pas_done():
    d, avant = _depot("app/main.py:1 app/utils.py:2 infra/x.py:3\n")
    ok, effet, _ = T._juger_livraison(True, "OK_DONE", d, (avant, 0))
    assert not ok and "RAPPORT_INVENTE" in effet
    assert T.verdict_automatique(ok, effet, "OK_DONE", None) == "REJETEE"

"""NR proprioception lot 3 : `decider_integration` récompense l'exécutant OBSERVÉ du job, l'écart est consigné."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_motivation as M  # noqa: E402


def _base(tmp_path, observe):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, job_id TEXT, executant_observe TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t1','CODEX','job_dec_1',?)", (observe,))
    c.commit()
    c.close()
    return db


def _decider(tmp_path, monkeypatch, observe, repondeur="CODEX"):
    monkeypatch.setenv("NOKIDO_MOTIVATION_SANS_CORPS", "1")
    monkeypatch.setattr(M, "RESULTATS", tmp_path / "res.jsonl")
    monkeypatch.setattr(M, "_TASKS_DB", _base(tmp_path, observe), raising=False)
    M.decider_integration("job_dec_1", repondeur, "INTEGREE", sha="abc")
    return json.loads((tmp_path / "res.jsonl").read_text(encoding="utf-8").splitlines()[-1])


def test_assignee_codex_executee_oauth_recompense_oauth_et_ecart_consigne(tmp_path, monkeypatch):
    obs = json.dumps({"surface": "CLAUDE_HEADLESS_OAUTH", "pid": 1, "quand": "t"})
    ligne = _decider(tmp_path, monkeypatch, obs)
    assert ligne["repondeur"] == "CLAUDE_HEADLESS_OAUTH"
    assert ligne["repondeur_declare"] == "CODEX"
    assert ligne["executant_observe"] == "CLAUDE_HEADLESS_OAUTH"


def test_sans_observation_comportement_actuel_et_inconnu(tmp_path, monkeypatch):
    ligne = _decider(tmp_path, monkeypatch, None)
    assert ligne["repondeur"] == "CODEX"
    assert ligne["executant_observe"] == "INCONNU"


def test_accord_ne_consigne_pas_d_ecart(tmp_path, monkeypatch):
    obs = json.dumps({"surface": "CODEX"})
    ligne = _decider(tmp_path, monkeypatch, obs)
    assert ligne["repondeur"] == "CODEX" and "repondeur_declare" not in ligne

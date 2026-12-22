"""NR -- le repartiteur exclut un executeur defaillant (>= 2 echecs sans livrable < 60 min,
executeur en flap, ou agent deja quitte) et s'abstient si l'info est illisible."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(60)
RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))
ORDRE = ("MISTRAL", "OPENCODE_GLM")


def _charger_module(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("repartiteur_defaillant_nr", RACINE / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(str(db))
    c.execute(
        "CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, "
        "classe TEXT, result TEXT, updated_at TEXT, reaffectations TEXT)"
    )
    c.execute(
        "INSERT INTO tasks VALUES ('t_new','OPENCODE_GPTOSS','running','modifier tools/foo.py','M:ecrit',NULL,NULL,NULL)"
    )
    c.commit()
    c.close()
    monkeypatch.setenv("LAFORGE_OPENCODE_COUPE_CIRCUIT_FILE", str(tmp_path / "coupe_circuit.json"))
    monkeypatch.setattr(m, "executeur_en_repos", lambda *a, **k: None)
    monkeypatch.setattr(m, "TASKS_DB", db)
    monkeypatch.setattr(m, "_executeur_bat", lambda a, max_age_s=None: True)
    monkeypatch.setattr(m, "_executeur_suspendu", lambda a: None)
    monkeypatch.setattr(m, "_harness_vivant", lambda: (True, "ok"))
    monkeypatch.setattr(m, "surface_est_indisponible", lambda a: None)
    monkeypatch.setattr(m, "lire_pouls_boucle", lambda a, maintenant=None: ("BAT", {"reclamation": "ok"}))
    return m, db


def _agent(db):
    return sqlite3.connect(str(db)).execute("SELECT agent FROM tasks WHERE id='t_new'").fetchone()[0]


def test_positif_agent_sain_choisi(monkeypatch, tmp_path):
    m, db = _charger_module(monkeypatch, tmp_path)
    task = {"id": "t_new", "agent": "OPENCODE_GPTOSS", "description": "modifier tools/foo.py"}
    assert m._reaffecter(task, "panne", ordre=ORDRE) == "MISTRAL"
    assert _agent(db) == "MISTRAL"


def test_negatif_agent_deux_echecs_sans_livrable_exclu(monkeypatch, tmp_path):
    m, db = _charger_module(monkeypatch, tmp_path)
    maintenant = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 300))
    c = sqlite3.connect(str(db))
    for i in range(2):
        c.execute(
            "INSERT INTO tasks VALUES (?, 'MISTRAL', 'failed', 'autre tache', 'M:ecrit', 'ERR_INTERNAL aucun changement', ?, NULL)",
            (f"f{i}", maintenant),
        )
    c.commit()
    c.close()
    task = {"id": "t_new", "agent": "OPENCODE_GPTOSS", "description": "modifier tools/foo.py"}
    assert m._reaffecter(task, "panne", ordre=ORDRE) == "OPENCODE_GLM"
    assert _agent(db) == "OPENCODE_GLM"


def test_negatif_executeur_en_flap_exclu(monkeypatch, tmp_path):
    m, db = _charger_module(monkeypatch, tmp_path)
    flap_file = tmp_path / "flap.json"
    flap_file.write_text(json.dumps({"MISTRAL": True}), encoding="utf-8")
    monkeypatch.setenv("LAFORGE_FLAP_FILE", str(flap_file))
    task = {"id": "t_new", "agent": "OPENCODE_GPTOSS", "description": "modifier tools/foo.py"}
    assert m._reaffecter(task, "panne", ordre=ORDRE) == "OPENCODE_GLM"
    assert _agent(db) == "OPENCODE_GLM"


def test_negatif_agent_deja_quitte_exclu(monkeypatch, tmp_path):
    m, db = _charger_module(monkeypatch, tmp_path)
    trace = [{"de": "MISTRAL", "vers": "OPENCODE_GPTOSS", "motif": "echec", "quand": "2026-12-15T20:00:00"}]
    c = sqlite3.connect(str(db))
    c.execute("UPDATE tasks SET reaffectations=? WHERE id='t_new'", (json.dumps(trace),))
    c.commit()
    c.close()
    task = {"id": "t_new", "agent": "OPENCODE_GPTOSS", "description": "modifier tools/foo.py"}
    assert m._reaffecter(task, "panne", ordre=ORDRE) == "OPENCODE_GLM"
    assert _agent(db) == "OPENCODE_GLM"


def test_negatif_illisible_pas_de_reaffectation(monkeypatch, tmp_path):
    m, db = _charger_module(monkeypatch, tmp_path)
    flap_file = tmp_path / "flap.json"
    flap_file.write_text("{json_corrompu", encoding="utf-8")
    monkeypatch.setenv("LAFORGE_FLAP_FILE", str(flap_file))
    task = {"id": "t_new", "agent": "OPENCODE_GPTOSS", "description": "modifier tools/foo.py"}
    assert m._reaffecter(task, "panne", ordre=ORDRE) is None
    assert _agent(db) == "OPENCODE_GPTOSS"

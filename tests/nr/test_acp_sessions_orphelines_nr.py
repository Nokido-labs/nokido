# -*- coding: utf-8 -*-
"""NR 08/12 (owner : « /acp y a plein de travail pas traite ! ») : /acp affichait 8 sessions
« NON FERMEE » alors que le worker ACP ne battait plus depuis le 30/11 et que le routeur
repondait « session inconnue » a `acp op=fermer`. Le journal seul ne prouve pas qu'une
session vit : sans session VIVANTE au pouls du worker, elle est ORPHELINE ; pouls
illisible = ILLISIBLE (jamais range du cote vivant ni du cote mort).
"""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.web_hub import acp_views


@pytest.fixture
def client(tmp_path, monkeypatch):
    logs = tmp_path / "logs"
    logs.mkdir()
    monkeypatch.setattr(acp_views, "LOG_DIR", logs)
    monkeypatch.setattr(acp_views, "TASKS_DB", tmp_path / "absente.db")
    with open(logs / "s1.jsonl", "w", encoding="utf-8") as f:
        f.write(json.dumps({"ts": 1.0, "session": "s1", "agent": "claude", "kind": "ouverte", "payload": {}}) + "\n")
    with open(logs / "s2.jsonl", "w", encoding="utf-8") as f:
        for k in ("ouverte", "fermee"):
            f.write(json.dumps({"ts": 1.0, "session": "s2", "agent": "claude", "kind": k, "payload": {}}) + "\n")
    app = FastAPI()
    app.include_router(acp_views.router)

    def _etats(pouls):
        monkeypatch.setattr(acp_views, "_pouls_worker", lambda: pouls)
        r = TestClient(app).get("/api/acp/sessions")
        return {s["session"]: s["etat"] for s in r.json()["sessions"] if s.get("acp")}

    return _etats


def test_worker_muet_session_orpheline(client):
    e = client({"lisible": True, "vivant": False, "sessions": 0})
    assert e == {"s1": "ORPHELINE", "s2": "FERMEE"}


def test_worker_vivant_sans_session_orpheline(client):
    assert client({"lisible": True, "vivant": True, "sessions": 0})["s1"] == "ORPHELINE"


def test_worker_vivant_avec_sessions_non_fermee(client):
    assert client({"lisible": True, "vivant": True, "sessions": 2})["s1"] == "NON FERMEE"


def test_pouls_illisible_jamais_tranche(client):
    assert client({"lisible": False, "raison": "pouls absent"})["s1"] == "ILLISIBLE"

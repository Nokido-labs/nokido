# -*- coding: utf-8 -*-
"""NR J (23/11) : /rbac affiche TOUS les agents de config/agent_identities.json.

Mesure owner : « /rbac : participants manquants ». La page ne lisait que `forge_entities`
(base) ; une identite du registre sans ligne en base (ex. OAUTH_NKC_*, AGY_DAEMON) n'y figurait
pas. Contrat : `GET /api/rbac/entities` rend la base FUSIONNEE avec le registre ; chaque cle du
registre apparait, avec ring / surface / canal / acteur ; une entite absente de la base est
marquee `en_base: false` (jamais inventee en base, jamais masquee).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

REGISTRE = ROOT / "config" / "agent_identities.json"


def _cles_registre() -> list[str]:
    return list(json.loads(REGISTRE.read_text(encoding="utf-8"))["agents"].keys())


@pytest.fixture()
def client(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.web_hub import rbac_views

    class _FM:  # base vide : tout vient du registre
        @staticmethod
        def list_mappings():
            return [
                {
                    "entity_id": "CLAUDE",
                    "entity_type": "agent",
                    "ring_level": 1,
                    "is_active": True,
                    "os_account": {"zone": "trusted", "os_user": "u", "os_group": "g"},
                }
            ]

    monkeypatch.setattr(rbac_views, "_mod", lambda: _FM)
    app = FastAPI()
    app.include_router(rbac_views.router)
    return TestClient(app)


def test_tout_agent_du_registre_apparait(client):
    r = client.get("/api/rbac/entities")
    assert r.status_code == 200
    ids = {e["entity_id"].upper() for e in r.json()["entities"]}
    manquants = [k for k in _cles_registre() if k.upper() not in ids]
    assert not manquants, f"agents du registre absents de /rbac : {manquants}"


def test_entite_du_registre_sans_base_est_marquee_et_decrite(client):
    ents = {e["entity_id"].upper(): e for e in client.get("/api/rbac/entities").json()["entities"]}
    e = ents["AGY_DAEMON"]
    assert e["en_base"] is False
    assert e["ring_level"] == 1
    assert e["surface"] == "autonomous"
    assert e["channel"] == "GEMINI_OAUTH"
    assert ents["CLAUDE"]["en_base"] is True  # pas de doublon pour ce qui est en base
    assert sum(1 for k in ents if k == "CLAUDE") == 1


def test_page_affiche_surface_et_marque_registre(client):
    html = client.get("/rbac").text
    assert "en_base" in html and "surface" in html

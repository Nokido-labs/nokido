"""Tests NR : portail unique, menu commun et adresses canoniques (N1)."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.testclient import TestClient

from app.web_hub.nav_commune import (
    NavCommuneMiddleware,
    clear_navigation_cache,
    get_alias_map,
    load_navigation,
    render_nav_tiles,
)


def _nav_path() -> Path:
    return Path(__file__).resolve().parents[2] / "config" / "ui_navigation.json"


def test_ui_navigation_canoniques_et_libelles_uniques() -> None:
    clear_navigation_cache()
    data = json.loads(_nav_path().read_text(encoding="utf-8"))
    canonicals: list[str] = []
    labels: list[str] = []
    for rubrique in data["rubriques"]:
        for entry in rubrique["entries"]:
            canonicals.append(entry["canonical"])
            labels.append(entry["label"])

    assert len(canonicals) == len(set(canonicals)), "Adresses canoniques en double"
    assert len(labels) == len(set(labels)), "Libellés en double"
    assert "/graph/" in canonicals
    assert "http://127.0.0.1:7420" not in canonicals


def test_tuiles_accueil_sans_doublon() -> None:
    clear_navigation_cache()
    tiles_html = render_nav_tiles()
    data = load_navigation()
    total_entries = sum(len(r["entries"]) for r in data["rubriques"])
    assert tiles_html.count('class="lf-module"') == total_entries


def test_middleware_injecte_menu_html_pas_json_et_redirige_alias_308() -> None:
    clear_navigation_cache()
    app = FastAPI()
    app.add_middleware(NavCommuneMiddleware)

    @app.get("/rag")
    def page_rag():
        return HTMLResponse("<html><head></head><body><h1>RAG</h1></body></html>")

    @app.get("/api/ping")
    def api_ping():
        return JSONResponse({"ok": True})

    client = TestClient(app)

    # 1. HTML reçoit le menu commun et les assets, avec "Verrouiller" une seule fois
    r_html = client.get("/rag")
    assert r_html.status_code == 200
    assert 'id="nokido-nav-aside"' in r_html.text
    assert "/static/nokido_nav.css" in r_html.text
    assert "/static/nokido_nav.js" in r_html.text
    assert r_html.text.count("Verrouiller") == 1

    # 2. JSON n'est pas modifié par le middleware
    r_json = client.get("/api/ping")
    assert r_json.status_code == 200
    assert r_json.json() == {"ok": True}
    assert "nokido-nav-aside" not in r_json.text

    # 3. Alias redirige en 308 vers la canonique
    alias_map = get_alias_map()
    assert alias_map["/llm-dashboard"] == "/providers"
    r_alias = client.get("/llm-dashboard", follow_redirects=False)
    assert r_alias.status_code == 308
    assert r_alias.headers["location"] == "/providers"

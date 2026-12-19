# -*- coding: utf-8 -*-
"""NR section G (consigne ui_lot_owner_20261123_soir) : les vues de `/hub` EXECUTEES dans Chromium.

Retours owner du 23/11 ~21 h 40, mesures sur `app/web_hub/hub_shell_html.py` avant correctif :
  - `?view=persona` : tableau « Directive / Provenance / Anneau » ou « Anneau » valait
    `verified`/`unverified` et « Provenance » toujours `owner` -- ni source, ni date, ni revocation ;
  - `?view=cap`, `?view=federation`, `?view=maison` : scaffolds « Phase 5 » sans aucune lecture ;
  - `?view=souverainete` : un curseur `localStorage` (68 % par defaut) presente comme une mesure.

Ce NR sert la VRAIE app FastAPI (CSP, auth, routers) sur un port ephemere, ouvre chaque vue
dans Chromium headless et exige : 0 erreur console, et la donnee MESUREE visible (fixtures
deposees dans des fichiers temporaires qui remplacent les sources reelles du module de vues).
Les deux API de la flotte edge (`/api/edge/*`, celles que lit `/maison`) sont servies par
`page.route` : aucun appareil reel n'est sonde.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"C:/nokido/ms-playwright")
os.environ.setdefault("LAFORGE_JTI_PERSIST", "0")

SECRET = "SECRET-NE-DOIT-PAS-SORTIR-123"  # gitleaks:allow


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def sources(tmp_path, monkeypatch):
    """Sources reelles du module de vues remplacees par des fichiers temporaires."""
    from app.web_hub import hub_vues

    maintenant = int(time.time())
    persona = tmp_path / "persona_directives.json"
    persona.write_text(json.dumps({
        "genere_ts": maintenant - 120, "n_transcripts": 42, "n_directives": 2, "n_illisibles": 0,
        "n_ecartes_forme": 1,
        "directives": [
            {"texte": "Ne jamais redemarrer le hub sans mon accord", "date": "2026-11-20",
             "recidive": True, "consignee": True},
            {"texte": "Toujours citer la source fichier:ligne", "date": "2026-11-21",
             "recidive": False, "consignee": False},
        ],
    }), encoding="utf-8")
    roadmap = tmp_path / "roadmap_state.json"
    roadmap.write_text(json.dumps({
        "generated_ts": maintenant - 60, "generated_by": "forge_ssot_maintainer.refresh_state",
        "current_milestone": "Souverainete locale mesuree", "next_milestone": "Federation des pairs",
        "next_items": ["Brancher le navigateur RAG"], "blockers": ["Embedder :8099 intermittent"],
        "roadmap": {"P0": ["Clore les alertes retablies"], "P1": [], "P2": ["Playground UI"]},
        "roadmap_statuts": {"OUVERT": 3, "CLOS": 5},
    }), encoding="utf-8")
    registre = tmp_path / "agent_identities.json"
    registre.write_text(json.dumps({"agents": {
        "CLAUDE": {"ring": 1, "actor": "CLAUDE", "channel": "HTTP_CLAUDE", "kind": "cli_agent",
                   "surface": "interactive", "machine": "local"},
        "COPILOT": {"ring": 3, "actor": "COPILOT", "channel": "HTTP_DIRECT", "kind": "cli_agent",
                    "surface": "interactive", "machine": "local"},
    }}), encoding="utf-8")
    federation = tmp_path / "mcp_federation.json"
    federation.write_text(json.dumps({"servers": {
        "docker_mcp": {"transport": "stdio", "command": "docker", "args": ["mcp", "gateway"],
                       "env": {"TOKEN": SECRET}},
        "video_gen": {"transport": "http", "url": "http://127.0.0.1:9000/mcp?key=" + SECRET,
                      "headers": {"Authorization": "Bearer " + SECRET}},
    }}), encoding="utf-8")
    monkeypatch.setattr(hub_vues, "PERSONA_ART", persona)
    monkeypatch.setattr(hub_vues, "ROADMAP_STATE", roadmap)
    monkeypatch.setattr(hub_vues, "REGISTRE_IDENTITES", registre)
    monkeypatch.setattr(hub_vues, "FEDERATION_CONFIG", federation)

    import nokido_agent.app.forge_network_logger as nl
    monkeypatch.setattr(nl, "net_history", lambda n=100, **k: [
        {"ts": 1.0, "channel": "INTERNAL", "provider": "ollama", "model": "qwen", "latency_ms": 40,
         "status": "OK"},
        {"ts": 2.0, "channel": "CLOUD", "provider": "anthropic", "model": "opus", "latency_ms": 900,
         "status": "ERR:Timeout"},
    ])
    return tmp_path


# --------------------------------------------------------------------- contrats serveur (sans navigateur)
def test_source_absente_dit_tiret_et_raison(tmp_path, monkeypatch):
    from app.web_hub import hub_vues

    monkeypatch.setattr(hub_vues, "PERSONA_ART", tmp_path / "absent.json")
    monkeypatch.setattr(hub_vues, "ROADMAP_STATE", tmp_path / "absent2.json")
    p = hub_vues.etat_persona()
    c = hub_vues.etat_cap()
    assert p["etat"] == "absent" and p["items"] == [] and p["raison"], p
    assert c["etat"] == "absent" and c["raison"], c
    assert c["horizon"] == "—", c


def test_federation_ne_sort_aucun_secret(sources):
    from app.web_hub import hub_vues

    brut = json.dumps(hub_vues.etat_federation(), ensure_ascii=False)
    assert SECRET not in brut, brut
    assert "docker_mcp" in brut and "COPILOT" in brut


def test_souverainete_mesuree_depuis_le_journal(sources):
    from app.web_hub import hub_vues

    s = hub_vues.etat_souverainete()
    assert s["etat"] == "ok", s
    assert s["local_pct"] == 50 and s["n_appels"] == 2, s
    noms = {p["provider"] for p in s["providers"]}
    assert {"ollama", "anthropic"} <= noms, s


# --------------------------------------------------------------------- execution reelle
@pytest.fixture()
def portail(monkeypatch, sources):
    uvicorn = pytest.importorskip("uvicorn")
    from app.web_hub import app as web_app
    from app.web_hub import auth as wa
    from app.web_hub import service_intention as si

    cfg = wa.AuthConfig(enabled=True, admin_token="g7" * 20, jwt_secret=b"g-hub-vues" * 4,  # gitleaks:allow
                        jwt_ttl_s=600, fail_closed=False)
    monkeypatch.setattr(web_app, "AUTH_CFG", cfg)
    monkeypatch.setattr(si, "list_services_status", lambda *a, **k: [])
    jeton = wa.issue_token(cfg, subject="nr-g")

    port = _port_libre()
    serveur = uvicorn.Server(uvicorn.Config(web_app.app, host="127.0.0.1", port=port,
                                            log_level="warning", lifespan="off"))
    fil = threading.Thread(target=serveur.run, daemon=True)
    fil.start()
    limite = time.monotonic() + 20
    while not serveur.started and time.monotonic() < limite:
        time.sleep(0.05)
    assert serveur.started, "uvicorn n'a pas demarre en 20 s"
    try:
        yield f"http://127.0.0.1:{port}", jeton, wa._COOKIE_NAME
    finally:
        serveur.should_exit = True
        fil.join(timeout=10)


def _lancer_chromium(pw):
    refus = []
    for canal in (None, "chrome", "msedge"):
        try:
            return pw.chromium.launch(headless=True, channel=canal, timeout=25000)
        except Exception as e:  # noqa: BLE001
            refus.append("%s: %s: %s" % (canal or "bundled", type(e).__name__, str(e)[:160]))
    pytest.fail("aucun Chromium lancable -- " + " | ".join(refus))


_FLOTTE = [
    {"id": "tab1", "name": "Tablette salon", "type": "tablet", "os": "Android 14", "status": "online",
     "battery": 81, "cpu": 12, "ram": 40, "temp": 31, "last_seen": time.time() - 30},
    {"id": "pi1", "name": "Pi cuisine", "type": "sbc", "os": "Debian", "status": "offline",
     "battery": None, "cpu": None, "ram": None, "temp": None, "last_seen": time.time() - 7200},
]
_STATS = {"total": 2, "online": 1, "offline": 1, "avg_battery": 81, "avg_cpu": 12, "avg_ram": 40}

# vue -> (selecteur de la section, textes qui DOIVENT y etre visibles)
_ATTENDUS = {
    "persona": ('[data-testid="view-persona"]', [
        "Ne jamais redemarrer le hub sans mon accord", "2026-11-20", "transcript",
        "consignée", "récidive", "Révocation", "42 transcripts"]),
    "cap": ('[data-testid="view-cap"]', [
        "Souverainete locale mesuree", "Federation des pairs", "Embedder :8099 intermittent",
        "Clore les alertes retablies", "Brancher le navigateur RAG", "forge_ssot_maintainer"]),
    "federation": ('[data-testid="view-federation"]', [
        "COPILOT", "HTTP_DIRECT", "docker_mcp", "stdio", "video_gen", "127.0.0.1:9000"]),
    "maison": ('[data-testid="view-maison"]', [
        "Tablette salon", "Android 14", "Pi cuisine", "offline", "81%"]),
    "souverainete": ('[data-testid="view-souverainete"]', [
        "50%", "anthropic", "ollama", "COPILOT", "exposé"]),
}


def test_vues_hub_vivantes_dans_chromium(portail):
    sync_api = pytest.importorskip("playwright.sync_api")
    base, jeton, cookie = portail
    erreurs: list[str] = []

    with sync_api.sync_playwright() as pw:
        nav = _lancer_chromium(pw)
        try:
            ctx = nav.new_context()
            ctx.add_cookies([{"name": cookie, "value": jeton, "url": base}])
            page = ctx.new_page()
            page.on("console", lambda m: erreurs.append("console: " + m.text) if (
                m.type == "error" or (m.type == "warning" and "Alpine" in m.text)) else None)
            page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))
            page.route("**/api/vitals", lambda r: r.fulfill(
                status=200, content_type="application/json", body='{"cpu":{"value":0.25},"age_s":3}'))
            page.route("**/api/edge/fleet", lambda r: r.fulfill(
                status=200, content_type="application/json", body=json.dumps(_FLOTTE)))
            page.route("**/api/edge/stats", lambda r: r.fulfill(
                status=200, content_type="application/json", body=json.dumps(_STATS)))

            for vue, (sel, textes) in _ATTENDUS.items():
                rep = page.goto(f"{base}/hub?view={vue}", wait_until="load")
                assert rep is not None and rep.status == 200, (vue, rep and rep.status)
                section = page.locator(sel)
                try:
                    section.wait_for(state="visible", timeout=8000)
                    page.wait_for_function(
                        """([sel, t]) => { const e = document.querySelector(sel);
                               return !!e && e.innerText.includes(t); }""",
                        arg=[sel, textes[0]], timeout=8000)
                except sync_api.TimeoutError:
                    pytest.fail(f"vue {vue} : '{textes[0]}' absent apres 8 s ; erreurs : "
                                + " | ".join(erreurs[:5]))
                contenu = section.inner_text()
                # innerText applique le `text-transform` des en-tetes de tableau : comparaison sans casse.
                manquants = [t for t in textes if t.casefold() not in contenu.casefold()]
                assert not manquants, f"vue {vue} : manquent {manquants}\n---\n{contenu[:1500]}"
                assert "Phase 5" not in contenu, f"vue {vue} encore en scaffold"
                assert SECRET not in page.content(), f"vue {vue} : secret rendu"
            page.wait_for_timeout(200)
        finally:
            nav.close()

    assert not erreurs, f"{len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])

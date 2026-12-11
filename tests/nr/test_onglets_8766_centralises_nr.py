# -*- coding: utf-8 -*-
"""NR lot M (consigne ui_lot_m_onglets_8766_20261123) : les onglets de :8766/forge/network centralises sur :7400.

Owner 23/11 ~22 h : « tous les onglets encore presents ici http://127.0.0.1:8766/forge/network ne sont pas
centralises sur 7400 ou ne fonctionnent pas bien ».

Inventaire MESURE avant correctif (tools/nokido_hub.py, NETWORK_HTML, fonction JS `st(...)`) :
  Network      timeline SSE /api/network/stream + /api/network/history   -> sert, mais seulement sur :8766
  Conversations lien direct :7400/postal (lot N2)                         -> deja centralise
  Dialogue LLM `ask` POSTe a /mcp SANS porteur                             -> 401 -> MORT (« MCP reserve »)
  Organisme    /api/network/organism + /api/network/mood                 -> sert, seulement sur :8766
  Flux         agrege les evenements de la page                          -> sert, seulement sur :8766
  Doc Organes  /api/organs (census) + carte curee en dur                 -> sert, seulement sur :8766
  Audit Log    /api/network/history                                      -> sert, seulement sur :8766
  Settings     /health, /api/mcp/servers, POST /api/mcp/flags            -> TECHNIQUE (propre au hub)

Ce NR exige :
  1. chaque onglet :8766 qui sert l'humain est un LIEN (plus de `st(...)`) ; seul Settings reste local ;
  2. un lien relatif du hub repond 308 vers http://127.0.0.1:7400/<page> ;
  3. chaque page cible est une canonique de config/ui_navigation.json ;
  4. dans Chromium, sur la VRAIE app :7400 (port ephemere), chaque page repond 200, 0 erreur console,
     et montre la donnee reelle relayee depuis les routes API du hub -- ou « — » + raison si le hub est muet ;
  5. la page :8766 elle-meme se charge dans Chromium sans erreur console, Settings visible.
"""
from __future__ import annotations

import ast
import asyncio
import json
import os
import re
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

PORTAIL = "http://127.0.0.1:7400"
TECHNIQUES = {"Settings"}
MARQUEUR = "agent-temoin-lot-m"


# --------------------------------------------------------------------------------------- page :8766
def _network_html() -> str:
    arbre = ast.parse((ROOT / "tools" / "nokido_hub.py").read_text(encoding="utf-8"))
    for n in arbre.body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "NETWORK_HTML":
            return n.value.value
    raise AssertionError("NETWORK_HTML introuvable dans tools/nokido_hub.py")


def _onglets() -> list[dict]:
    html = _network_html()
    nav = re.search(r"<nav>(.*?)</nav>", html, re.S)
    assert nav, "bloc <nav> des onglets introuvable"
    out = []
    for m in re.finditer(r"<(a|div)\b([^>]*)>(.*?)</\1>", nav.group(1), re.S):
        attrs, corps = m.group(2), m.group(3)
        libelle = re.sub(r"<[^>]+>", "", re.sub(r'<span class="tab-icon">.*?</span>', "", corps)).strip()
        href = re.search(r'href="([^"]+)"', attrs)
        out.append({"libelle": libelle, "href": href.group(1) if href else None,
                    "st": "onclick=\"st(" in attrs})
    return out


def _canoniques() -> set[str]:
    nav = json.loads((ROOT / "config" / "ui_navigation.json").read_text(encoding="utf-8"))
    return {e["canonical"] for r in nav["rubriques"] for e in r["entries"]}


def test_inventaire_onglets_attendus():
    libelles = {o["libelle"] for o in _onglets()}
    for attendu in ("Network", "Conversations", "Dialogue LLM", "Organisme", "Flux", "Doc Organes",
                    "Audit Log", "Settings"):
        assert attendu in libelles, (attendu, libelles)


def test_seul_l_onglet_technique_reste_local():
    for o in _onglets():
        if o["libelle"] in TECHNIQUES:
            assert o["st"], o
            continue
        assert not o["st"] and o["href"], f"onglet {o['libelle']!r} encore local (st) ou sans lien : {o}"


@pytest.fixture(scope="module")
def hub_client():
    from starlette.testclient import TestClient

    from tools import nokido_hub

    app = asyncio.run(nokido_hub._build_app())
    return TestClient(app, raise_server_exceptions=False)


def _cibles_portail(hub_client) -> dict[str, str]:
    """libelle -> chemin :7400, en suivant le 308 du hub pour les liens relatifs."""
    cibles = {}
    for o in _onglets():
        if o["libelle"] in TECHNIQUES:
            continue
        href = o["href"]
        if href.startswith("/"):
            r = hub_client.get(href, follow_redirects=False)
            assert r.status_code == 308, (o["libelle"], href, r.status_code)
            href = r.headers["location"]
        assert href.startswith(PORTAIL + "/"), (o["libelle"], href)
        cibles[o["libelle"]] = href[len(PORTAIL):]
    return cibles


def test_liens_du_hub_redirigent_308_vers_le_portail(hub_client):
    cibles = _cibles_portail(hub_client)
    assert len(cibles) == 7, cibles
    assert len(set(cibles.values())) == 7, f"deux onglets menent a la meme page : {cibles}"
    assert hub_client.get("/forge/onglet/inconnu", follow_redirects=False).status_code == 404


def test_chaque_page_cible_est_dans_la_navigation_commune(hub_client):
    canon = _canoniques()
    manquants = {k: v for k, v in _cibles_portail(hub_client).items() if v not in canon}
    assert not manquants, f"pages absentes de ui_navigation.json : {manquants}"


# --------------------------------------------------------------------------------------- portail :7400
def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


_HISTORIQUE = [
    {"ts": "2026-11-23T22:01:02", "direction": "IN", "agent": MARQUEUR, "agent_label": MARQUEUR,
     "tool": "rag", "channel": "HTTP_CLAUDE", "ring": 1, "latency_ms": 42, "status": "OK",
     "raw": "2026-11-23T22:01:02 | HTTP_CLAUDE:rag | OK " + MARQUEUR},
    {"ts": "2026-11-23T22:01:05", "direction": "OUT", "agent": MARQUEUR, "agent_label": MARQUEUR,
     "tool": "ask", "channel": "HTTP_CLAUDE", "ring": 1, "latency_ms": 1800, "status": "ERR",
     "model": "qwen", "tokens_in": 10, "tokens_out": 20,
     "raw": "2026-11-23T22:01:05 | HTTP_CLAUDE:ask | ERR " + MARQUEUR},
]
_ORGANISME = {"lisible": True, "compte": {"running": 1}, "alertes": 0,
              "organes": [{"nom": "organe-" + MARQUEUR, "etat": "running", "essentiel": True,
                           "intention": "temoin", "alerte": None, "redemarrages": 0}]}
_HUMEUR = {"e": 0.8, "c": 0.5, "f": 1.5, "ia": 0.1, "ts": "2026-11-23T22:00:00+00:00",
           "stressed": False, "idle": False, "timeout": 30}
_ORGANES = {"ok": True, "total": 714, "n_organs": 2, "tally": {"cortex-" + MARQUEUR: 700, "foie": 14},
            "provenance": {"generated": "2026-11-23"}}

# page -> texte qui prouve la donnee reelle
_PREUVES = {
    "/forge/reseau": MARQUEUR,
    "/forge/dialogue": MARQUEUR,
    "/forge/organisme": "organe-" + MARQUEUR,
    "/forge/flux": MARQUEUR,
    "/forge/doc-organes": "cortex-" + MARQUEUR,
    "/forge/journal": MARQUEUR,
    "/postal": None,
}


@pytest.fixture(scope="module")
def portail(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    mp = pytest.MonkeyPatch()
    etat = {"muet": False}
    try:
        from app.web_hub import app as web_app
        from app.web_hub import auth as wa
        from app.web_hub import hub_onglets_vues as vues
        from app.web_hub import service_intention as si
        from app.web_hub import wired_routes

        reflex = tmp_path_factory.mktemp("lot_m") / "reflexion.jsonl"
        reflex.write_text('{"kind":"connected","data":{}}\n', encoding="utf-8")
        mp.setattr(wired_routes, "_REFLEX_LOG", reflex)

        reponses = {"/api/network/history": (200, _HISTORIQUE), "/api/network/organism": (200, _ORGANISME),
                    "/api/network/mood": (200, _HUMEUR), "/api/organs": (200, _ORGANES)}

        async def faux_hub(chemin, timeout=8.0):
            if etat["muet"]:
                raise ConnectionRefusedError("hub :8766 injoignable (temoin)")
            return reponses[chemin.split("?")[0]]

        async def faux_ask(fournisseur, message):
            return {"text": "reponse " + MARQUEUR, "model": "qwen", "prompt_tokens": 3,
                    "completion_tokens": 4, "latency_ms": 12}

        mp.setattr(vues, "_hub_get", faux_hub)
        mp.setattr(vues, "_hub_ask", faux_ask)
        cfg = wa.AuthConfig(enabled=True, admin_token="m7" * 20, jwt_secret=b"lot-m-onglets" * 3,
                            jwt_ttl_s=600, fail_closed=False)
        mp.setattr(web_app, "AUTH_CFG", cfg)
        mp.setattr(si, "list_services_status", lambda *a, **k: [])
        jeton = wa.issue_token(cfg, subject="nr-lot-m")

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
            yield f"http://127.0.0.1:{port}", jeton, wa._COOKIE_NAME, etat
        finally:
            serveur.should_exit = True
            fil.join(timeout=10)
    finally:
        mp.undo()


def _lancer_chromium(pw):
    refus = []
    for canal in (None, "chrome", "msedge"):
        try:
            return pw.chromium.launch(headless=True, channel=canal, timeout=25000)
        except Exception as e:  # noqa: BLE001
            refus.append("%s: %s: %s" % (canal or "bundled", type(e).__name__, str(e)[:160]))
    pytest.fail("aucun Chromium lancable -- " + " | ".join(refus))


def _page(ctx, erreurs):
    page = ctx.new_page()
    page.on("console", lambda m: erreurs.append("console: " + m.text) if (
        m.type == "error" or (m.type == "warning" and "Alpine" in m.text)) else None)
    page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))
    page.route("**/api/agents", lambda r: r.fulfill(
        status=200, content_type="application/json", body='{"ok":true,"ring_registre":{},"non_agents":[]}'))
    return page


def _attendre_etat(page, sync_api, chemin, erreurs) -> tuple[str, str]:
    sel = '[data-testid="onglet-donnees"]'
    try:
        page.wait_for_function(
            "s => { const e = document.querySelector(s); return !!e && !!e.dataset.etat; }",
            arg=sel, timeout=10000)
    except sync_api.TimeoutError:
        pytest.fail(f"{chemin} : aucun etat rendu en 10 s ; erreurs : " + " | ".join(erreurs[:5]))
    el = page.locator(sel)
    return el.get_attribute("data-etat"), el.inner_text()


def test_les_onglets_menent_exactement_aux_pages_eprouvees(hub_client):
    cibles = _cibles_portail(hub_client)
    assert set(cibles.values()) == set(_PREUVES), cibles


def test_chaque_page_7400_des_onglets_est_vivante(portail):
    sync_api = pytest.importorskip("playwright.sync_api")
    base, jeton, cookie, etat = portail
    cibles = {chemin: chemin for chemin in _PREUVES}
    erreurs: list[str] = []
    with sync_api.sync_playwright() as pw:
        nav = _lancer_chromium(pw)
        try:
            ctx = nav.new_context(viewport={"width": 1280, "height": 800})
            ctx.add_cookies([{"name": cookie, "value": jeton, "url": base}])
            page = _page(ctx, erreurs)
            for libelle, chemin in cibles.items():
                rep = page.goto(base + chemin, wait_until="load")
                assert rep is not None and rep.status == 200, (libelle, chemin, rep and rep.status)
                assert page.locator("#nokido-nav-aside").count() == 1, f"{chemin} sans menu commun"
                assert page.locator('link[href*="/static/nokido.css"]').count() >= 1, f"{chemin} hors style"
                preuve = _PREUVES[chemin]
                if preuve is None:
                    continue
                e, texte = _attendre_etat(page, sync_api, chemin, erreurs)
                if chemin == "/forge/dialogue":
                    # avant envoi : « — » + raison, jamais une zone muette
                    assert e == "vide" and "—" in texte, (e, texte[:300])
                    page.fill('[data-testid="dialogue-message"]', "bonjour")
                    page.click('[data-testid="dialogue-envoyer"]')
                    page.wait_for_function(
                        "t => document.querySelector('[data-testid=\"onglet-donnees\"]').innerText.includes(t)",
                        arg="reponse " + MARQUEUR, timeout=8000)
                    el = page.locator('[data-testid="onglet-donnees"]')
                    e, texte = el.get_attribute("data-etat"), el.inner_text()
                assert e == "ok", f"{libelle} {chemin} etat={e} : {texte[:400]}"
                assert preuve in texte, f"{libelle} {chemin} : donnee reelle absente\n{texte[:800]}"
            page.wait_for_timeout(200)
        finally:
            nav.close()
    assert not erreurs, f"{len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])


def test_hub_muet_dit_tiret_et_raison(portail):
    sync_api = pytest.importorskip("playwright.sync_api")
    base, jeton, cookie, etat = portail
    erreurs: list[str] = []
    etat["muet"] = True
    try:
        with sync_api.sync_playwright() as pw:
            nav = _lancer_chromium(pw)
            try:
                ctx = nav.new_context()
                ctx.add_cookies([{"name": cookie, "value": jeton, "url": base}])
                page = _page(ctx, erreurs)
                for chemin in ("/forge/reseau", "/forge/organisme", "/forge/flux", "/forge/doc-organes",
                               "/forge/journal"):
                    rep = page.goto(base + chemin, wait_until="load")
                    assert rep is not None and rep.status == 200, (chemin, rep and rep.status)
                    e, texte = _attendre_etat(page, sync_api, chemin, erreurs)
                    assert e == "illisible", (chemin, e, texte[:300])
                    assert "—" in texte and "injoignable" in texte, f"{chemin} : ni tiret ni raison\n{texte[:400]}"
            finally:
                nav.close()
    finally:
        etat["muet"] = False
    assert not erreurs, f"{len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])


def test_page_8766_charge_sans_erreur_et_garde_settings():
    sync_api = pytest.importorskip("playwright.sync_api")
    html = _network_html()
    erreurs: list[str] = []
    hub = "http://127.0.0.1:8766"
    with sync_api.sync_playwright() as pw:
        nav = _lancer_chromium(pw)
        try:
            page = nav.new_page()
            page.on("console", lambda m: erreurs.append("console: " + m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))
            # LIFO : generique d'abord, specifiques ensuite. Rien ne sort vers le vrai hub.
            page.route(hub + "/**", lambda r: r.fulfill(status=200, content_type="text/plain", body=""))
            page.route(hub + "/api/network/stream", lambda r: r.fulfill(
                status=200, content_type="text/event-stream", body=": ok\n\n"))
            for chemin, corps in (("/health", {"version": "18.3"}), ("/api/network/history?limit=300", []),
                                  ("/api/network/mood", _HUMEUR), ("/api/organs", _ORGANES),
                                  ("/api/mcp/servers", {"servers": [{"name": "srv-" + MARQUEUR}]})):
                page.route(hub + chemin, (lambda c: lambda r: r.fulfill(
                    status=200, content_type="application/json", body=json.dumps(c)))(corps))
            page.route(hub + "/forge/network", lambda r: r.fulfill(
                status=200, content_type="text/html; charset=utf-8", body=html))
            rep = page.goto(hub + "/forge/network", wait_until="load")
            assert rep is not None and rep.status == 200
            assert page.locator("#panel-settings").is_visible(), "Settings doit etre le panneau affiche"
            page.wait_for_function(
                "t => document.getElementById('mcpServerList').innerText.includes(t)",
                arg="srv-" + MARQUEUR, timeout=8000)
            liens = page.eval_on_selector_all("nav a.tab", "els => els.map(e => e.getAttribute('href'))")
            assert len(liens) == 7, liens
            page.wait_for_timeout(300)
        finally:
            nav.close()
    assert not erreurs, f"{len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])

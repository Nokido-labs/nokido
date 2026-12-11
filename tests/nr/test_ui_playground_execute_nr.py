# -*- coding: utf-8 -*-
"""NR (23/11, section L) : /ui/playground = interface COMPLETE de creation d'UI, executee.

Avant : la page n'etait qu'un champ texte postant vers `/ui/generate` (generation LLM) ;
aucune palette, aucun apercu editable, aucun export (`app/web_hub/htmx_helpers.py`,
`render_ui_playground`, version du 23/11).

Exige, dans Chromium headless contre la VRAIE app FastAPI du web hub (CSP servie, auth) :
  - 0 erreur console / 0 exception de page / CSP sans `unsafe-eval` ;
  - PALETTE : les composants du style partage (`nokido.css`), chacun ajoutable ;
  - APERCU : chaque ajout rend la vraie classe partagee (.nk-kpi, .nk-table-dense, ...),
    l'edition d'une propriete se voit dans l'apercu, monter / supprimer agit ;
  - EXPORT : HTML autonome (lien /static/nokido.css, contenu edite, texte ECHAPPE),
    telechargement .html, JSON reimportable (aller-retour) ;
  - SURETE : un libelle `<img onerror>` reste du TEXTE dans l'apercu et dans l'export ;
  - STYLE :8766 : menu commun, jetons, aucun debordement horizontal.
Statique : le catalogue ne cite que des classes qui EXISTENT dans nokido.css (pas de demo).
"""
from __future__ import annotations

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

NOKIDO_CSS = ROOT / "app" / "web_hub" / "static" / "nokido.css"
XSS = '<img src=x onerror="window.__pg_xss=1">'


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --------------------------------------------------------------------- statique
def test_catalogue_ne_cite_que_des_classes_partagees_existantes():
    from app.web_hub.ui_playground import catalogue

    css = NOKIDO_CSS.read_text(encoding="utf-8")
    cat = catalogue()
    assert len(cat) >= 8, [c["type"] for c in cat]
    types = {c["type"] for c in cat}
    for attendu in ("titre", "texte", "kpi", "table", "alerte", "bouton", "champ", "carte"):
        assert attendu in types, f"composant {attendu} absent du catalogue"
    for c in cat:
        assert c["classes"], c
        for cls in c["classes"]:
            assert re.search(r"\." + re.escape(cls) + r"(?![\w-])", css), (
                f"{c['type']} cite .{cls} absente de nokido.css")
        assert c["props"], c


def test_route_ne_touche_pas_app_py_et_sert_le_module():
    from app.web_hub.htmx_helpers import render_ui_playground

    html = render_ui_playground()
    assert "/static/ui_playground.js" in html
    assert 'id="pg-catalogue"' in html
    assert 'hx-post="/ui/generate"' in html, "la generation LLM existante doit rester accessible"


# --------------------------------------------------------------------- execution reelle
@pytest.fixture()
def portail(monkeypatch):
    uvicorn = pytest.importorskip("uvicorn")
    from app.web_hub import app as web_app
    from app.web_hub import auth as wa
    from app.web_hub import service_intention as si

    cfg = wa.AuthConfig(enabled=True, admin_token="pgL" * 14, jwt_secret=b"section-L-playground" * 3,
                        jwt_ttl_s=600, fail_closed=False)
    monkeypatch.setattr(web_app, "AUTH_CFG", cfg)
    monkeypatch.setattr(si, "list_services_status", lambda *a, **k: [])
    jeton = wa.issue_token(cfg, subject="nr-section-l")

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


def _ajouter(page, typ: str) -> None:
    page.locator(f'[data-testid="pg-palette"] [data-pg-add="{typ}"]').click()


def test_playground_complet_dans_chromium(portail):
    sync_api = pytest.importorskip("playwright.sync_api")
    base, jeton, cookie = portail
    erreurs: list[str] = []

    with sync_api.sync_playwright() as pw:
        nav = _lancer_chromium(pw)
        try:
            ctx = nav.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
            ctx.add_cookies([{"name": cookie, "value": jeton, "url": base}])
            page = ctx.new_page()
            page.on("console", lambda m: erreurs.append("console: " + m.text) if (
                m.type == "error" or (m.type == "warning" and "Alpine" in m.text)) else None)
            page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))

            rep = page.goto(base + "/ui/playground", wait_until="load")
            assert rep is not None and rep.status == 200, rep and rep.status
            csp = rep.headers.get("content-security-policy", "")
            assert csp and "unsafe-eval" not in csp, csp

            # --- palette vivante (JS execute) --------------------------------------
            page.wait_for_function(
                "() => document.querySelectorAll('[data-testid=\"pg-palette\"] [data-pg-add]').length >= 8",
                timeout=8000)
            assert page.locator('[data-testid="pg-vide"]').is_visible()

            # --- ajout -> apercu rend les vraies classes partagees ------------------
            for t in ("titre", "kpi", "table", "alerte", "bouton", "champ", "carte"):
                _ajouter(page, t)
            items = page.locator('[data-testid="pg-canvas"] [data-pg-item]')
            assert items.count() == 7
            prev = page.locator('[data-testid="pg-preview"]')
            for sel in ("h2", ".nk-kpi .nk-kpi__val", "table.nk-table-dense", ".nk-alert",
                        "button.laforge-btn",".lf-field input.lf-input", ".laforge-card"):
                assert prev.locator(sel).count() >= 1, f"apercu sans {sel}"
            assert page.locator('[data-testid="pg-vide"]').is_hidden()

            # --- edition d'une propriete : selection du KPI, libelle et valeur -------
            items.nth(1).locator("[data-pg-select]").click()
            insp = page.locator('[data-testid="pg-inspector"]')
            insp.locator('[data-pg-prop="label"]').fill("Appels mesures")
            insp.locator('[data-pg-prop="valeur"]').fill("1234")
            page.wait_for_function(
                "() => (document.querySelector('[data-testid=\"pg-preview\"] .nk-kpi__val')||{}).textContent === '1234'",
                timeout=3000)
            # text_content : le style partage met certains libelles en majuscules (CSS seulement)
            assert prev.locator(".nk-kpi__lbl").first.text_content().strip() == "Appels mesures"
            insp.locator('[data-pg-prop="ton"]').select_option("err")
            assert "nk-kpi--err" in (prev.locator(".nk-kpi").first.get_attribute("class") or "")

            # --- table : colonnes et lignes editees ----------------------------------
            items.nth(2).locator("[data-pg-select]").click()
            insp.locator('[data-pg-prop="colonnes"]').fill("Agent, Ring")
            insp.locator('[data-pg-prop="lignes"]').fill("CLAUDE, 1\nCOPILOT, 3")
            page.wait_for_function(
                "() => document.querySelectorAll('[data-testid=\"pg-preview\"] table.nk-table-dense tbody tr').length === 2",
                timeout=3000)
            assert prev.locator("table.nk-table-dense th").nth(1).text_content().strip() == "Ring"

            # --- surete : libelle hostile = TEXTE -------------------------------------
            items.nth(0).locator("[data-pg-select]").click()
            insp.locator('[data-pg-prop="texte"]').fill(XSS)
            page.wait_for_timeout(100)
            assert prev.locator("img").count() == 0, "balise injectee rendue dans l'apercu"
            assert prev.locator("h2").first.text_content() == XSS
            assert page.evaluate("() => window.__pg_xss") is None

            # --- reordonner / supprimer ----------------------------------------------
            premier = items.nth(0).get_attribute("data-pg-type")
            items.nth(0).locator("[data-pg-down]").click()
            assert items.nth(1).get_attribute("data-pg-type") == premier
            items.nth(6).locator("[data-pg-remove]").click()
            assert items.count() == 6

            # --- export HTML autonome ------------------------------------------------
            page.locator('[data-testid="pg-export-html"]').click()
            code = page.locator('[data-testid="pg-export"]').input_value()
            assert code.startswith("<!DOCTYPE html>"), code[:80]
            assert '/static/nokido.css' in code
            assert 'class="nk-kpi nk-kpi--err"' in code and "1234" in code and "Appels mesures" in code
            assert "COPILOT" in code and 'class="nk-table-dense"' in code
            assert "&lt;img" in code and "<img" not in code, "export non echappe"
            assert 'class="laforge-card"' not in code, "composant supprime encore exporte"

            with page.expect_download() as dl:
                page.locator('[data-testid="pg-download"]').click()
            fichier = dl.value
            assert fichier.suggested_filename.endswith(".html"), fichier.suggested_filename
            contenu = Path(fichier.path()).read_text(encoding="utf-8")
            assert contenu == code

            # --- export JSON -> vider -> reimport (aller-retour) ---------------------
            page.locator('[data-testid="pg-export-json"]').click()
            spec = json.loads(page.locator('[data-testid="pg-export"]').input_value())
            assert [c["type"] for c in spec["composants"]][:2] == ["kpi", "titre"], spec
            page.locator('[data-testid="pg-clear"]').click()
            assert items.count() == 0
            page.locator('[data-testid="pg-export"]').fill(json.dumps(spec))
            page.locator('[data-testid="pg-import"]').click()
            assert items.count() == 6
            assert prev.locator(".nk-kpi__val").first.text_content().strip() == "1234"

            # import invalide : message, pas d'exception
            page.locator('[data-testid="pg-export"]').fill("{pas du json")
            page.locator('[data-testid="pg-import"]').click()
            assert "invalide" in page.locator('[data-testid="pg-status"]').inner_text().lower()
            assert items.count() == 6

            # --- style :8766 + aucun debordement -------------------------------------
            diag = page.evaluate(
                """() => {
                    const root = getComputedStyle(document.documentElement);
                    const over = [];
                    for (const el of document.querySelectorAll(
                        'td, th, .laforge-card, .nk-kpi, .lf-field, [data-pg-item], textarea')) {
                        if (el.offsetParent === null) continue;
                        if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'auto')
                            over.push({cls: el.className, sw: el.scrollWidth, cw: el.clientWidth});
                    }
                    return {
                        nav: !!document.getElementById('nokido-nav-aside'),
                        bg0: root.getPropertyValue('--bg-0').trim().toLowerCase(),
                        purple: root.getPropertyValue('--purple').trim().toLowerCase(),
                        docSW: document.documentElement.scrollWidth,
                        docCW: document.documentElement.clientWidth,
                        over,
                    };
                }""")
            assert diag["nav"], "menu commun absent"
            assert diag["bg0"] == "#0c0a13" and diag["purple"] == "#774aff", diag
            assert diag["docSW"] <= diag["docCW"], diag
            assert not diag["over"], diag["over"]
            page.wait_for_timeout(200)
        finally:
            nav.close()

    assert not erreurs, f"{len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])

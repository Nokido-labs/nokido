# -*- coding: utf-8 -*-
"""NR (23/11, section B) : style console :8766 sur toutes les pages + 0 debordement.

Verifie par EXECUTION REELLE dans Chromium headless (Playwright) sur :
  /swarm, /acp, /organs, /mcp_lab, /ui/playground, /vitals, /dashboard/diag

Exigences pour chaque route :
  1. HTTP 200 (apres suivi de redirection canonique /mcp_lab -> /mcp_lab/) ;
  2. 0 erreur console / 0 avertissement Alpine CSP / 0 exception de page ;
  3. Jetons CSS :8766 presents (--bg-0 #0c0a13, --purple #774aff, --border #332f44,
     --text-primary #edebf4), /static/nokido.css charge, fond sombre effectif ;
  4. Aucun debordement horizontal (scrollWidth <= clientWidth) de la page ni des
     cellules/cartes/panneaux, notamment « Boucles d'autonomisation » sur /vitals ;
  5. Couleurs sombres :8766 sur /dashboard/diag (aucune carte bg-*-50 / bg-white).
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"C:/nokido/ms-playwright")
os.environ.setdefault("LAFORGE_JTI_PERSIST", "0")

ROUTES_B = (
    "/swarm",
    "/acp",
    "/organs",
    "/mcp_lab",
    "/ui/playground",
    "/vitals",
    "/dashboard/diag",
)


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _lancer_chromium(pw):
    """Chromium headless : bundled, puis canaux systeme. Chaque refus est NOMME."""
    refus = []
    for canal in (None, "chrome", "msedge"):
        try:
            return pw.chromium.launch(headless=True, channel=canal, timeout=25000)
        except Exception as e:  # noqa: BLE001
            refus.append("%s: %s: %s" % (canal or "bundled", type(e).__name__, str(e)[:160]))
    pytest.fail("aucun Chromium lancable -- " + " | ".join(refus))


def _faux_manifest(persist: bool = False) -> dict:
    return {
        "resume": {"total": 3, "vivants": 1, "dormants": 1, "absents": 1},
        "surfaces": [
            {
                "surface": "dashboard",
                "organe": "Interface",
                "capabilities": ["ui.dashboard", "ui.navigation"],
                "etat": "live",
                "actions": ["open"],
                "url": "http://127.0.0.1:7400/hub",
                "nouveaute": 0.0,
            },
            {
                "surface": "graph",
                "organe": "Connaissances",
                "capabilities": ["graph.explore"],
                "etat": "dormant",
                "actions": ["open"],
                "nouveaute": 0.0,
            },
            {
                "surface": "redteam",
                "organe": "Redteam",
                "capabilities": ["redteam.offensive"],
                "etat": "absent",
                "actions": ["enable"],
                "nouveaute": 0.0,
            },
        ],
    }


def _faux_diagnose() -> dict:
    return {
        "counts": {"FRESH": 2, "OK": 1, "STALE": 1, "DEAD": 0},
        "total": 4,
        "heartbeats": {
            "nokido_hub": {"age_s": 12, "status": "FRESH", "critical": True, "optional": False},
            "nokido_embedder_long_daemon_name_check": {
                "age_s": 900,
                "status": "OK",
                "critical": False,
                "optional": False,
            },
            "nokido_watch": {"age_s": 7200, "status": "STALE", "critical": False, "optional": True},
        },
        "critical_dead": [],
        "stale_critical": [],
        "timestamp": "2026-11-23T21:45:00",
    }


@pytest.fixture(scope="module")
def portail_et_navigateur(tmp_path_factory):
    """Sert le vrai web_hub sur un port ephemere et ouvre un seul Chromium headless."""
    uvicorn = pytest.importorskip("uvicorn")
    sync_api = pytest.importorskip("playwright.sync_api")

    mp = pytest.MonkeyPatch()
    try:
        from app.web_hub import app as web_app
        from app.web_hub import auth as wa
        from app.web_hub import service_intention as si
        from app.web_hub import wired_routes

        reflex_log = tmp_path_factory.mktemp("swarm_sse") / "reflexion.jsonl"
        reflex_log.write_text('{"kind":"connected","data":{}}\n', encoding="utf-8")
        mp.setattr(wired_routes, "_REFLEX_LOG", reflex_log)

        cfg = wa.AuthConfig(
            enabled=True,
            admin_token="b8766" * 8,
            jwt_secret=b"section-b-style-8766" * 3,
            jwt_ttl_s=600,
            fail_closed=False,
        )
        mp.setattr(web_app, "AUTH_CFG", cfg)
        mp.setattr(si, "list_services_status", lambda *a, **k: [])

        faux_manifest_mod = types.ModuleType("nokido_agent.tools.forge_ui_manifest")
        faux_manifest_mod.manifest = _faux_manifest
        mp.setitem(sys.modules, "nokido_agent.tools.forge_ui_manifest", faux_manifest_mod)

        faux_diag_mod = types.ModuleType("nokido_agent.app.forge_supervisor_diag")
        faux_diag_mod.diagnose = _faux_diagnose
        mp.setitem(sys.modules, "nokido_agent.app.forge_supervisor_diag", faux_diag_mod)

        jeton = wa.issue_token(cfg, subject="nr-section-b")
        port = _port_libre()
        serveur = uvicorn.Server(
            uvicorn.Config(
                web_app.app,
                host="127.0.0.1",
                port=port,
                log_level="warning",
                lifespan="off",
            )
        )
        fil = threading.Thread(target=serveur.run, daemon=True)
        fil.start()
        limite = time.monotonic() + 20
        while not serveur.started and time.monotonic() < limite:
            time.sleep(0.05)
        assert serveur.started, "uvicorn n'a pas demarre en 20 s"

        with sync_api.sync_playwright() as pw:
            nav = _lancer_chromium(pw)
            try:
                yield f"http://127.0.0.1:{port}", jeton, wa._COOKIE_NAME, nav
            finally:
                nav.close()
                serveur.should_exit = True
                fil.join(timeout=10)
    finally:
        mp.undo()


def _installer_routes_hermetiques(page) -> None:
    """Stubbe les API consommees en client par les pages pour 0 erreur console/reseau."""
    # /api/swarm/stream utilise le vrai flux SSE uvicorn (reflex_log monkeypatche) :
    # un r.fulfill ferme aussitot la socket et declenche EventSource.onerror -> "reconnexion...".
    page.route(
        "**/api/acp/permissions",
        lambda r: r.fulfill(
            status=200,
            content_type="application/json",
            body=(
                '{"permissions":[{"id":"p1","agent":"CLAUDE","session":"s1",'
                '"request":{"tool":"run","cmd":"pytest ' + "x" * 160 + '"},'
                '"options":[{"optionId":"allow","name":"Autoriser"}]}]}'
            ),
        ),
    )
    page.route(
        "**/api/acp/sessions/**",
        lambda r: r.fulfill(
            status=200,
            content_type="application/json",
            body='{"session":"s1","lignes":[{"ts":1763930000,"kind":"msg","payload":{"text":"' + "z" * 160 + '"}}]}',
        ),
    )
    page.route(
        "**/api/acp/sessions",
        lambda r: r.fulfill(
            status=200,
            content_type="application/json",
            body='{"sessions":[{"session":"sess_' + "a" * 60 + '","agent":"CLAUDE","lignes":1,"etat":"active"}]}',
        ),
    )
    page.route(
        "**/mcp_lab/api/health",
        lambda r: r.fulfill(
            status=200,
            content_type="application/json",
            body='{"ok":true,"checks":{"hub":{"ok":true,"latency_ms":4}}}',
        ),
    )
    page.route(
        "**/mcp_lab/api/tools",
        lambda r: r.fulfill(
            status=200,
            content_type="application/json",
            body='{"ok":true,"data":{"result":{"tools":[{"name":"rag","description":"Recherche RAG"}]}}}',
        ),
    )
    page.route(
        "**/mcp_lab/api/form/**",
        lambda r: r.fulfill(
            status=200,
            content_type="text/html",
            body=(
                '<form class="lf-form"><div class="lf-field">'
                '<label class="lf-field__label">query</label>'
                '<input class="lf-input" name="query" type="text">'
                "</div></form>"
            ),
        ),
    )
    page.route(
        "**/api/vitals/sse",
        lambda r: r.fulfill(
            status=200,
            content_type="text/event-stream",
            body='data: {"type":"vitals","surprise":0.05,"arousal":0.25,"frustration":0,"tempo":1,"salience":0.2}\n\n',
        ),
    )
    # Playwright evalue les routes en LIFO : le motif generique d'abord, le specifique ensuite.
    page.route(
        "**/api/vital/*",
        lambda r: r.fulfill(
            status=200,
            content_type="application/json",
            body='{"state":"ok","score":0.75}',
        ),
    )
    page.route(
        "**/api/vital/autonomous_loops",
        lambda r: r.fulfill(
            status=200,
            content_type="application/json",
            body=(
                '{"active":2,"total":2,"loops":['
                '{"name":"boucle_autonomisation_tres_longue_sans_espace_' + "x" * 70 + '","status":"ok","runs":42,"ok":41,"age_min":3,"due_s":60},'
                '{"name":"boucle_seconde_' + "y" * 60 + '","status":"ok","runs":12,"ok":12,"age_min":1,"due_s":30}'
                "]}"
            ),
        ),
    )


def _attendre_route(page, route: str) -> None:
    if route == "/swarm":
        page.wait_for_function(
            "() => document.querySelector('#conn')?.textContent?.trim() === 'connecté'",
            timeout=15000,
        )
    elif route == "/acp":
        page.wait_for_function("() => document.querySelectorAll('#sessions .s').length >= 1", timeout=15000)
    elif route == "/mcp_lab":
        page.wait_for_function(
            "() => (document.querySelector('#health')?.textContent || '').includes('Hub UP')",
            timeout=15000,
        )
    elif route == "/vitals":
        page.wait_for_function(
            "() => document.querySelectorAll('section[data-signal=\"autonomous_loops\"] .lf-row').length >= 1",
            timeout=15000,
        )
    elif route == "/dashboard/diag":
        page.wait_for_function(
            # 09/12 : la livraison 59cff16ea (statut PAR CAUSE, 08/12) rend une carte par etat (vivant, desactive,
            # endormi...) -- 7 ce soir. Le nombre est le contrat de test_diag_statut_par_cause_nr ; ici, le STYLE.
            "() => document.querySelectorAll('#diag-content .nk-kpi').length >= 4",
            timeout=15000,
        )


def test_css_partages_et_vitals_anti_debordement():
    """Garde statique complementaire : tokens dans nokido.css et protections dans nokido_vitals.css."""
    nokido_css = (ROOT / "app" / "web_hub" / "static" / "nokido.css").read_text(encoding="utf-8")
    vitals_css = (ROOT / "app" / "web_hub" / "static" / "nokido_vitals.css").read_text(encoding="utf-8")
    for classe in (".nk-console-head", ".nk-kpi-grid", ".nk-alert", ".nk-body", ".lf-card-grid"):
        assert classe in nokido_css, f"{classe} absent de nokido.css"
    assert "min-width: 0" in vitals_css
    assert "overflow-wrap: anywhere" in vitals_css


@pytest.mark.parametrize("route", ROUTES_B)
def test_route_style_8766_zero_erreur_et_zero_debordement(portail_et_navigateur, route):
    base, jeton, cookie, nav = portail_et_navigateur
    erreurs: list[str] = []

    ctx = nav.new_context(viewport={"width": 1280, "height": 800})
    try:
        ctx.add_cookies([{"name": cookie, "value": jeton, "url": base}])
        page = ctx.new_page()
        page.on(
            "console",
            lambda m: erreurs.append("console: " + m.text)
            if (m.type == "error" or (m.type == "warning" and "Alpine" in m.text))
            else None,
        )
        page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))
        _installer_routes_hermetiques(page)

        rep = page.goto(base + route, wait_until="load")
        assert rep is not None and rep.status == 200, f"{route} -> status {rep and rep.status}"

        _attendre_route(page, route)
        page.wait_for_timeout(150)

        diag = page.evaluate(
            """() => {
                const root = getComputedStyle(document.documentElement);
                const body = getComputedStyle(document.body);
                const cells = [...document.querySelectorAll(
                    'td, th, .lf-panel, .lf-row, .lf-v, .lf-card, .laforge-card, .panel, .s, .nk-kpi'
                )];
                const overflows = [];
                for (const el of cells) {
                    if (el.offsetParent === null) continue;
                    const sw = el.scrollWidth;
                    const cw = el.clientWidth;
                    if (sw > cw + 1) {
                        overflows.push({
                            tag: el.tagName,
                            cls: el.className,
                            sw,
                            cw,
                            txt: (el.textContent || '').trim().slice(0, 60),
                        });
                    }
                }
                return {
                    hasNokidoCss: !!document.querySelector('link[href*="/static/nokido.css"]'),
                    hasNav: !!document.getElementById('nokido-nav-aside') && document.body.classList.contains('nk-has-nav'),
                    bg0: root.getPropertyValue('--bg-0').trim().toLowerCase(),
                    purple: root.getPropertyValue('--purple').trim().toLowerCase(),
                    border: root.getPropertyValue('--border').trim().toLowerCase(),
                    textPrimary: root.getPropertyValue('--text-primary').trim().toLowerCase(),
                    bodyBg: body.backgroundColor,
                    bodyBgImg: body.backgroundImage,
                    bodyColor: body.color,
                    docScrollW: document.documentElement.scrollWidth,
                    docClientW: document.documentElement.clientWidth,
                    overflows,
                    lightDiagCards: document.querySelectorAll('.bg-green-50, .bg-blue-50, .bg-yellow-50, .bg-red-50, .bg-white').length,
                };
            }"""
        )

        assert not erreurs, f"{route} -> {len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])
        assert diag["hasNokidoCss"], f"{route} ne charge pas /static/nokido.css"
        assert diag["hasNav"], f"{route} n'a pas le menu commun #nokido-nav-aside"
        assert diag["bg0"] == "#0c0a13", f"{route} --bg-0={diag['bg0']!r}"
        assert diag["purple"] == "#774aff", f"{route} --purple={diag['purple']!r}"
        assert diag["border"] == "#332f44", f"{route} --border={diag['border']!r}"
        assert diag["textPrimary"] == "#edebf4", f"{route} --text-primary={diag['textPrimary']!r}"

        if route != "/vitals":
            assert diag["bodyBg"] == "rgb(12, 10, 19)", f"{route} bodyBg={diag['bodyBg']!r}"
            assert diag["bodyBgImg"] == "none", f"{route} bodyBgImg={diag['bodyBgImg']!r}"
            assert diag["bodyColor"] == "rgb(237, 235, 244)", f"{route} bodyColor={diag['bodyColor']!r}"
        else:
            assert diag["bodyBgImg"] == "none", f"/vitals bodyBgImg={diag['bodyBgImg']!r}"
            boucles = page.locator('section[data-signal="autonomous_loops"]')
            assert boucles.is_visible()
            assert "Boucles d'autonomisation" in boucles.inner_text()
            box_ok = boucles.evaluate(
                """sec => {
                    const bad = [];
                    for (const el of [sec, ...sec.querySelectorAll('.lf-row, .lf-v')]) {
                        if (el.scrollWidth > el.clientWidth + 1) {
                            bad.push({cls: el.className, sw: el.scrollWidth, cw: el.clientWidth});
                        }
                    }
                    return bad;
                }"""
            )
            assert not box_ok, f"/vitals cellule Boucles d'autonomisation deborde : {box_ok}"

        if route == "/dashboard/diag":
            assert diag["lightDiagCards"] == 0, "/dashboard/diag garde des classes claires bg-*-50 / bg-white"
            kpis = page.evaluate(
                """() => [...document.querySelectorAll('#diag-content .nk-kpi')].map(e => ({
                    cls: e.className,
                    bg: getComputedStyle(e).backgroundColor,
                    color: getComputedStyle(e.querySelector('.nk-kpi__val')).color,
                }))"""
            )
            assert len(kpis) >= 4, kpis
            for k in kpis:
                assert k["color"] != "rgb(17, 24, 39)", f"/dashboard/diag couleur non :8766 : {k}"

        assert diag["docScrollW"] <= diag["docClientW"], (
            f"{route} debordement document : scrollWidth={diag['docScrollW']} > clientWidth={diag['docClientW']}"
        )
        assert not diag["overflows"], f"{route} cellules qui debordent : {diag['overflows']}"
    finally:
        ctx.close()

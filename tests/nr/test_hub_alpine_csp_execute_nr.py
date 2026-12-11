# -*- coding: utf-8 -*-
"""NR N9 (23/11) : /hub EXECUTE sous la CSP stricte du portail, dans un vrai navigateur.

Mesure Chrome du 23/11 ~19 h 45 : 40 `EvalError` (« 'unsafe-eval' is not an allowed source of
script ») levees par `/static/alpine.min.js` (build standard, `new AsyncFunction`) ; le composant
`hub(...)` etait INERTE -- bandeau vide, onglets sans effet. Les NR N6/N7 lisaient le SOURCE et
etaient verts : ils ne pouvaient pas voir un defaut d'EXECUTION.

Choix owner : build CSP OFFICIELLE d'Alpine (`@alpinejs/csp`), CSP du portail INCHANGEE (jamais
`unsafe-eval`). Ce NR sert la VRAIE app FastAPI du web hub (middlewares, CSP, auth) sur un port
ephemere, ouvre `/hub` dans Chromium headless avec une session de test, et exige :
  - 0 erreur console / 0 exception de page ;
  - les 5 metriques du bandeau (appels, erreurs, latence, cout, local) NON VIDES (« — » permis) ;
  - un clic d'onglet CHANGE la vue (section, titre, ?view=).
Il garde aussi la provenance de la build vendoree (bandeau version + sha256 de la charge) et
l'absence de `unsafe-eval` dans la CSP effectivement servie.

Hermetique : les deux API lues par le bandeau sont servies par `page.route` (contenu fixe) ; la
liste des services a la demande est doublee ; aucun service reel n'est sonde ni redemarre.
"""
from __future__ import annotations

import hashlib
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

ALPINE = ROOT / "app" / "web_hub" / "static" / "alpine.min.js"
METRIQUES = ("appels", "erreurs", "latence", "coût", "local")


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --------------------------------------------------------------------- provenance (sans navigateur)
def test_build_alpine_est_la_build_csp_officielle_et_intacte():
    brut = ALPINE.read_bytes()
    tete, sep, charge = brut.partition(b"*/\n")
    assert sep, "bandeau de provenance absent en tete de alpine.min.js"
    tete_txt = tete.decode("ascii", "replace")
    assert "@alpinejs/csp 3.14.8" in tete_txt, tete_txt[:300]
    m = re.search(r"sha256 de la charge[^:]*:\s*([0-9a-f]{64})", tete_txt)
    assert m, "sha256 de la charge non note dans le bandeau"
    assert hashlib.sha256(charge).hexdigest() == m.group(1), "charge alterée depuis le vendoring"
    assert b"new AsyncFunction" not in charge, "build standard (eval) et non build CSP"


def test_csp_servie_reste_sans_unsafe_eval():
    from app.web_hub.csp import build_csp

    assert "unsafe-eval" not in build_csp()


# --------------------------------------------------------------------- execution reelle
@pytest.fixture()
def portail(monkeypatch):
    """App FastAPI du web hub servie par uvicorn sur un port ephemere, session de test."""
    uvicorn = pytest.importorskip("uvicorn")
    from app.web_hub import app as web_app
    from app.web_hub import auth as wa
    from app.web_hub import service_intention as si

    cfg = wa.AuthConfig(enabled=True, admin_token="n9" * 20, jwt_secret=b"n9-alpine-csp" * 4,
                        jwt_ttl_s=600, fail_closed=False)
    monkeypatch.setattr(web_app, "AUTH_CFG", cfg)
    monkeypatch.setattr(si, "list_services_status", lambda *a, **k: [])
    jeton = wa.issue_token(cfg, subject="nr-n9")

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
    """Chromium headless : bundled, puis canaux systeme. Chaque refus est NOMME."""
    refus = []
    for canal in (None, "chrome", "msedge"):
        try:
            return pw.chromium.launch(headless=True, channel=canal, timeout=25000)
        except Exception as e:  # noqa: BLE001
            refus.append("%s: %s: %s" % (canal or "bundled", type(e).__name__, str(e)[:160]))
    pytest.fail("aucun Chromium lancable -- " + " | ".join(refus))


def test_hub_vivant_sous_csp_dans_chromium(portail):
    sync_api = pytest.importorskip("playwright.sync_api")
    base, jeton, cookie = portail
    erreurs: list[str] = []

    with sync_api.sync_playwright() as pw:
        nav = _lancer_chromium(pw)
        try:
            ctx = nav.new_context()
            ctx.add_cookies([{"name": cookie, "value": jeton, "url": base}])
            page = ctx.new_page()
            # La build CSP signale une expression qu'elle ne sait pas interpreter par console.WARN
            # (« Alpine Error: ... CSP-friendly build ») : un avertissement Alpine compte comme erreur.
            page.on("console", lambda m: erreurs.append("console: " + m.text) if (
                m.type == "error" or (m.type == "warning" and "Alpine" in m.text)) else None)
            page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))
            page.route("**/api/hub/provenance", lambda r: r.fulfill(
                status=200, content_type="application/json",
                body='[{"status":"OK","lat":"12"},{"status":"ERR","lat":"30"}]'))
            page.route("**/api/vitals", lambda r: r.fulfill(
                status=200, content_type="application/json", body='{"cpu":{"value":0.25},"age_s":3}'))

            rep = page.goto(base + "/hub", wait_until="load")
            assert rep is not None and rep.status == 200, rep and rep.status
            csp = rep.headers.get("content-security-policy", "")
            assert csp and "unsafe-eval" not in csp, csp

            bandeau = page.locator('[data-testid="hub-metrics"]')
            try:
                page.wait_for_function(
                    """() => [...document.querySelectorAll('[data-testid="hub-metrics"] .nk-hm-val')]
                           .every(e => e.textContent.trim() !== '')""", timeout=8000)
            except sync_api.TimeoutError:
                pytest.fail("bandeau reste vide apres 8 s (composant Alpine inerte) ; erreurs console "
                            f"({len(erreurs)}) : " + " | ".join(erreurs[:5]))
            vals = {}
            for lbl in METRIQUES:
                bloc = bandeau.locator(".nk-hm", has=page.locator(".nk-hm-lbl", has_text=lbl))
                vals[lbl] = bloc.locator(".nk-hm-val").first.inner_text().strip()
            vides = [k for k, v in vals.items() if not v]
            assert not vides, f"metriques vides : {vides} ({vals})"
            assert vals["appels"] == "2" and vals["erreurs"] == "1" and vals["latence"] == "21ms", vals
            assert vals["local"].endswith("%"), vals

            assert page.locator("section.hub-scaffold", has_text="Intention longue (Cap)").is_hidden()
            page.locator('[data-testid="nav-cap"]').click()
            page.wait_for_function("() => new URLSearchParams(location.search).get('view') === 'cap'",
                                   timeout=5000)
            assert page.locator("section.hub-scaffold", has_text="Intention longue (Cap)").is_visible()
            assert page.locator("#hub-active-tiles").is_hidden()
            assert "is-active" in (page.locator('[data-testid="nav-cap"]').get_attribute("class") or "")
            assert page.locator(".nk-console-title strong").inner_text().strip() == "Intention longue"
            page.wait_for_timeout(300)
        finally:
            nav.close()

    assert not erreurs, f"{len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])

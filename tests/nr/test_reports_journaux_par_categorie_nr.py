# -*- coding: utf-8 -*-
"""NR F (23/11) : /reports centralise les journaux logs/ par categorie, filtre et lecture fenetree.

EXECUTE la page dans Chromium headless sous la CSP stricte du portail : 0 erreur console,
5 categories, filtre qui masque/affiche, ouverture d'un journal, fenetre bornee (jamais entier),
pagination sans chevauchement. Hermetique : LOGS_DIR pointe un dossier temporaire.
Modele : tests/nr/test_hub_alpine_csp_execute_nr.py.
"""
from __future__ import annotations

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

FICHIERS = {
    "organe_pouls.log": 150,
    "service_monitor.log": 30,
    "securite_audit.log": 30,
    "ci_pipeline.log": 30,
    "delegation_taches.log": 30,
}


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_categorisation_par_jetons():
    from app.web_hub.reports_views import _categorie_de

    assert _categorie_de("organe_pouls.log") == "organe"
    assert _categorie_de("service_monitor.log") == "service"
    assert _categorie_de("securite_audit.log") == "securite"
    assert _categorie_de("ci_pipeline.log") == "ci"
    assert _categorie_de("delegation_taches.log") == "delegations"
    assert _categorie_de("special_icing.log") == "autre"  # « ci » en sous-chaine ne compte pas


def test_fenetre_bornee_sans_chevauchement_ni_evasion(tmp_path, monkeypatch):
    from app.web_hub import reports_views as rv
    import asyncio, json

    (tmp_path / "a.log").write_text("".join("l%d\n" % i for i in range(1, 101)), encoding="utf-8")
    monkeypatch.setattr(rv, "LOGS_DIR", tmp_path)

    def appel(**kw):
        r = asyncio.run(rv.api_fenetre(**kw))
        return r.status_code, json.loads(r.body)

    _, w1 = appel(chemin="logs/a.log", offset=0, limit=20)
    assert [x["numero"] for x in w1["lignes"]] == list(range(1, 21)) and w1["a_suite"]
    _, w2 = appel(chemin="logs/a.log", offset=20, limit=20)
    assert w2["lignes"][0]["numero"] == 21, "chevauchement entre fenetres"
    _, w3 = appel(chemin="a.log", offset=90, limit=20)
    assert [x["numero"] for x in w3["lignes"]] == list(range(91, 101)) and not w3["a_suite"]
    assert w3["total_lignes"] == 100 and w3["total_exact"]
    _, w4 = appel(chemin="a.log", offset=0, limit=100000)
    assert w4["limit"] == rv.FENETRE_PLAFOND and len(w4["lignes"]) == 100
    code, _ = appel(chemin="../secret.txt")
    assert code == 400
    code, _ = appel(chemin="logs/../../x")
    assert code == 400


@pytest.fixture()
def portail(monkeypatch, tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    from app.web_hub import app as web_app
    from app.web_hub import auth as wa
    from app.web_hub import reports_views as rv
    from app.web_hub import service_intention as si

    for nom, n in FICHIERS.items():
        (tmp_path / nom).write_text("".join("ligne %d de %s\n" % (i, nom) for i in range(1, n + 1)),
                                    encoding="utf-8")
    monkeypatch.setattr(rv, "LOGS_DIR", tmp_path)
    cfg = wa.AuthConfig(enabled=True, admin_token="nrf" * 20, jwt_secret=b"nrf-reports" * 4,
                        jwt_ttl_s=600, fail_closed=False)
    monkeypatch.setattr(web_app, "AUTH_CFG", cfg)
    monkeypatch.setattr(si, "list_services_status", lambda *a, **k: [])
    jeton = wa.issue_token(cfg, subject="nr-reports")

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


def test_reports_journaux_par_categorie(portail):
    sync_api = pytest.importorskip("playwright.sync_api")
    base, jeton, cookie = portail
    erreurs: list[str] = []

    with sync_api.sync_playwright() as pw:
        nav = _lancer_chromium(pw)
        try:
            ctx = nav.new_context()
            ctx.add_cookies([{"name": cookie, "value": jeton, "url": base}])
            page = ctx.new_page()
            page.on("console", lambda m: erreurs.append("console: " + m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))

            rep = page.goto(base + "/reports", wait_until="load")
            assert rep is not None and rep.status == 200, rep and rep.status
            csp = rep.headers.get("content-security-policy", "")
            assert csp and "unsafe-eval" not in csp, csp

            for cat in ("organe", "service", "securite", "ci", "delegations"):
                assert page.locator("#cat-" + cat).count() == 1, cat
            assert page.locator("#cat-organe").is_visible()

            page.locator('[data-filtre="service"]').click()
            page.wait_for_function(
                """() => document.getElementById('cat-organe').classList.contains('is-cache')
                         && !document.getElementById('cat-service').classList.contains('is-cache')""",
                timeout=5000)
            assert page.locator("#cat-organe").is_hidden()
            assert page.locator("#cat-service").is_visible()

            page.locator('[data-filtre="tout"]').click()
            page.locator('#cat-organe [data-action="ouvrir"]').first.click()
            page.wait_for_function(
                "() => document.getElementById('v-pre').querySelectorAll('.ln').length > 0", timeout=5000)
            assert page.locator("#v-pre .ln").count() == 60, "fenetre par defaut = 60 lignes, jamais le fichier"
            src = page.locator("#v-source-line").inner_text().strip()
            assert src == "logs/organe_pouls.log:1-60", src

            page.locator("#v-next").click()
            page.wait_for_function(
                "() => document.querySelector('#v-pre .ln') && document.querySelector('#v-pre .ln').textContent === '61'",
                timeout=5000)
            assert page.locator("#v-source-line").inner_text().strip() == "logs/organe_pouls.log:61-120"

            fenetre = page.evaluate(
                """async () => (await fetch('/api/reports/fenetre?chemin=logs/organe_pouls.log&offset=0&limit=20')).json()""")
            assert len(fenetre["lignes"]) == 20 and fenetre["a_suite"] is True, fenetre
            assert fenetre["lignes"][0]["numero"] == 1 and fenetre["lignes"][-1]["numero"] == 20
            page.wait_for_timeout(200)
        finally:
            nav.close()

    assert not erreurs, f"{len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])

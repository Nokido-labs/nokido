# -*- coding: utf-8 -*-
"""NR E (23/11) : chaque service DEAD de /dashboard/diag dit POURQUOI.

Defaut constate : la page affichait `DEAD CRITICAL: <nom>` et une colonne
`status`, jamais la cause. Un lecteur ne pouvait donc pas distinguer un arret
VOULU par l'owner, une dependance bloquee, un crash et un sommeil volontaire :
quatre realites differentes reduites au meme mot DEAD (constitution semantique
`BLOQUE_PAR_DEPENDANCE != DEAD`, `UNKNOWN != NO`).

Ce NR EXECUTE la vraie app FastAPI du web hub (middlewares, CSP, auth) sur un
port ephemere et ouvre /dashboard/diag dans Chromium headless. Les deux sources
sont doublees en process (`_diagnose`, `_faits`) : aucun service reel n'est
sonde, aucun superviseur n'est redemarre. Il exige :
  - 0 erreur console / 0 exception de page ;
  - 4 causes distinctes, VISIBLES dans le tableau, une par daemon DEAD ;
  - la source fichier:line de chaque cause affichee ;
  - une cause non mesurable rend « — » + raison, jamais un faux 0.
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

# Quatre DEAD, quatre causes differentes, aucune ambiguity.
DEAD = {
    "embed_auto_trigger": {"age_s": 90001, "status": "DEAD", "critical": True, "optional": False},
    "graph_explorer": {"age_s": 80000, "status": "DEAD", "critical": False, "optional": False},
    "llama_keeper": {"age_s": 70000, "status": "DEAD", "critical": True, "optional": False},
    "veille_daemon": {"age_s": 60000, "status": "DEAD", "critical": False, "optional": True},
}
FAITS = {
    "embed_auto_trigger": {
        "service": "NokidoEmbedTrigger",
        "disabled": True,
        "detail_disabled": "MODE SAUVEGARDE 2026-09-05 (owner)",
        "source_disabled": "proxy_deno/core/services.toml:886",
    },
    "graph_explorer": {
        "service": "NokidoGraph",
        "disabled": False,
        "dep_bloquee": "port 7474 sans reponse, aucun drapeau d'intention frais",
        "source_dep": "proxy_deno/core/services.toml:887 + proxy_deno/core/supervisor_intention.ts:11",
    },
    "llama_keeper": {
        "service": "NokidoLlamaKeeper",
        "disabled": False,
        "statut": "stopped",
        "crash": "last_exit_code=1, 10 restarts en 1h (quarantaine)",
        "source_crash": ":8765/supervisor/status via app/forge_health_diagnostic.py:610",
    },
    "veille_daemon": {
        "service": "NokidoVeille",
        "disabled": False,
        "statut": "sleeping",
        "source_statut": ":8765/supervisor/status via app/forge_health_diagnostic.py:610",
    },
}
ATTENDU = {
    "embed_auto_trigger": ("Choix owner", "proxy_deno/core/services.toml:886"),
    "graph_explorer": ("Dépendance bloquée", "proxy_deno/core/supervisor_intention.ts:11"),
    "llama_keeper": ("Crash", "app/forge_health_diagnostic.py:610"),
    "veille_daemon": ("Sommeil volontaire", "app/forge_health_diagnostic.py:610"),
}


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --------------------------------------------------------------------- pur (contrat de non-confusion)
def test_les_quatre_causes_ne_se_confondent_pas():
    from app.web_hub.diag_causes import classer_cause

    vus = {nom: classer_cause(nom, faits)["libelle"] for nom, faits in FAITS.items()}
    assert vus == {
        "embed_auto_trigger": "Choix owner",
        "graph_explorer": "Dépendance bloquée",
        "llama_keeper": "Crash",
        "veille_daemon": "Sommeil volontaire",
    }, vus
    assert len(set(vus.values())) == 4, "deux realites differentes rendent la meme cause"


def test_cause_non_mesuree_dit_une_raison_pas_un_faux_zero():
    from app.web_hub.diag_causes import classer_cause

    c = classer_cause("organe_sans_source", {"statut": "stopped"})
    assert c["libelle"] == "—", c
    assert "cause non mesurée" in c["detail"], c
    assert "stopped" in c["detail"], c


# --------------------------------------------------------------------- execution reelle
@pytest.fixture()
def portail(monkeypatch):
    """La vraie app, sources doublees, session de test, sur un port ephemere."""
    uvicorn = pytest.importorskip("uvicorn")
    from app.web_hub import app as web_app
    from app.web_hub import auth as wa
    from app.web_hub import dashboard_diag_htmx as diag
    from app.web_hub import service_intention as si

    cfg = wa.AuthConfig(enabled=True, admin_token="nr-e-admin-token" * 4,
                        jwt_secret="nr-e-jwt-secret" * 4, jwt_ttl_s=600,
                        fail_closed=False)
    monkeypatch.setattr(web_app, "AUTH_CFG", cfg)
    monkeypatch.setattr(si, "list_services_status", lambda *a, **k: [])
    monkeypatch.setattr(diag, "_diagnose", lambda: {
        "total": len(DEAD),
        "counts": {"FRESH": 0, "OK": 0, "STALE": 0, "DEAD": len(DEAD)},
        "critical_dead": [n for n, i in DEAD.items() if i.get("critical")],
        "stale_critical": [],
        "optional_dead": [n for n, i in DEAD.items() if i.get("optional")],
        "timestamp": "2026-11-23T21:40:00+00:00",
        "heartbeats": dict(DEAD),
    })
    monkeypatch.setattr(diag, "_faits", lambda: dict(FAITS))
    jeton = wa.issue_token(cfg, subject="nr-e-diag")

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


def test_diag_execute_montre_pourquoi_chaque_dead(portail):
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

            rep = page.goto(base + "/dashboard/diag", wait_until="load")
            assert rep is not None and rep.status == 200, rep and rep.status
            csp = rep.headers.get("content-security-policy", "")
            assert csp and "unsafe-eval" not in csp, csp

            # Le tableau est servi par le fragment HTMX : on attend l'EFFET, pas le source.
            try:
                page.wait_for_function(
                    "() => document.querySelectorAll('#diag-content tbody tr').length >= 4",
                    timeout=10000)
            except sync_api.TimeoutError:
                pytest.fail("tableau diag jamais rendu (HTMX inerte) ; erreurs console "
                            f"({len(erreurs)}) : " + " | ".join(erreurs[:5]))

            vus = {}
            for nom, (libelle, source) in ATTENDU.items():
                ligne = page.locator("#diag-content tbody tr", has_text=nom)
                assert ligne.count() == 1, f"daemon {nom} absent du tableau"
                cellule = ligne.locator("td").nth(4).inner_text().strip()
                assert libelle in cellule, f"{nom}: cause attendue {libelle!r}, cellule {cellule!r}"
                assert source in cellule, f"{nom}: source {source!r} absente de {cellule!r}"
                vus[nom] = libelle

            assert len(set(vus.values())) == 4, f"causes confondues : {vus}"
            # Les alertes critiques portent AUSSI la cause, pas seulement le nom.
            alertes = page.locator("#diag-content").inner_text()
            assert "Choix owner" in alertes and "Crash" in alertes, alertes[:500]
            page.wait_for_timeout(300)
        finally:
            nav.close()

    assert not erreurs, f"{len(erreurs)} erreur(s) console :\n" + "\n".join(erreurs[:10])


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))

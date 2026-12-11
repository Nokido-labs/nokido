# -*- coding: utf-8 -*-
"""NR (23/11, section C) : /anatomy capteurs reels (reseau, pouls, compteurs) et « sans emetteur » = INCONNU.

Verifie :
1. Les capteurs reels existants (journal reseau/audit, pouls .heartbeat & trace_spine,
   compteurs rag_snapshot/vitals_history) reduisent le nombre d'organes sans capteur
   bien en dessous de 21.
2. Un organe sans aucun emetteur reel reste dit « sans emetteur » (`INCONNU`,
   `trafic=None`), jamais un faux `0`.
3. Distinction entre capteur calme (`0` observe par un emetteur vivant/present),
   capteur actif (`mesure`), et fichier residuel perime (> 24 h) ; aucun scan SQLite
   de `embeddings.db`.
4. Execution reelle de `/anatomy` dans Chromium headless (Playwright) : 0 erreur console,
   etat `mesure` / `calme` / `INCONNU` (`sans emetteur`) visible dans le DOM, aucun
   faux `0` sur un organe sans emetteur, et aucun debordement horizontal.
"""
from __future__ import annotations

import json
import os
import socket
import sqlite3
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

import forge_anatomy_state as fas  # noqa: E402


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


def _ecrire_hb(sandbox: Path, nom: str, ts_epoch: float, extra: dict | None = None) -> None:
    payload = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ts_epoch)), "pid": 1234}
    if extra:
        payload.update(extra)
    (sandbox / f"{nom}.heartbeat").write_text(json.dumps(payload), encoding="utf-8")


def _configurer_capteurs_reels(monkeypatch, tmp_path: Path) -> Path:
    """Monte un environnement isole avec les 3 familles de capteurs reels."""
    sb = tmp_path / "sandbox"
    sb.mkdir(parents=True, exist_ok=True)
    now = time.time()

    # 1. Pouls (.heartbeat) existants pour plusieurs organes
    for nom in (
        "hub",
        "autonomous_loops",
        "hot_folder",
        "idle_watchdog",
        "inspector",
        "skill_curator",
        "acp_worker",
        "llama_keeper",
        "hebbian_linker",
        "gate_consumer",
        "qdrant_sync_daemon",
        "trace_sidecar",
    ):
        _ecrire_hb(sb, nom, now - 10)

    # Pouls afferent dans trace_spine.jsonl
    (sb / "trace_spine.jsonl").write_text(
        "\n".join([
            json.dumps({"producteur": "NokidoNetcfgMCP", "ts": now - 12, "organe": "SNC/peripherique"}),
            json.dumps({"producteur": "NokidoDenoWebHub", "ts": now - 15, "organe": "SNC/bus"}),
            json.dumps({"producteur": "NokidoOpenAIProxy", "ts": now - 18, "organe": "metabolisme/ingress"}),
        ]) + "\n",
        encoding="utf-8",
    )

    # 2. Compteurs : vitals_history.jsonl + snapshot RAG frais
    (sb / "vitals_history.jsonl").write_text(
        json.dumps({
            "ts": now - 8,
            "q8766": 14.0,
            "q8099": 3.0,
            "q11434": 2.0,
            "q8100": 5.0,
            "bev": 4.0,
            "ipd": 0.0,
            "cgo": 0.0,
        }) + "\n",
        encoding="utf-8",
    )
    (sb / "inspector_snapshot.json").write_text(
        json.dumps({"ts": now - 10, "ports_down": 0}),
        encoding="utf-8",
    )

    monkeypatch.setattr(fas, "_SANDBOX", sb)
    monkeypatch.setattr(fas, "_LESSONS", tmp_path / "lessons_missing.md")

    import nokido_agent.app.forge_audit_log as AL
    import nokido_agent.app.forge_memory_availability as FMA
    import nokido_agent.app.forge_network_logger as NL

    iso = time.strftime("%Y-%m-%dT%H:%M:%S")
    monkeypatch.setattr(AL, "query_recent", lambda limit=800: [
        {"ts": now - 5, "action": "POST /mcp", "target": "/mcp", "agent": "CLAUDE"},
        {"ts": now - 6, "action": "provider:groq", "target": "ask", "agent": "HUB"},
    ])
    monkeypatch.setattr(NL, "net_history", lambda limit=800: [
        {"ts": iso, "tool": "rag", "direction": "IN", "agent": "CLAUDE"},
        {"ts": iso, "tool": "memory", "direction": "IN", "agent": "CLAUDE"},
        {"ts": iso, "tool": "crawl", "direction": "IN", "agent": "CLAUDE"},
        {"ts": iso, "tool": "membrane", "direction": "IN", "agent": "CLAUDE"},
        {"ts": iso, "tool": "query", "direction": "IN", "agent": "CLAUDE"},
        {"ts": iso, "tool": "tool_scope", "direction": "IN", "agent": "CLAUDE"},
    ])
    monkeypatch.setattr(FMA, "snapshot", lambda *a, **k: {
        "frais": True,
        "total": 1200,
        "vector_pending": 50,
        "age_s": 25.0,
        "raison": "",
    })
    monkeypatch.setattr(fas, "_hormones_active", lambda: {"adrenaline": 0.0, "cortisol": 0.0, "dopamine": 0.0})
    return sb


def test_compte_capteurs_reels_reduit_sans_emetteur_et_garde_inconnu(monkeypatch, tmp_path):
    """Les capteurs reels reduisent drastiquement les sans-emetteur tout en gardant INCONNU."""
    _configurer_capteurs_reels(monkeypatch, tmp_path)

    state = fas.get_anatomy_state(window_seconds=120)
    assert "capteurs_par_organe" in state, "get_anatomy_state doit exposer capteurs_par_organe"
    caps = state["capteurs_par_organe"]
    assert set(caps.keys()) == set(state["organs"].keys())

    sans_emetteur = [k for k, v in caps.items() if v.get("etat") == "sans_emetteur"]
    mesures = [k for k, v in caps.items() if v.get("etat") in ("mesure", "calme")]

    # Avant correctif : 21 organes sans capteur. Apres branchement : majorite mesuree, minorite sans emetteur.
    assert len(sans_emetteur) <= 4, f"Trop d'organes sans emetteur malgre les capteurs reels : {sans_emetteur}"
    assert len(mesures) >= 16, f"Pas assez d'organes branches sur les capteurs reels : {mesures}"

    # Organes sans aucun emetteur reel -> INCONNU, jamais un faux 0.
    for org_muet in ("cerebellum", "rag_qualify", "silo_recon"):
        c = caps[org_muet]
        assert c["etat"] == "sans_emetteur", (org_muet, c)
        assert c["mesure"] == "INCONNU", (org_muet, c)
        assert c["trafic"] is None, f"{org_muet} ne doit jamais afficher un faux 0 : {c}"


def test_organe_sans_emetteur_ne_rend_jamais_un_faux_zero(monkeypatch, tmp_path):
    """Aucun emetteur present -> tous les organes restent INCONNU (trafic=None), jamais 0."""
    sb = tmp_path / "sandbox_vide"
    sb.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(fas, "_SANDBOX", sb)
    monkeypatch.setattr(fas, "_LESSONS", tmp_path / "lessons_missing.md")

    import nokido_agent.app.forge_audit_log as AL
    import nokido_agent.app.forge_memory_availability as FMA
    import nokido_agent.app.forge_network_logger as NL

    monkeypatch.setattr(AL, "query_recent", lambda limit=800: [])
    monkeypatch.setattr(NL, "net_history", lambda limit=800: [])
    monkeypatch.setattr(FMA, "snapshot", lambda *a, **k: {
        "frais": False, "total": None, "vector_pending": None, "age_s": None, "raison": "absent",
    })
    monkeypatch.setattr(fas, "_hormones_active", lambda: {})

    state = fas.get_anatomy_state(window_seconds=60)
    caps = state.get("capteurs_par_organe") or {}
    assert len(caps) == len(state["organs"])
    for nom, c in caps.items():
        assert c["etat"] == "sans_emetteur", (nom, c)
        assert c["mesure"] == "INCONNU", (nom, c)
        assert c["trafic"] is None, f"Faux zero sur {nom} sans emetteur : {c}"
    resume = state.get("capteurs_resume") or {}
    assert resume.get("sans_emetteur") == len(state["organs"])
    assert resume.get("mesures") == 0


def test_capteurs_pouls_calme_et_residu_perime_sans_scan_rag(monkeypatch, tmp_path):
    """Distingue capteur calme (0 reel), pouls vivant, residu perime (>24h -> INCONNU), sans ouvrir embeddings.db."""
    sb = tmp_path / "sandbox_mix"
    sb.mkdir(parents=True, exist_ok=True)
    now = time.time()

    # Heartbeat ancien (> window_seconds=60, mais < 24h) -> capteur present et calme (0 req)
    _ecrire_hb(sb, "hot_folder", now - 900)
    # Heartbeat residuel tres ancien (> 24h) -> ne doit PAS etre compte comme emetteur actif
    _ecrire_hb(sb, "lmstudio_keeper", now - 100_000)

    # Vitals avec ipd=0.0 (compteur reel a zero -> calme) et q8099=4.0 (actif -> mesure)
    (sb / "vitals_history.jsonl").write_text(
        json.dumps({"ts": now - 10, "ipd": 0.0, "q8099": 4.0}) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(fas, "_SANDBOX", sb)
    monkeypatch.setattr(fas, "_LESSONS", tmp_path / "lessons_missing.md")

    import nokido_agent.app.forge_audit_log as AL
    import nokido_agent.app.forge_memory_availability as FMA
    import nokido_agent.app.forge_network_logger as NL

    monkeypatch.setattr(AL, "query_recent", lambda limit=800: [])
    monkeypatch.setattr(NL, "net_history", lambda limit=800: [])
    monkeypatch.setattr(FMA, "snapshot", lambda *a, **k: {
        "frais": False, "total": None, "vector_pending": None, "age_s": None, "raison": "absent",
    })
    monkeypatch.setattr(fas, "_hormones_active", lambda: {})

    orig_connect = sqlite3.connect

    def _garde_embeddings(db, *a, **k):
        if "embeddings" in str(db).lower():
            raise AssertionError(f"Ouverture interdite de {db} depuis /api/anatomy/state")
        return orig_connect(db, *a, **k)

    monkeypatch.setattr(sqlite3, "connect", _garde_embeddings)

    state = fas.get_anatomy_state(window_seconds=60)
    caps = state["capteurs_par_organe"]

    assert caps["ingest"]["etat"] == "calme", caps["ingest"]
    assert caps["ingest"]["trafic"] == 0, caps["ingest"]
    assert caps["inspector"]["etat"] == "calme", caps["inspector"]
    assert caps["brain_worker"]["etat"] == "mesure", caps["brain_worker"]
    # Residu > 24h pour ollama -> reste sans_emetteur (INCONNU)
    assert caps["ollama"]["etat"] == "sans_emetteur", caps["ollama"]
    assert caps["ollama"]["trafic"] is None, caps["ollama"]


def test_pouls_et_instantane_illisibles_ni_crash_ni_faux_calme(monkeypatch, tmp_path):
    """Gate recidive c50692e9b : chemins d'erreur qualifies. Un pouls ou un instantane en cours d'ecriture (JSON
    coupe) = capteur ABSENT ce tour : l'etat ne leve pas (1re version : NameError sur un logger local a une autre
    fonction) et l'organe ne se lit pas « calme »."""
    sb = tmp_path / "sandbox_illisible"
    sb.mkdir(parents=True, exist_ok=True)
    (sb / "hot_folder.heartbeat").write_text('{"timestamp": 17', encoding="utf-8")
    (sb / "inspector_snapshot.json").write_text('{"ts": ', encoding="utf-8")
    monkeypatch.setattr(fas, "_SANDBOX", sb)
    monkeypatch.setattr(fas, "_LESSONS", tmp_path / "lessons_missing.md")

    import nokido_agent.app.forge_audit_log as AL
    import nokido_agent.app.forge_memory_availability as FMA
    import nokido_agent.app.forge_network_logger as NL

    monkeypatch.setattr(AL, "query_recent", lambda limit=800: [])
    monkeypatch.setattr(NL, "net_history", lambda limit=800: [])
    monkeypatch.setattr(FMA, "snapshot", lambda *a, **k: {
        "frais": False, "total": None, "vector_pending": None, "age_s": None, "raison": "absent",
    })
    monkeypatch.setattr(fas, "_hormones_active", lambda: {})
    caps = fas.get_anatomy_state(window_seconds=60)["capteurs_par_organe"]
    assert caps["ingest"]["etat"] != "calme", caps["ingest"]
    assert caps["inspector"]["etat"] != "calme", caps["inspector"]


_ATLAS_INJECTE = {
    "etat": "OK", "source": "docs/architecture/call_graph.ir.json", "genere_ts": 0,
    "directs": [{"from": "llm_router", "to": "ollama", "module_partage_par": [],
                 "niveaux": {"STATIC_AST": {"n": 1, "ex": "app/forge_llm_router.py:1099"}}}],
    "recensement": [{"from": "Cognition/Agentique", "to": "Memoire (hippocampe/RAG)",
                     "niveaux": {"OBSERVED": {"n": 3, "ex": "app/forge_x.py:12"}},
                     "points_from": ["llm_router"], "points_to": ["rag_cortex"]}],
}


def test_anatomy_ui_greffe_atlas_directs_recensement_et_absent(monkeypatch, tmp_path):
    """Greffe atlas (choix owner 07/12 « Directs + couche recensement ») executee dans Chromium : un lien direct
    trace dans le SVG et clic -> preuve fichier:ligne ; la couche recensement est une LISTE hors du SVG (jamais
    projetee sur les points) ; atlas ABSENT = dit, jamais lu « aucun lien ». 0 erreur console, pas de debordement."""
    uvicorn = pytest.importorskip("uvicorn")
    sync_api = pytest.importorskip("playwright.sync_api")
    _configurer_capteurs_reels(monkeypatch, tmp_path)
    from app.web_hub import app as web_app
    from app.web_hub import auth as wa

    monkeypatch.setattr(web_app, "AUTH_CFG", wa.AuthConfig(
        enabled=True, admin_token="c8766" * 8, jwt_secret=b"section-c-anatomy-8766" * 3, jwt_ttl_s=600,
        fail_closed=False))
    port = _port_libre()
    serveur = uvicorn.Server(uvicorn.Config(web_app.app, host="127.0.0.1", port=port, log_level="warning",
                                            lifespan="off"))
    fil = threading.Thread(target=serveur.run, daemon=True)
    fil.start()
    atlas = {"valeur": _ATLAS_INJECTE}

    def _injecter(route):
        rep = route.fetch()
        data = rep.json()
        data["liens_atlas"] = atlas["valeur"]
        route.fulfill(response=rep, json=data)

    try:
        limite = time.monotonic() + 20
        while not serveur.started and time.monotonic() < limite:
            time.sleep(0.05)
        assert serveur.started, "uvicorn n'a pas demarre en 20 s"
        with sync_api.sync_playwright() as pw:
            nav = _lancer_chromium(pw)
            try:
                ctx = nav.new_context(viewport={"width": 1280, "height": 800})
                try:
                    page = ctx.new_page()
                    erreurs: list[str] = []
                    page.on("console", lambda m: erreurs.append("console: " + m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))
                    page.route("**/api/anatomy/state*", _injecter)
                    rep = page.goto(f"http://127.0.0.1:{port}/anatomy", wait_until="load")
                    assert rep is not None and rep.status == 200
                    try:
                        page.wait_for_function("() => document.querySelectorAll('#atlas-liens line').length === 1",
                                               timeout=15000)
                    except sync_api.TimeoutError as e:
                        raise AssertionError("lien direct jamais trace ; erreurs page : %s ; etat : %r" % (
                            erreurs, page.text_content("#atlas-etat"))) from e
                    page.dispatch_event("#atlas-liens line", "click")
                    diag = page.evaluate("""() => ({
                        preuve: document.getElementById('atlas-preuve')?.textContent || '',
                        recs: [...document.querySelectorAll('#atlas-recensement .atlas-rec')].map(e => e.textContent),
                        recDansSvg: !!document.querySelector('#anatomy-svg #atlas-recensement'),
                        etat: document.getElementById('atlas-etat')?.textContent || '',
                        scrollW: document.documentElement.scrollWidth,
                        clientW: document.documentElement.clientWidth,
                    })""")
                    assert "app/forge_llm_router.py:1099" in diag["preuve"] and "STATIC_AST" in diag["preuve"], diag
                    assert len(diag["recs"]) == 1 and "llm_router" in diag["recs"][0], diag
                    assert not diag["recDansSvg"], "la couche recensement ne doit pas vivre dans la silhouette"
                    page.dispatch_event("#atlas-recensement .atlas-rec", "click")
                    assert "rag_cortex" in page.text_content("#atlas-preuve")
                    assert diag["scrollW"] <= diag["clientW"], diag
                    atlas["valeur"] = {"etat": "ABSENT", "directs": [], "recensement": [],
                                       "raison": "call_graph.ir.json absent"}
                    page.reload(wait_until="load")
                    page.wait_for_function(
                        "() => (document.getElementById('atlas-etat')?.textContent || '').includes('ABSENT')",
                        timeout=15000)
                    assert page.eval_on_selector_all("#atlas-liens line", "els => els.length") == 0
                    assert not erreurs, "Erreurs console/page sur /anatomy :\n" + "\n".join(erreurs)
                finally:
                    ctx.close()
            finally:
                nav.close()
    finally:
        serveur.should_exit = True
        fil.join(timeout=10)


def test_anatomy_ui_execute_chromium_capteurs_et_inconnu(monkeypatch, tmp_path):
    """Execution reelle de /anatomy dans Chromium headless : 0 erreur console, capteurs mesures + INCONNU visibles."""
    uvicorn = pytest.importorskip("uvicorn")
    sync_api = pytest.importorskip("playwright.sync_api")

    sb = _configurer_capteurs_reels(monkeypatch, tmp_path)
    # Laisser guardian avec un pouls calme (> 300s, < 24h) pour verifier l'etat calme dans le DOM
    _ecrire_hb(sb, "skill_curator", time.time() - 900)

    from app.web_hub import app as web_app
    from app.web_hub import auth as wa

    cfg = wa.AuthConfig(
        enabled=True,
        admin_token="c8766" * 8,
        jwt_secret=b"section-c-anatomy-8766" * 3,
        jwt_ttl_s=600,
        fail_closed=False,
    )
    monkeypatch.setattr(web_app, "AUTH_CFG", cfg)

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
    try:
        limite = time.monotonic() + 20
        while not serveur.started and time.monotonic() < limite:
            time.sleep(0.05)
        assert serveur.started, "uvicorn n'a pas demarre en 20 s"

        with sync_api.sync_playwright() as pw:
            nav = _lancer_chromium(pw)
            try:
                ctx = nav.new_context(viewport={"width": 1280, "height": 800})
                try:
                    page = ctx.new_page()
                    erreurs: list[str] = []
                    page.on(
                        "console",
                        lambda m: erreurs.append("console: " + m.text)
                        if (m.type == "error" or (m.type == "warning" and "Alpine" in m.text))
                        else None,
                    )
                    page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))

                    rep = page.goto(f"http://127.0.0.1:{port}/anatomy", wait_until="load")
                    assert rep is not None and rep.status == 200
                    page.wait_for_function(
                        "() => document.querySelectorAll('#legend .organ-row').length === 22",
                        timeout=15000,
                    )
                    page.wait_for_timeout(150)

                    diag = page.evaluate(
                        """() => {
                            const legend = document.getElementById('legend');
                            const rows = [...legend.querySelectorAll('.organ-row')].map(el => ({
                                name: el.getAttribute('data-organ') || '',
                                text: el.textContent || '',
                                compte: (el.querySelector('.compte')?.textContent || '').trim(),
                            }));
                            return {
                                legendText: legend.innerText || '',
                                rows,
                                mesuresSvg: document.querySelectorAll('#organs .organ.mesure').length,
                                calmesSvg: document.querySelectorAll('#organs .organ.calme').length,
                                sansCapSvg: document.querySelectorAll('#organs .organ.sans-capteur').length,
                                docScrollW: document.documentElement.scrollWidth,
                                docClientW: document.documentElement.clientWidth,
                            };
                        }"""
                    )

                    assert not erreurs, "Erreurs console/page sur /anatomy :\n" + "\n".join(erreurs)
                    assert diag["mesuresSvg"] >= 15, f"Trop peu d'organes mesures dans le SVG : {diag}"
                    assert diag["calmesSvg"] >= 1, f"Etat calme absent du SVG : {diag}"
                    assert diag["sansCapSvg"] <= 4, f"Trop d'organes sans capteur dans le SVG : {diag}"
                    assert "INCONNU" in diag["legendText"], "La legende doit afficher INCONNU pour les sans-emetteur"
                    assert "21 organe" not in diag["legendText"], "Ne doit plus afficher 21 organes sans capteur"
                    assert diag["docScrollW"] <= diag["docClientW"], (
                        f"Debordement horizontal /anatomy: {diag['docScrollW']} > {diag['docClientW']}"
                    )
                finally:
                    ctx.close()
            finally:
                nav.close()
    finally:
        serveur.should_exit = True
        fil.join(timeout=10)

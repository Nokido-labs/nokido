# -*- coding: utf-8 -*-
"""NR (consigne ui_lot_owner_20261123_soir, section K) : /swarm, /forge/debate, /acp EXECUTES.

Chromium headless (Playwright) sur le vrai web_hub servi par uvicorn, port ephemere :
  /swarm        menu REEL des participants (etat mesure provider_scores via
                forge_debate_job.preflight_providers), role par participant, et le
                clic « Lancer » relaie au hub les `roles` CHOISIS (pas les defauts) ;
  /forge/debate participants + role, tours, critere d'arret, juge -> parametres
                transmis tels quels au worker deporte ; style :8766 ;
  /acp          aucune demo : etat du worker ACP (pouls), permissions en attente
                (decidables) ET decidees, sessions ACP reelles (journal du routeur,
                etat ouverte/fermee), journal brut masque, taches AGY hors ACP.
0 erreur console partout. Complement sans navigateur : `run_debate` honore le juge
et le critere d'arret, et le worker deporte les transmet.
"""
from __future__ import annotations

import asyncio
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
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"C:/nokido/ms-playwright")
os.environ.setdefault("LAFORGE_JTI_PERSIST", "0")


def _faux_preflight(frais_s: float = 86400.0) -> dict:
    """Forme EXACTE de forge_debate_job.preflight_providers (lisible/raison/eligibles/detail)."""
    detail = [
        {"provider": "groq", "etat": "ELIGIBLE", "statut": "ok", "grade": "A", "ttft_ms": 210, "age_s": 120.0, "motif": None},
        {"provider": "cerebras", "etat": "ELIGIBLE", "statut": "ok", "grade": "B", "ttft_ms": 340, "age_s": 300.0, "motif": None},
        {"provider": "gemini_cli", "etat": "INCONNU", "statut": "ok", "grade": None, "ttft_ms": None,
         "age_s": 400000.0, "motif": "mesure perimee (111 h)"},
    ]
    return {"lisible": True, "raison": None, "eligibles": detail[:2], "detail": detail}


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _lancer_chromium(pw):
    refus = []
    for canal in (None, "chrome", "msedge"):
        try:
            return pw.chromium.launch(headless=True, channel=canal, timeout=25000)
        except Exception as e:  # noqa: BLE001
            refus.append("%s: %s: %s" % (canal or "bundled", type(e).__name__, str(e)[:160]))
    pytest.fail("aucun Chromium lancable -- " + " | ".join(refus))


def _jsonl(path: Path, lignes: list) -> None:
    path.write_text("".join(json.dumps(l) + "\n" for l in lignes), encoding="utf-8")


def _donnees_acp(base: Path) -> dict:
    logs, perms = base / "acp_router", base / "acp_permissions"
    logs.mkdir()
    perms.mkdir()
    _jsonl(logs / "claude-1-111.jsonl", [
        {"ts": 1793979651.7, "session": "claude-1-111", "agent": "claude", "kind": "ouverte", "payload": {"cwd": "acp_claude"}},
        {"ts": 1793979651.8, "session": "claude-1-111", "agent": "claude", "kind": "log",
         "payload": {"msg": "[stderr] [session/create] phase=settings durationMs=45"}},
        {"ts": 1793979652.0, "session": "claude-1-111", "agent": "claude", "kind": "prompt", "payload": {"send": "BONJOUR"}},
        {"ts": 1793979653.0, "session": "claude-1-111", "agent": "claude", "kind": "reponse", "payload": {"output": "Bonjour owner"}},
    ])
    _jsonl(logs / "codex-1-222.jsonl", [
        {"ts": 1793970000.0, "session": "codex-1-222", "agent": "codex", "kind": "ouverte", "payload": {}},
        {"ts": 1793970001.0, "session": "codex-1-222", "agent": "codex", "kind": "fermee", "payload": {}},
    ])
    opts = [{"kind": "allow_once", "name": "Allow", "optionId": "allow"},
            {"kind": "reject_once", "name": "Reject", "optionId": "reject"}]
    (perms / ("a" * 32 + ".json")).write_text(json.dumps({
        "id": "a" * 32, "session": "claude-1-111", "agent": "claude", "ts": 1793979652.5,
        "request": {"toolCall": {"title": "mcp__nokido__governed_edit", "rawInput": {"path": "x.txt"}}},
        "options": opts, "etat": "EN_ATTENTE"}), encoding="utf-8")
    (perms / ("b" * 32 + ".json")).write_text(json.dumps({
        "id": "b" * 32, "session": "claude-1-111", "agent": "claude", "ts": 1793900000.0,
        "request": {"toolCall": {"title": "mcp__nokido__run"}}, "options": opts,
        "etat": "DECIDE", "decision": {"outcome": "selected", "optionId": "allow"}}), encoding="utf-8")
    db = base / "tasks.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, status TEXT, result TEXT, "
                "created_at TEXT, updated_at TEXT, job_id TEXT, reaffectations INTEGER)")
    con.execute("INSERT INTO tasks VALUES ('t1','tache agy','ANTIGRAVITY','done','fait','1000','1005','job_agy1',0)")
    con.commit()
    con.close()
    hb = base / "acp_worker.heartbeat"
    hb.write_text(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "pid": 4536,
                              "jobs_en_vol": 0, "sessions": 1}), encoding="utf-8")
    return {"logs": logs, "perms": perms, "db": db, "hb": hb}


@pytest.fixture(scope="module")
def portail(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    sync_api = pytest.importorskip("playwright.sync_api")
    import httpx

    mp = pytest.MonkeyPatch()
    captures: dict = {"hub": [], "debat": []}
    try:
        from app.web_hub import acp_views
        from app.web_hub import app as web_app
        from app.web_hub import auth as wa
        from app.web_hub import service_intention as si
        from app.web_hub import swarm_debat_acp_vues as vues
        from app.web_hub import wired_routes

        base = tmp_path_factory.mktemp("section_k")
        reflex = base / "reflexion.jsonl"
        reflex.write_text('{"kind":"connected","data":{}}\n', encoding="utf-8")
        mp.setattr(wired_routes, "_REFLEX_LOG", reflex)
        mp.setattr(si, "list_services_status", lambda *a, **k: [])
        mp.setattr(vues, "_preflight", _faux_preflight)

        async def faux_hub_post(route, payload, timeout=120.0):
            captures["hub"].append({"route": route, "payload": payload})
            return httpx.Response(200, json={"ok": True, "lance": True})

        mp.setattr(wired_routes, "_hub_post", faux_hub_post)

        def faux_debat(req_f, out_f, timeout_s):
            p = json.loads(Path(req_f).read_text(encoding="utf-8"))
            captures["debat"].append(p)
            parts = p.get("participants") or []
            res = {"mode": "text-cloud", "rounds": p.get("rounds"), "verdict": "ADOPTE",
                   "arret": p.get("arret"), "juge": p.get("juge"), "tours_joues": 1,
                   "transcript": [{"name": x["nom"], "provider": x["provider"], "ok": True,
                                   "text": "AXE: seuil | admis | mesure"} for x in parts],
                   "synthesis": "consensus mesure", "captured_intents": []}
            Path(out_f).write_text(json.dumps(res), encoding="utf-8")
            import subprocess
            return subprocess.CompletedProcess(args=[], returncode=0, stdout="OK", stderr="")

        mp.setattr(wired_routes, "_executer_debat", faux_debat, raising=False)

        d = _donnees_acp(base)
        mp.setattr(acp_views, "LOG_DIR", d["logs"])
        mp.setattr(acp_views, "PERMISSIONS_DIR", d["perms"])
        mp.setattr(acp_views, "TASKS_DB", d["db"])
        mp.setattr(acp_views, "WORKER_HEARTBEAT", d["hb"], raising=False)

        cfg = wa.AuthConfig(enabled=True, admin_token="k" * 40, jwt_secret=b"section-k-swarm-debat-acp" * 2,
                            jwt_ttl_s=600, fail_closed=False)
        mp.setattr(web_app, "AUTH_CFG", cfg)
        jeton = wa.issue_token(cfg, subject="nr-section-k")
        port = _port_libre()
        serveur = uvicorn.Server(uvicorn.Config(web_app.app, host="127.0.0.1", port=port,
                                                log_level="warning", lifespan="off"))
        fil = threading.Thread(target=serveur.run, daemon=True)
        fil.start()
        limite = time.monotonic() + 20
        while not serveur.started and time.monotonic() < limite:
            time.sleep(0.05)
        assert serveur.started, "uvicorn n'a pas demarre en 20 s"
        with sync_api.sync_playwright() as pw:
            nav = _lancer_chromium(pw)
            try:
                yield f"http://127.0.0.1:{port}", jeton, wa._COOKIE_NAME, nav, captures
            finally:
                nav.close()
                serveur.should_exit = True
                fil.join(timeout=10)
    finally:
        mp.undo()


def _page(portail):
    base, jeton, cookie, nav, captures = portail
    erreurs: list = []
    ctx = nav.new_context(viewport={"width": 1280, "height": 800})
    ctx.add_cookies([{"name": cookie, "value": jeton, "url": base}])
    page = ctx.new_page()
    page.on("console", lambda m: erreurs.append("console: " + m.text)
            if (m.type == "error" or (m.type == "warning" and "Alpine" in m.text)) else None)
    page.on("pageerror", lambda e: erreurs.append("pageerror: " + str(e)))
    return base, ctx, page, erreurs, captures


_STYLE_JS = """() => {
  const r = getComputedStyle(document.documentElement), b = getComputedStyle(document.body);
  return {css: !!document.querySelector('link[href*="/static/nokido.css"]'),
          nav: !!document.getElementById('nokido-nav-aside'),
          bg0: r.getPropertyValue('--bg-0').trim().toLowerCase(),
          purple: r.getPropertyValue('--purple').trim().toLowerCase(),
          bodyBg: b.backgroundColor, bodyColor: b.color,
          sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth};
}"""


def _style_8766(page, route):
    s = page.evaluate(_STYLE_JS)
    assert s["css"] and s["nav"], f"{route} sans nokido.css / menu commun : {s}"
    assert s["bg0"] == "#0c0a13" and s["purple"] == "#774aff", f"{route} jetons :8766 absents : {s}"
    assert s["bodyBg"] == "rgb(12, 10, 19)", f"{route} fond non :8766 : {s['bodyBg']}"
    assert s["bodyColor"] == "rgb(237, 235, 244)", f"{route} texte non :8766 : {s['bodyColor']}"
    assert s["sw"] <= s["cw"], f"{route} debordement horizontal {s['sw']} > {s['cw']}"


def test_swarm_menu_de_participants_mesure_et_roles_choisis_relayes(portail):
    base, ctx, page, erreurs, captures = _page(portail)
    try:
        captures["hub"].clear()
        assert page.goto(base + "/swarm", wait_until="load").status == 200
        page.wait_for_function("() => document.querySelectorAll('#participants input[type=checkbox]').length === 3",
                               timeout=15000)
        menu = page.locator("#participants").inner_text()
        for attendu in ("groq", "cerebras", "gemini_cli", "ELIGIBLE", "INCONNU", "mesure perimee"):
            assert attendu in menu, f"menu participants sans {attendu!r} : {menu!r}"
        coches = page.evaluate("() => [...document.querySelectorAll('#participants input[type=checkbox]')]"
                               ".map(c => [c.value, c.checked])")
        assert coches == [["groq", True], ["cerebras", True], ["gemini_cli", False]], coches
        # source de la mesure citee
        assert "provider_scores" in page.locator("#participants-source").inner_text()

        page.select_option("#participants select[data-provider=groq]", "REVIEWER")
        page.check("#participants input[value=gemini_cli]")
        page.fill("#task", "Revue du module X")
        page.click("#run")
        page.wait_for_function("() => (document.querySelector('#run-etat')?.textContent || '').includes('lancé')",
                               timeout=15000)
        assert captures["hub"], "aucun relais vers le hub"
        envoi = captures["hub"][-1]
        assert envoi["route"] == "/api/swarm/run"
        assert envoi["payload"]["task"] == "Revue du module X"
        roles = [(r["role"], r["provider"]) for r in envoi["payload"]["roles"]]
        assert roles == [("REVIEWER", "groq"), ("CODER", "cerebras"), ("TESTER", "gemini_cli")], roles
        assert all(r.get("ask") for r in envoi["payload"]["roles"])
        _style_8766(page, "/swarm")
        assert not erreurs, "\n".join(erreurs)
    finally:
        ctx.close()


def test_swarm_relais_refuse_roles_invalides(portail):
    base, ctx, page, erreurs, captures = _page(portail)
    try:
        page.goto(base + "/swarm", wait_until="load")
        r = page.request.post(base + "/api/swarm/run",
                              data=json.dumps({"task": "x", "roles": [{"role": "A", "provider": "groq; rm -rf"}]}),
                              headers={"Content-Type": "application/json"})
        assert r.status == 400, r.status
    finally:
        ctx.close()


def test_debat_parametres_complets_transmis(portail):
    base, ctx, page, erreurs, captures = _page(portail)
    try:
        captures["debat"].clear()
        assert page.goto(base + "/forge/debate", wait_until="load").status == 200
        page.wait_for_function("() => document.querySelectorAll('#participants .dp-row').length === 3",
                               timeout=15000)
        opts = page.evaluate("""() => ({
            rounds: [...document.querySelectorAll('#rounds option')].map(o => o.value),
            arret: [...document.querySelectorAll('#arret option')].map(o => o.value),
            juge: [...document.querySelectorAll('#juge option')].map(o => o.value),
            roles: [...document.querySelectorAll('#participants .dp-row:first-child select.dp-role option')].map(o => o.value),
        })""")
        assert opts["rounds"] == ["1", "2", "3"], opts
        assert set(opts["arret"]) == {"tours_fixes", "consensus"}, opts
        assert opts["juge"][0] == "router" and {"groq", "cerebras"} <= set(opts["juge"]), opts
        assert {"Proposeur", "Analyste", "Sentinelle", "Mesureur"} <= set(opts["roles"]), opts
        assert "INCONNU" in page.locator("#participants").inner_text()

        page.fill("#obj", "Faut-il un seuil de cristallisation ?")
        page.select_option("#rounds", "2")
        page.select_option("#arret", "consensus")
        page.select_option("#juge", "cerebras")
        page.select_option("#participants .dp-row:nth-child(2) select.dp-role", "Sentinelle")
        page.click("[data-testid=debate-submit]")
        page.wait_for_function("() => (document.querySelector('#status')?.textContent || '').includes('Mode')",
                               timeout=15000)
        assert captures["debat"], "aucun debat transmis au worker"
        p = captures["debat"][-1]
        assert p["rounds"] == 2 and p["arret"] == "consensus" and p["juge"] == "cerebras", p
        parts = [(x["nom"], x["provider"]) for x in p["participants"]]
        assert parts == [("Proposeur", "groq"), ("Sentinelle", "cerebras")], parts
        assert all(x["role"] for x in p["participants"])
        statut = page.locator("#status").inner_text()
        assert "juge cerebras" in statut and "1 tour" in statut, statut
        assert page.locator("[data-testid=debate-turn-0]").is_visible()
        _style_8766(page, "/forge/debate")
        assert not erreurs, "\n".join(erreurs)
    finally:
        ctx.close()


def test_acp_reel_sans_demo(portail):
    base, ctx, page, erreurs, captures = _page(portail)
    try:
        assert page.goto(base + "/acp", wait_until="load").status == 200
        page.wait_for_function("() => document.querySelectorAll('#sessions .s').length === 2", timeout=15000)
        page.wait_for_function("() => document.querySelectorAll('#perms .p').length === 1", timeout=15000)
        worker = page.locator("#worker").inner_text()
        assert "1 session" in worker and "vivant" in worker.lower(), worker
        perm = page.locator("#perms .p").inner_text()
        assert "governed_edit" in perm and "claude-1-111" in perm
        assert page.locator("#perms .p button").count() == 3  # Allow, Reject, Refuser
        histo = page.locator("#perms-histo").inner_text()
        assert "DECIDE" in histo and "allow" in histo, histo
        sessions = page.locator("#sessions").inner_text()
        assert "claude-1-111" in sessions and "codex-1-222" in sessions
        assert "FERMEE" in sessions and "NON FERMEE" in sessions, sessions
        assert "BONJOUR" in sessions and "Bonjour owner" in sessions
        assert "[stderr]" not in sessions, "journal brut affiche par defaut"
        assert "agy-job_agy1" not in sessions, "tache AGY melangee aux sessions ACP"
        # section repliee (<details>) : son contenu n'est pas rendu, on lit le DOM
        assert "agy-job_agy1" in (page.locator("#hors-acp").text_content() or "")
        assert "acp op=envoyer" in sessions, "aucun moyen d'utiliser une session ouverte"
        texte = page.locator("body").inner_text().lower()
        assert "démo" not in texte and "demo" not in texte
        _style_8766(page, "/acp")
        assert not erreurs, "\n".join(erreurs)
    finally:
        ctx.close()


def _dans_un_fil(fn):
    """La boucle de Playwright (fixture de module) occupe le fil principal : asyncio.run ailleurs."""
    sortie = {}

    def cible():
        try:
            sortie["v"] = fn()
        except BaseException as e:  # noqa: BLE001
            sortie["e"] = e

    t = threading.Thread(target=cible)
    t.start()
    t.join(60)
    if "e" in sortie:
        raise sortie["e"]
    return sortie.get("v")


def test_run_debate_juge_et_arret_consensus(monkeypatch):
    from nokido_agent.tools import forge_debate_job as D

    appels = []

    async def faux_turn(provider, prompt, max_tokens=520):
        appels.append(provider)
        return "AXE: seuil | admis | mesure", True

    monkeypatch.setattr(D, "_turn", faux_turn)
    monkeypatch.setattr(D, "_rag_context", lambda q: "")
    parts = [("Proposeur", "groq", "r1"), ("Analyste", "cerebras", "r2")]
    res = _dans_un_fil(lambda: asyncio.run(D.run_debate("obj", "c", parts, 3, juge="cerebras", arret="consensus")))
    assert res["tours_joues"] == 1 and res["arret"] == "consensus" and res["juge"] == "cerebras", res
    assert appels == ["groq", "cerebras", "cerebras"], appels  # 2 tours de parole + synthese par le juge
    appels.clear()
    res = _dans_un_fil(lambda: asyncio.run(D.run_debate("obj", "c", parts, 3, arret="tours_fixes")))
    assert res["tours_joues"] == 3 and appels[-1] == "router", (res, appels)


def test_worker_deporte_transmet_juge_et_arret(monkeypatch, tmp_path):
    import forge_debate_run_job as W
    from nokido_agent.tools import forge_debate_job as D

    vu = {}

    async def faux_run(objective, constraint, participants, rounds, latent=False, **kw):
        vu.update(participants=participants, rounds=rounds, **kw)
        return {"mode": "text-cloud", "transcript": []}

    monkeypatch.setattr(D, "run_debate", faux_run)
    monkeypatch.setattr(D, "ecrire_capsule", lambda res, out: "x")
    req, out = tmp_path / "r.json", tmp_path / "o.json"
    req.write_text(json.dumps({"objective": "o", "rounds": 2, "juge": "groq", "arret": "consensus",
                               "participants": [{"nom": "Proposeur", "provider": "groq", "role": "Tu proposes."}]}),
                   encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["x", "--params", str(req), "--out", str(out)])
    _dans_un_fil(W.main)
    assert vu["juge"] == "groq" and vu["arret"] == "consensus", vu
    assert vu["participants"] == [("Proposeur", "groq", "Tu proposes.")], vu

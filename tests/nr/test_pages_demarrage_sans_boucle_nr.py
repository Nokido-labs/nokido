# -*- coding: utf-8 -*-
"""NR — Pages de démarrage /ctf/ et /recon/ sans boucle de redirection ni gel (N8).

Couvre la consigne `nav_n8_pages_demarrage_sans_boucle_20261123` :
  1. Garde JS (`service_demand.js`) : jamais de `window.location.replace` vers l'URL
     courante (même chemin) ; affiche alors le lien « Ouvrir » et un message.
  2. Compteur anti-boucle (`sessionStorage`) : au plus 1 redirection par 10 s.
  3. Cause du gel/bouclage sur `/ctf/` (`data-available="false"` / HTTP 400 `opt_in_required`) :
     aucune rafale de `POST /api/services/intention/heartbeat` (400) ni de polling `/etat`
     sans fin ; pas de double chargement de `service_demand.js` sur `/recon/`.
  4. Serveur (`app/web_hub/app.py`) : tant que le service dort, `/recon/` et `/ctf/`
     servent la page de démarrage N3 ; quand le service est prêt, ils relaient le
     service et ne rendent plus la page de démarrage.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TOML = ROOT / "proxy_deno" / "core" / "services.toml"
SERVICE_DEMAND_JS = ROOT / "app" / "web_hub" / "static" / "service_demand.js"


def _find_node() -> str:
    found = shutil.which("node")
    if found:
        return found
    win_default = Path(r"C:\Program Files\nodejs\node.exe")
    if win_default.is_file():
        return str(win_default)
    pytest.skip("node.exe introuvable pour exécuter service_demand.js")
    return ""


def _run_service_demand_js(scenario: dict) -> dict:
    """Exécute `app/web_hub/static/service_demand.js` dans Node avec un DOM simulé."""
    node = _find_node()
    harness = r"""
const fs = require("fs");
const vm = require("vm");

const scenario = JSON.parse(process.argv[1]);
const jsCode = fs.readFileSync(scenario.jsPath, "utf8");

let nowMs = scenario.nowMs || 1000000;
const RealDate = Date;
class MockDate extends RealDate {
  constructor(...args) {
    if (args.length === 0) super(nowMs);
    else super(...args);
  }
  static now() { return nowMs; }
}

const storageMap = new Map(Object.entries(scenario.sessionStorage || {}));
const sessionStorage = {
  getItem(k) { return storageMap.has(k) ? storageMap.get(k) : null; },
  setItem(k, v) { storageMap.set(k, String(v)); },
  removeItem(k) { storageMap.delete(k); }
};

function makeEl(id, attrs = {}) {
  const _attrs = { ...attrs };
  return {
    id,
    hidden: !!attrs.hidden,
    textContent: attrs.textContent || "",
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(_attrs, k) ? _attrs[k] : null; },
    setAttribute(k, v) { _attrs[k] = String(v); },
  };
}

const rootAttrs = {
  "data-slug": scenario.slug,
  "data-target": scenario.target,
  "data-proxied": scenario.proxied ? "true" : "false",
};
if (scenario.available !== undefined) {
  rootAttrs["data-available"] = scenario.available ? "true" : "false";
}

const root = makeEl("nk-service-demand", rootAttrs);
const badge = makeEl("nk-svc-state", { textContent: "éteint" });
const msg = makeEl("nk-svc-msg", { textContent: "" });
const openLink = makeEl("nk-svc-open", { hidden: true });
const elements = {
  "nk-service-demand": root,
  "nk-svc-state": badge,
  "nk-svc-msg": msg,
  "nk-svc-open": openLink,
};

const replaceCalls = [];
const fetchCalls = [];
const timers = new Map();
let nextTimerId = 1;

const windowObj = {
  location: {
    origin: "http://127.0.0.1:7400",
    pathname: scenario.pathname,
    search: scenario.search || "",
    replace(url) { replaceCalls.push(url); },
  },
  sessionStorage,
  addEventListener() {},
};

const documentObj = {
  readyState: "complete",
  visibilityState: "visible",
  getElementById(id) { return elements[id] || null; },
  addEventListener() {},
};

function mockFetch(url, opts) {
  fetchCalls.push({ url, method: (opts && opts.method) || "GET" });
  if (url === "/api/services/intention/open") {
    const status = scenario.openStatus || 200;
    const body = scenario.openBody || { ok: status < 400, state: "prêt", ready: true };
    return Promise.resolve({
      ok: status >= 200 && status < 300,
      status,
      json: () => Promise.resolve(body),
    });
  }
  if (url === "/api/services/intention/heartbeat") {
    const status = scenario.hbStatus || 200;
    return Promise.resolve({
      ok: status >= 200 && status < 300,
      status,
      json: () => Promise.resolve({ ok: status < 400, state: "prêt" }),
    });
  }
  if (url === "/api/services/etat") {
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ ok: true, services: scenario.etatServices || [] }),
    });
  }
  return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
}

const sandbox = {
  window: windowObj,
  document: documentObj,
  navigator: {},
  URL,
  Date: MockDate,
  fetch: mockFetch,
  setInterval(fn, ms) {
    const id = nextTimerId++;
    timers.set(id, { fn, ms });
    return id;
  },
  clearInterval(id) { timers.delete(id); },
  Blob: class {},
  Promise,
  JSON,
  Number,
  String,
  Array,
  Math,
};
sandbox.window.URL = URL;

vm.runInNewContext(jsCode, sandbox);

setImmediate(() => {
  setImmediate(() => {
    const out = {
      replaceCalls,
      fetchCalls,
      activeTimers: timers.size,
      openHidden: openLink.hidden,
      openHref: openLink.getAttribute("href"),
      msgText: msg.textContent,
      badgeText: badge.textContent,
      sessionStorage: Object.fromEntries(storageMap.entries()),
    };
    const jsonAscii = JSON.stringify(out).replace(
      /[\u0080-\uffff]/g,
      (ch) => "\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0")
    );
    process.stdout.write(jsonAscii);
  });
});
"""
    payload = dict(scenario, jsPath=str(SERVICE_DEMAND_JS))
    proc = subprocess.run(
        [node, "-e", harness, json.dumps(payload)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        check=False,
    )
    assert proc.returncode == 0, f"node failed: {proc.stderr}"
    return json.loads(proc.stdout)


@pytest.fixture(autouse=True)
def _coffre_suit_env(monkeypatch):
    try:
        import forge_secrets
    except Exception:  # noqa: BLE001
        return
    monkeypatch.setattr(
        forge_secrets,
        "get_secret",
        lambda nom, *a, **kw: os.environ.get(nom) or None,
        raising=False,
    )


@pytest.fixture
def web_client(monkeypatch, tmp_path):
    token = "nr-n8-admin-token-77"
    monkeypatch.setenv("LAFORGE_AUTH_ENABLED", "1")
    monkeypatch.setenv("LAFORGE_ADMIN_TOKEN", token)
    monkeypatch.setenv("LAFORGE_JTI_PERSIST", "0")
    for mod in list(sys.modules):
        if mod.startswith("app.web_hub"):
            del sys.modules[mod]

    from fastapi.testclient import TestClient
    import app.web_hub.service_intention as si
    from app.web_hub.app import app
    from app.web_hub.auth import login_rate_limiter
    from app.web_hub.nav_commune import clear_navigation_cache

    clear_navigation_cache()
    login_rate_limiter._by_ip.clear()

    ready: dict[str, bool] = {}
    redteam_flag = {"installed": False}
    mgr = si.ServiceIntentionManager(
        services_toml_path=TOML,
        sandbox_dir=tmp_path / "sandbox",
        probe_fn=lambda slug: bool(ready.get(slug, False)),
        wake_fn=lambda slug: {"ok": True, "service": slug},
        sleep_fn=lambda slug: {"ok": True, "service": slug},
        external_holders_fn=lambda slug: [],
        redteam_installed_fn=lambda: redteam_flag["installed"],
        default_ttl_s=10.0,
        async_wake=False,
    )
    monkeypatch.setattr(si, "_MANAGER", mgr)

    authed = TestClient(app)
    r_login = authed.post(
        "/auth/login",
        data={"admin_token": token},
        headers={"Accept": "application/json"},
    )
    assert r_login.status_code in (200, 303)
    return authed, app, mgr, ready, redteam_flag


def test_js_aucune_redirection_si_target_egal_chemin_courant():
    res = _run_service_demand_js({
        "slug": "recon",
        "pathname": "/recon/",
        "target": "/recon/",
        "proxied": True,
        "available": True,
        "openStatus": 200,
        "openBody": {"ok": True, "state": "prêt", "ready": True},
    })
    assert res["replaceCalls"] == []
    assert res["openHidden"] is False
    assert res["openHref"] == "/recon/"
    assert "prêt" in res["msgText"].lower()


def test_js_compteur_anti_boucle_session_storage_10s():
    res1 = _run_service_demand_js({
        "slug": "graph",
        "pathname": "/service/graph",
        "target": "/graph/",
        "proxied": True,
        "available": True,
        "nowMs": 1_000_000,
    })
    assert res1["replaceCalls"] == ["/graph/"]
    assert res1["sessionStorage"], "sessionStorage doit mémoriser la redirection"

    # 5 s plus tard (< 10 s) : redirection bloquée par le garde anti-boucle
    res2 = _run_service_demand_js({
        "slug": "graph",
        "pathname": "/service/graph",
        "target": "/graph/",
        "proxied": True,
        "available": True,
        "nowMs": 1_005_000,
        "sessionStorage": res1["sessionStorage"],
    })
    assert res2["replaceCalls"] == []
    assert res2["openHidden"] is False
    assert res2["openHref"] == "/graph/"
    assert "anti-boucle" in res2["msgText"].lower() or "10 s" in res2["msgText"].lower()

    # 11 s après la première redirection (>= 10 s) : autorisée à nouveau
    res3 = _run_service_demand_js({
        "slug": "graph",
        "pathname": "/service/graph",
        "target": "/graph/",
        "proxied": True,
        "available": True,
        "nowMs": 1_011_000,
        "sessionStorage": res2["sessionStorage"],
    })
    assert res3["replaceCalls"] == ["/graph/"]


def test_js_ctf_indisponible_ne_boucle_pas_en_400():
    # Cas 1 : data-available="false" (laforge-redteam absent) -> zéro requête ni timer
    res_unavail = _run_service_demand_js({
        "slug": "ctf",
        "pathname": "/ctf/",
        "target": "/ctf/",
        "proxied": False,
        "available": False,
    })
    assert res_unavail["fetchCalls"] == []
    assert res_unavail["activeTimers"] == 0
    assert res_unavail["replaceCalls"] == []

    # Cas 2 : même sans data-available="false", un 400 (opt_in_required) arrête heartbeat + poll
    res_400 = _run_service_demand_js({
        "slug": "ctf",
        "pathname": "/ctf/",
        "target": "/ctf/",
        "proxied": False,
        "available": True,
        "openStatus": 400,
        "openBody": {"ok": False, "error": "opt_in_required"},
    })
    assert res_400["activeTimers"] == 0
    assert res_400["replaceCalls"] == []


class _UpstreamHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        payload = f"UPSTREAM_OK:{self.path}".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):  # noqa: A002
        return


def test_serveur_chemin_relaye_ne_rend_plus_page_demarrage_quand_pret(web_client):
    authed, app, _, ready, redteam_flag = web_client

    # 1. Opt-in absent (dort) -> page de démarrage N3 avec data-available="false", 1 seule fois JS
    for path in ("/recon/", "/ctf/"):
        r_sleep = authed.get(path, headers={"Accept": "text/html"}, follow_redirects=False)
        assert r_sleep.status_code == 200
        assert "nk-service-demand" in r_sleep.text
        assert 'data-available="false"' in r_sleep.text
        assert r_sleep.text.count("/static/service_demand.js") == 1

    # 2. Opt-in installé mais service encore endormi -> page de démarrage N3 avec data-available="true"
    redteam_flag["installed"] = True
    for path in ("/recon/", "/ctf/"):
        r_dorm = authed.get(path, headers={"Accept": "text/html"}, follow_redirects=False)
        assert r_dorm.status_code == 200
        assert "nk-service-demand" in r_dorm.text
        assert 'data-available="true"' in r_dorm.text
        assert r_dorm.text.count("/static/service_demand.js") == 1

    # 3. Monte un faux backend amont pour /recon et /ctf et passe les services à « prêt »
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _UpstreamHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        for route in getattr(app, "routes", []):
            if getattr(route, "path", None) in ("/recon", "/ctf") and getattr(route, "app", None) is not None:
                route.app.target = f"http://127.0.0.1:{port}"

        ready["recon"] = True
        ready["ctf"] = True

        for path in ("/recon/", "/ctf/"):
            r_ready = authed.get(path, headers={"Accept": "text/html"}, follow_redirects=False)
            assert r_ready.status_code == 200, f"{path} prêt a rendu {r_ready.status_code}: {r_ready.text[:200]}"
            assert "UPSTREAM_OK:/" in r_ready.text
            assert "nk-service-demand" not in r_ready.text
            assert 'id="nk-svc-state"' not in r_ready.text
    finally:
        srv.shutdown()
        srv.server_close()

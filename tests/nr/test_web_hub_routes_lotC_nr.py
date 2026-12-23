"""Tests NR — audit securite lot C : routes du web_hub (wired_routes, app, reports_views).

Couvre les 9 constats (positif = usage normal intact, negatif = attaque refusee) :
1. wired_routes._hub_token / _call / _hub_post / ingest : jamais de repli FORGE_MCP_TOKEN, refus sans FORGE_TOKEN_WEBHUB.
2. wired_routes.edge_heartbeat_api (+ ingest) : validation URL anti-SSRF et taille bornee.
3. wired_routes.debate_run_api : plafond de concurrence avec refus 429 au-dela.
4. wired_routes.debate_run_api : repertoire temporaire isole par job via tempfile.mkdtemp.
5. app.opsec_lock_api : journalise l'identite reelle de l'appelant (pas set_by="human_ui" en dur).
6. app.auth_login : bloque la redirection ouverte par antislash (/\\hote) et repli sur /.
7. app.auth_logout : GET = page de confirmation sans effet ; POST exige controle d'origine (CSRF).
8. app.api_events_publish : limites de taille de corps (413) et de debit en fenetre glissante (429).
9. reports_views.api_fenetre : lecture bornee (octets/lignes/depuis_fin) et execution hors boucle (to_thread).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

RACINE = Path(__file__).resolve().parents[2]
for _p in (RACINE, RACINE / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

WR = pytest.importorskip("app.web_hub.wired_routes", reason="wired_routes non importable")
W = pytest.importorskip("app.web_hub.app", reason="web_hub.app non importable")
RV = pytest.importorskip("app.web_hub.reports_views", reason="reports_views non importable")

from app.web_hub.auth import AuthConfig, _COOKIE_NAME, issue_token, verify_token


class _FausseRequete:
    """Requete minimale compatible avec les handlers async de wired_routes / app."""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        payload: dict | None = None,
        raw_body: bytes | None = None,
        headers: dict | None = None,
        cookies: dict | None = None,
    ) -> None:
        self.client = types.SimpleNamespace(host=host)
        self.headers = headers or {}
        self.cookies = cookies or {}
        self._payload = payload if payload is not None else {}
        self._raw_body = raw_body

    async def body(self) -> bytes:
        if self._raw_body is not None:
            return self._raw_body
        return json.dumps(self._payload).encode("utf-8")

    async def json(self):
        if self._raw_body is not None:
            return json.loads(self._raw_body.decode("utf-8"))
        return self._payload


def _auth_cfg_test(monkeypatch) -> AuthConfig:
    cfg = AuthConfig(
        enabled=True,
        admin_token="test-admin-token-lotC-32bytes-min!",
        jwt_secret=b"0123456789abcdef0123456789abcdef",
        jwt_ttl_s=3600,
        fail_closed=False,
    )
    monkeypatch.setattr(W, "AUTH_CFG", cfg)
    return cfg


# ---------------------------------------------------------------------------
# 1. wired_routes : jamais de repli sur FORGE_MCP_TOKEN, refus sans jeton propre
# ---------------------------------------------------------------------------


def _installer_faux_secrets(monkeypatch, secrets_map: dict[str, str]):
    mod = types.ModuleType("nokido_agent.app.forge_secrets")
    mod.get_secret = lambda name: secrets_map.get(name)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_secrets", mod)
    monkeypatch.setattr(WR, "_TOKEN_CACHE", {"t": None})


def test_lotC_1_hub_token_positif_utilise_jeton_webhub(monkeypatch):
    _installer_faux_secrets(
        monkeypatch,
        {"FORGE_TOKEN_WEBHUB": "tok-webhub-propre", "FORGE_MCP_TOKEN": "tok-maitre-interdit"},
    )
    appels = []

    class _FakeResp:
        status_code = 200
        headers = {"content-type": "application/json"}
        content = b'{"ok": true}'

        def json(self):
            return {"ok": True}

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, headers=None):
            appels.append((url, headers))
            return _FakeResp()

    monkeypatch.setattr(WR.httpx, "AsyncClient", _FakeClient)

    assert WR._hub_token() == "tok-webhub-propre"
    asyncio.run(WR._call("hub", {"action": "status"}))
    asyncio.run(WR._hub_post("/api/swarm/run", {"task": "t"}))
    resp_ing = asyncio.run(
        WR.ingest(_FausseRequete(payload={"data": {"url": "https://example.com/doc"}}))
    )
    assert resp_ing.status_code == 200
    assert len(appels) == 3
    for _, hdrs in appels:
        assert hdrs["Authorization"] == "Bearer tok-webhub-propre"


def test_lotC_1_hub_token_negatif_refus_sans_repli_maitre(monkeypatch):
    _installer_faux_secrets(monkeypatch, {"FORGE_MCP_TOKEN": "tok-maitre-interdit"})
    monkeypatch.delenv("FORGE_TOKEN_WEBHUB", raising=False)
    appels = []

    class _ClientInterdit:
        def __init__(self, *a, **kw):
            appels.append("client_init")

    monkeypatch.setattr(WR.httpx, "AsyncClient", _ClientInterdit)

    assert WR._hub_token() == ""
    with pytest.raises(PermissionError):
        asyncio.run(WR._call("hub", {"action": "status"}))
    with pytest.raises(PermissionError):
        asyncio.run(WR._hub_post("/api/swarm/run", {"task": "t"}))
    resp_ing = asyncio.run(
        WR.ingest(_FausseRequete(payload={"data": {"url": "https://example.com/doc"}}))
    )
    assert resp_ing.status_code == 503
    assert appels == []


# ---------------------------------------------------------------------------
# 2. wired_routes : edge_heartbeat_api (+ ingest) anti-SSRF et taille bornee
# ---------------------------------------------------------------------------


def test_lotC_2_edge_heartbeat_positif_url_externe_valide(monkeypatch):
    import app.forge_edge_fleet as fleet

    vus = []
    monkeypatch.setattr(fleet, "heartbeat_from_http", lambda data: (vus.append(data), "edge-ok-1")[1])
    req = _FausseRequete(
        payload={"name": "edge-salon", "url": "https://edge-salon.example.com:8443"}
    )
    resp = asyncio.run(WR.edge_heartbeat_api(req))
    assert resp.status_code == 200
    body = json.loads(resp.body)
    assert body == {"ok": True, "edge_id": "edge-ok-1"}
    assert len(vus) == 1


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1:8080",
        "http://localhost:8766",
        "http://[::1]:8080",
        "http://169.254.169.254/latest/meta-data/",
        "http://localhost:8080",
        "http://localhost:8080",
        "http://localhost:8080",
        "http://[::ffff:127.0.0.1]:8080",
        "http://metadata.google.internal/",
        "http://0x7f000001/",
        "http://2130706433/",
        "http://node.local:8080",
        "file:///etc/passwd",
        "http://user:pass@example.com/",
    ],
)
def test_lotC_2_edge_heartbeat_negatif_ssrf_refuse(monkeypatch, bad_url):
    import app.forge_edge_fleet as fleet

    vus = []
    monkeypatch.setattr(fleet, "heartbeat_from_http", lambda data: (vus.append(data), "bad")[1])
    req = _FausseRequete(payload={"name": "edge-evil", "url": bad_url})
    resp = asyncio.run(WR.edge_heartbeat_api(req))
    assert resp.status_code == 400
    assert vus == []


def test_lotC_2_edge_heartbeat_negatif_taille_depassee(monkeypatch):
    import app.forge_edge_fleet as fleet

    vus = []
    monkeypatch.setattr(fleet, "heartbeat_from_http", lambda data: (vus.append(data), "bad")[1])
    gros = json.dumps(
        {"name": "edge-big", "url": "https://edge.example.com", "pad": "A" * (40 * 1024)}
    ).encode("utf-8")
    req = _FausseRequete(raw_body=gros, headers={"content-length": str(len(gros))})
    resp = asyncio.run(WR.edge_heartbeat_api(req))
    assert resp.status_code == 413
    assert vus == []


def test_lotC_2_famille_ingest_negatif_ssrf_refuse(monkeypatch):
    _installer_faux_secrets(monkeypatch, {"FORGE_TOKEN_WEBHUB": "tok-webhub-propre"})
    appels = []

    class _ClientInterdit:
        def __init__(self, *a, **kw):
            appels.append("client_init")

    monkeypatch.setattr(WR.httpx, "AsyncClient", _ClientInterdit)
    req = _FausseRequete(payload={"data": {"url": "http://169.254.169.254/latest/meta-data/"}})
    resp = asyncio.run(WR.ingest(req))
    assert resp.status_code == 400
    assert appels == []


# ---------------------------------------------------------------------------
# 3 & 4. wired_routes.debate_run_api : plafond concurrence + mkdtemp isole
# ---------------------------------------------------------------------------


def test_lotC_3_4_debate_positif_mkdtemp_isole_et_nettoye(monkeypatch):
    monkeypatch.setattr(WR, "_DEBATE_ACTIVE", 0)
    monkeypatch.setattr(WR, "_DEBATE_MAX_CONCURRENT", 2)
    dossiers_vus = []

    def _faux_exec(req_f, out_f, timeout_s):
        dossiers_vus.append(Path(req_f).parent)
        assert Path(req_f).parent != Path(tempfile.gettempdir()) / "nokido_debate"
        assert Path(req_f).parent.name.startswith("nokido_debate_")
        assert Path(req_f).is_file()
        Path(out_f).write_text(json.dumps({"verdict": "ok"}), encoding="utf-8")
        return types.SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(WR, "_executer_debat", _faux_exec)

    r1 = asyncio.run(WR.debate_run_api(_FausseRequete(payload={"objective": "sujet 1"})))
    r2 = asyncio.run(WR.debate_run_api(_FausseRequete(payload={"objective": "sujet 2"})))
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert json.loads(r1.body)["ok"] is True
    assert len(dossiers_vus) == 2
    assert dossiers_vus[0] != dossiers_vus[1]
    assert not dossiers_vus[0].exists()
    assert not dossiers_vus[1].exists()
    assert WR._DEBATE_ACTIVE == 0


def test_lotC_3_debate_negatif_plafond_concurrence(monkeypatch):
    monkeypatch.setattr(WR, "_DEBATE_ACTIVE", 0)
    monkeypatch.setattr(WR, "_DEBATE_MAX_CONCURRENT", 2)

    entres = threading.Event()
    debloquer = threading.Event()
    verrou = threading.Lock()
    compteur = [0]

    def _exec_lent(req_f, out_f, timeout_s):
        with verrou:
            compteur[0] += 1
            if compteur[0] >= 2:
                entres.set()
        debloquer.wait(timeout=5.0)
        Path(out_f).write_text(json.dumps({"verdict": "ok"}), encoding="utf-8")
        return types.SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(WR, "_executer_debat", _exec_lent)

    async def _scenario():
        t1 = asyncio.create_task(WR.debate_run_api(_FausseRequete(payload={"objective": "d1"})))
        t2 = asyncio.create_task(WR.debate_run_api(_FausseRequete(payload={"objective": "d2"})))
        for _ in range(100):
            if entres.is_set():
                break
            await asyncio.sleep(0.01)
        assert entres.is_set()

        r3 = await WR.debate_run_api(_FausseRequete(payload={"objective": "d3"}))
        debloquer.set()
        r1, r2 = await asyncio.gather(t1, t2)
        return r1, r2, r3

    r1, r2, r3 = asyncio.run(_scenario())
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
    assert json.loads(r3.body)["ok"] is False
    assert WR._DEBATE_ACTIVE == 0


# ---------------------------------------------------------------------------
# 5. app.opsec_lock_api : identite reelle journalisee (pas human_ui en dur)
# ---------------------------------------------------------------------------


def _mocker_opsec_lock(monkeypatch):
    vus = []
    faux = types.ModuleType("nokido_agent.app.forge_opsec")
    faux.set_human_lock = lambda locked, **kw: (vus.append({"locked": locked, **kw}), {"ok": True})[1]
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_opsec", faux)
    return vus


def test_lotC_5_opsec_lock_positif_authentifie_journalise_human_ui(monkeypatch):
    vus = _mocker_opsec_lock(monkeypatch)
    monkeypatch.setattr(W, "admin_token_ok", lambda *a, **k: True)
    req = _FausseRequete(host="127.0.0.1", payload={"locked": True, "reason": "audit"})
    res = asyncio.run(W.opsec_lock_api(req))
    assert res == {"ok": True}
    assert vus[0]["set_by"] == "human_ui"


def test_lotC_5_opsec_lock_negatif_anonyme_loopback_et_distant(monkeypatch):
    vus = _mocker_opsec_lock(monkeypatch)
    monkeypatch.setattr(W, "admin_token_ok", lambda *a, **k: False)
    monkeypatch.setattr(W, "verify_token", lambda *a, **k: None)

    req_local = _FausseRequete(host="127.0.0.1", payload={"locked": True, "reason": "anon"})
    res_local = asyncio.run(W.opsec_lock_api(req_local))
    assert res_local == {"ok": True}
    assert vus[0]["set_by"] == "loopback_anonyme"

    req_distant = _FausseRequete(host="localhost", payload={"locked": True, "reason": "remote"})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(W.opsec_lock_api(req_distant))
    assert exc.value.status_code == 401
    assert len(vus) == 1


# ---------------------------------------------------------------------------
# 6. app.auth_login : blocage redirection ouverte avec antislash /\hote
# ---------------------------------------------------------------------------


def test_lotC_6_auth_login_positif_chemin_local_valide(monkeypatch):
    cfg = _auth_cfg_test(monkeypatch)
    W.login_rate_limiter.reset("testclient")
    client = TestClient(W.app)
    resp = client.post(
        "/auth/login",
        data={"admin_token": cfg.admin_token, "redirect_to": "/hub?tab=1"},
        headers={"Accept": "text/html", "Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/hub?tab=1"


@pytest.mark.parametrize(
    "evil_target",
    [
        "/\\evil.example",
        "//evil.example",
        "https://evil.example/phish",
        "/\tevil.example",
    ],
)
def test_lotC_6_auth_login_negatif_redirection_ouverte_bloquee(monkeypatch, evil_target):
    cfg = _auth_cfg_test(monkeypatch)
    W.login_rate_limiter.reset("testclient")
    client = TestClient(W.app)
    resp = client.post(
        "/auth/login",
        data={"admin_token": cfg.admin_token, "redirect_to": evil_target},
        headers={"Accept": "text/html", "Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/"


# ---------------------------------------------------------------------------
# 7. app.auth_logout : GET sans effet + POST controle d'origine CSRF
# ---------------------------------------------------------------------------


def test_lotC_7_auth_logout_positif_post_meme_origine_revoque_session(monkeypatch):
    cfg = _auth_cfg_test(monkeypatch)
    tok = issue_token(cfg, subject="admin")
    assert verify_token(cfg, tok) is not None

    client = TestClient(W.app)
    client.cookies.set(_COOKIE_NAME, tok)
    resp = client.post(
        "/auth/logout",
        headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"},
    )
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    assert verify_token(cfg, tok) is None


def test_lotC_7_auth_logout_negatif_get_et_post_csrf_sans_effet(monkeypatch):
    cfg = _auth_cfg_test(monkeypatch)
    tok = issue_token(cfg, subject="admin")
    client = TestClient(W.app)
    client.cookies.set(_COOKIE_NAME, tok)

    # GET : simple page de confirmation, aucune revocation
    r_get = client.get("/auth/logout")
    assert r_get.status_code == 200
    assert 'method="post"' in r_get.text.lower()
    assert verify_token(cfg, tok) is not None

    # POST avec origine etrangere : refuse 403, aucune revocation
    r_cross = client.post(
        "/auth/logout",
        headers={"Origin": "https://attaquant.example"},
    )
    assert r_cross.status_code == 403
    assert verify_token(cfg, tok) is not None

    # POST avec cookie sans Origin : refuse 403, aucune revocation
    r_no_orig = client.post("/auth/logout")
    assert r_no_orig.status_code == 403
    assert verify_token(cfg, tok) is not None


# ---------------------------------------------------------------------------
# 8. app.api_events_publish : limites de taille et de debit (fenetre glissante)
# ---------------------------------------------------------------------------


def _mocker_event_bus(monkeypatch):
    captures = []

    class _FauxBus:
        def __init__(self, *a, **k):
            pass

        def publish(self, **kw):
            captures.append(kw)
            return "evt-lotc"

    faux = types.ModuleType("nokido_agent.app.forge_state_manager")
    faux.EventBus = _FauxBus
    faux.get_state_manager = lambda: None
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_state_manager", faux)
    W._EVENTS_RATE_LIMITER.reset()
    return captures


def test_lotC_8_events_publish_positif_normal(monkeypatch):
    captures = _mocker_event_bus(monkeypatch)
    monkeypatch.setattr(W, "admin_token_ok", lambda *a, **k: False)
    res = asyncio.run(
        W.api_events_publish(
            _FausseRequete(host="127.0.0.1", payload={"topic": "sys.ping", "data": {"ok": 1}})
        )
    )
    assert res == {"ok": True, "id": "evt-lotc"}
    assert len(captures) == 1
    W._EVENTS_RATE_LIMITER.reset()


def test_lotC_8_events_publish_negatif_volume_et_debit(monkeypatch):
    captures = _mocker_event_bus(monkeypatch)
    monkeypatch.setattr(W, "admin_token_ok", lambda *a, **k: False)

    # Volume excessif (> 64 Ko) -> 413
    gros = json.dumps({"topic": "sys.flood", "data": {"blob": "X" * (70 * 1024)}}).encode("utf-8")
    with pytest.raises(HTTPException) as exc_sz:
        asyncio.run(
            W.api_events_publish(
                _FausseRequete(
                    host="127.0.0.1",
                    raw_body=gros,
                    headers={"content-length": str(len(gros))},
                )
            )
        )
    assert exc_sz.value.status_code == 413
    assert captures == []
    # Le limiteur passe AVANT le controle de volume : la requete refusee en 413
    # a consomme un creneau (un flot de gros corps est freine sans etre lu).
    assert sum(len(q) for q in W._EVENTS_RATE_LIMITER._by_ip.values()) == 1
    W._EVENTS_RATE_LIMITER.reset()

    # Limite de debit en fenetre glissante -> 429 apres max_events
    monkeypatch.setattr(W._EVENTS_RATE_LIMITER, "max_events", 3)
    for _ in range(3):
        r = asyncio.run(
            W.api_events_publish(_FausseRequete(host="127.0.0.1", payload={"topic": "t"}))
        )
        assert r["ok"] is True

    with pytest.raises(HTTPException) as exc_rl:
        asyncio.run(
            W.api_events_publish(_FausseRequete(host="127.0.0.1", payload={"topic": "t"}))
        )
    assert exc_rl.value.status_code == 429
    assert len(captures) == 3
    W._EVENTS_RATE_LIMITER.reset()


# ---------------------------------------------------------------------------
# 9. reports_views.api_fenetre : lecture bornee + execution hors boucle
# ---------------------------------------------------------------------------


def test_lotC_9_reports_fenetre_positif_lecture_et_depuis_fin(monkeypatch, tmp_path):
    monkeypatch.setattr(RV, "LOGS_DIR", tmp_path)
    journal = tmp_path / "sample.log"
    journal.write_text("\n".join(f"ligne {i}" for i in range(1, 101)) + "\n", encoding="utf-8")

    resp = asyncio.run(RV.api_fenetre("sample.log", offset=10, limit=5))
    assert resp.status_code == 200
    data = json.loads(resp.body)
    assert [x["numero"] for x in data["lignes"]] == [11, 12, 13, 14, 15]
    assert data["a_suite"] is True

    resp_fin = asyncio.run(RV.api_fenetre("sample.log", offset=0, limit=3, depuis_fin=True))
    assert resp_fin.status_code == 200
    data_fin = json.loads(resp_fin.body)
    assert [x["texte"] for x in data_fin["lignes"]] == ["ligne 98", "ligne 99", "ligne 100"]


def test_lotC_9_reports_fenetre_negatif_borne_et_hors_boucle(monkeypatch, tmp_path):
    monkeypatch.setattr(RV, "LOGS_DIR", tmp_path)
    gros = tmp_path / "huge.log"
    # Ligne geante > FENETRE_MAX_OCTETS : doit etre bornee et tronquee
    gros.write_bytes(b"A" * (RV.FENETRE_MAX_OCTETS + 10_000) + b"\nfin\n")

    resp_offset = asyncio.run(RV.api_fenetre("huge.log", offset=RV.FENETRE_OFFSET_PLAFOND + 1, limit=10))
    assert resp_offset.status_code == 400

    resp_borne = asyncio.run(RV.api_fenetre("huge.log", offset=0, limit=10))
    assert resp_borne.status_code == 200
    d_borne = json.loads(resp_borne.body)
    assert d_borne["tronque"] is True
    assert d_borne["total_exact"] is False
    assert len(d_borne["lignes"][0]["texte"]) <= RV.FENETRE_MAX_LIGNE_OCTETS + 64

    # Verification hors boucle : un lecteur lent n'empeche pas une coroutine concurrente de tourner
    reel_lire = RV._lire_fenetre
    ticks = [0]

    def _lire_lent(*args, **kwargs):
        time.sleep(0.08)
        return reel_lire(*args, **kwargs)

    monkeypatch.setattr(RV, "_lire_fenetre", _lire_lent)

    async def _hors_boucle():
        fini = asyncio.Event()

        async def _ticker():
            while not fini.is_set():
                ticks[0] += 1
                await asyncio.sleep(0.005)

        t = asyncio.create_task(_ticker())
        r = await RV.api_fenetre("huge.log", offset=0, limit=1)
        fini.set()
        await t
        return r

    r = asyncio.run(_hors_boucle())
    assert r.status_code == 200
    assert ticks[0] >= 2

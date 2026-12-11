# -*- coding: utf-8 -*-
"""NR — services éteints regroupés, réveillés par intention à l'ouverture, endormis à la fermeture (N3).

Couvre la consigne `nav_n3_services_a_la_demande_20261123` :
  1. Accueil (/hub) : une seule zone « Services à démarrer » (pas de tuile par service éteint) ;
     une tuile n'apparaît comme fonction que si son service sert ; état lu en direct.
  2. Ouverture d'une page de service éteint : intention déclarée (porteur = la page, bail court
     renouvelé par battement tant que visible) → réveil côté serveur authentifié → affichage
     « démarrage… » entre les deux (jamais d'erreur).
  3. Fermeture / masquage : battement arrêté → bail expiré → intention relâchée → sommeil.
  4. Garde-fous : un autre porteur actif (autre page ou drapeau externe `*.wanted`) empêche le
     sommeil ; un service ESSENTIEL n'est jamais endormi ; aucun démarrage sans intention ;
     NokidoGraph (:7474) jamais réveillé.
  5. Garde JS/HTML : aucun démarrage direct depuis le JS (toujours via `/api/services/intention/*`),
     ressources statiques locales présentes.

Hermétique : horloge injectable, sondes et effecteurs doublés, TestClient FastAPI sans réseau réel.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TOML = ROOT / "proxy_deno" / "core" / "services.toml"


class _Horloge:
    def __init__(self, t0: float = 1000.0) -> None:
        self.t = t0

    def __call__(self) -> float:
        return self.t

    def avancer(self, dt: float) -> float:
        self.t += dt
        return self.t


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


def _make_manager(tmp_path: Path, *, ready_map: dict[str, bool] | None = None,
                  external_map: dict[str, list[str]] | None = None,
                  redteam_installed: bool = False):
    from app.web_hub.service_intention import ServiceIntentionManager

    clock = _Horloge(1000.0)
    ready = dict(ready_map or {})
    externals = dict(external_map or {})
    wakes: list[str] = []
    sleeps: list[str] = []

    def probe(slug: str) -> bool:
        return bool(ready.get(slug, False))

    def wake(slug: str) -> dict:
        wakes.append(slug)
        return {"ok": True, "service": slug}

    def sleep(slug: str) -> dict:
        sleeps.append(slug)
        ready[slug] = False
        return {"ok": True, "service": slug}

    def ext_holders(slug: str) -> list[str]:
        return list(externals.get(slug, []))

    mgr = ServiceIntentionManager(
        services_toml_path=TOML,
        sandbox_dir=tmp_path / "sandbox",
        now_fn=clock,
        probe_fn=probe,
        wake_fn=wake,
        sleep_fn=sleep,
        external_holders_fn=ext_holders,
        redteam_installed_fn=lambda: redteam_installed,
        default_ttl_s=10.0,
        async_wake=False,
    )
    return mgr, clock, ready, externals, wakes, sleeps


# ── 1. Cycle de vie intention : ouverture -> réveil -> battement -> expiration -> sommeil ───────


def test_intention_declaree_a_l_ouverture_reveille_et_affiche_demarrage(tmp_path):
    mgr, clock, ready, _, wakes, sleeps = _make_manager(tmp_path)

    # Avant ouverture : aucun démarrage, état éteint
    st0 = mgr.get_service_state("graph")
    assert st0["state"] == "éteint"
    assert wakes == []

    # Ouverture de la page : intention déclarée -> réveil déclenché -> état « démarrage… »
    res = mgr.declare_intention("graph", "page:graph:tab1")
    assert res["ok"] is True
    assert res["service_id"] == "graph"
    assert res["porteur"] == "page:graph:tab1"
    assert res["state"] == "démarrage…"
    assert res["wake_triggered"] is True
    assert wakes == ["graph"]
    assert sleeps == []

    # Tant que le port ne répond pas mais que l'intention est active -> « démarrage… »
    assert mgr.get_service_state("graph")["state"] == "démarrage…"

    # Une fois que le service sert -> « prêt »
    ready["graph"] = True
    assert mgr.get_service_state("graph")["state"] == "prêt"


def test_bail_expire_sans_battement_relache_intention_et_endort(tmp_path):
    mgr, clock, ready, _, wakes, sleeps = _make_manager(tmp_path, ready_map={"tui": False})

    mgr.declare_intention("tui", "page:tui:tab1", ttl_s=5.0)
    ready["tui"] = True
    assert mgr.get_service_state("tui")["state"] == "prêt"

    # Battement avant expiration : prolonge le bail, ne dort pas
    clock.avancer(3.0)
    hb = mgr.heartbeat_intention("tui", "page:tui:tab1", ttl_s=5.0)
    assert hb["ok"] is True
    expired = mgr.expire_intentions()
    assert expired == []
    assert sleeps == []

    # Page masquée/fermée : plus de battement -> après 5.1s, le bail expire -> sommeil
    clock.avancer(5.1)
    expired = mgr.expire_intentions()
    assert len(expired) == 1
    assert expired[0]["service_id"] == "tui"
    assert expired[0]["porteur"] == "page:tui:tab1"
    assert expired[0]["slept"] is True
    assert sleeps == ["tui"]
    assert mgr.active_holders_for("tui") == []
    assert mgr.get_service_state("tui")["state"] == "éteint"


def test_fermeture_explicite_relache_et_endort_si_dernier_porteur(tmp_path):
    mgr, clock, ready, _, wakes, sleeps = _make_manager(tmp_path)

    mgr.declare_intention("llamacpp_chat", "page:llamacpp_chat:tab1")
    ready["llamacpp_chat"] = True
    rel = mgr.release_intention("llamacpp_chat", "page:llamacpp_chat:tab1")
    assert rel["ok"] is True
    assert rel["released"] is True
    # Adapte (11/12) : l'extinction n'est plus immediate (delai de grace, rechargement de page) ;
    # elle survient par expire_intentions une fois le delai passe.
    assert rel["slept"] is False
    assert sleeps == []
    clock.avancer(46.0)
    mgr.expire_intentions()
    assert sleeps == ["llamacpp_chat"]
    assert mgr.get_service_state("llamacpp_chat")["state"] == "éteint"


# ── 2. Protection multi-porteurs, porteurs externes et services essentiels ──────────────────────


def test_un_autre_porteur_actif_empeche_le_sommeil(tmp_path):
    from app.web_hub.service_intention import RELEASE_GRACE_S

    mgr, clock, ready, _, wakes, sleeps = _make_manager(tmp_path)

    mgr.declare_intention("graph", "page:graph:tab1", ttl_s=5.0)
    ready["graph"] = True
    clock.avancer(2.0)
    mgr.declare_intention("graph", "page:graph:tab2", ttl_s=5.0)

    # tab1 ferme explicitement : tab2 est toujours actif -> PAS de sommeil
    rel1 = mgr.release_intention("graph", "page:graph:tab1")
    assert rel1["released"] is True
    assert rel1["slept"] is False
    assert "other_holder_active" in rel1["reason"]
    assert sleeps == []
    assert mgr.active_holders_for("graph") == ["page:graph:tab2"]

    # tab2 bat encore -> toujours pas de sommeil
    clock.avancer(3.0)
    mgr.heartbeat_intention("graph", "page:graph:tab2", ttl_s=5.0)
    assert mgr.expire_intentions() == []
    assert sleeps == []

    # tab2 expire sans battement, 8 s apres la fermeture de tab1 : la grace due a cette fermeture tient encore
    # (11/12 : l'extinction immediate exigee ici auparavant coupait le graphe entre deux pages).
    clock.avancer(5.1)
    expired = mgr.expire_intentions()
    assert len(expired) == 1
    assert expired[0]["slept"] is False and expired[0]["reason"] == "grace"
    assert sleeps == []

    # Grace ecoulee, plus personne -> le service dort
    clock.avancer(RELEASE_GRACE_S)
    assert mgr.expire_intentions()[0]["slept"] is True
    assert sleeps == ["graph"]


def test_porteur_externe_wanted_empeche_le_sommeil(tmp_path):
    mgr, clock, ready, externals, wakes, sleeps = _make_manager(
        tmp_path, external_map={"llamacpp_chat": ["wanted:llama.wanted"]}
    )
    mgr.declare_intention("llamacpp_chat", "page:llamacpp_chat:tab1", ttl_s=4.0)
    ready["llamacpp_chat"] = True

    rel = mgr.release_intention("llamacpp_chat", "page:llamacpp_chat:tab1")
    assert rel["released"] is True
    assert rel["slept"] is False
    assert "external_holder_active" in rel["reason"]
    assert sleeps == []


def test_service_essentiel_n_est_jamais_endormi(tmp_path):
    mgr, clock, ready, _, wakes, sleeps = _make_manager(tmp_path)

    # Services essentiels de services.toml : NokidoMCP, NokidoWebHub, NokidoOllama...
    assert mgr.is_essential("NokidoMCP") is True
    assert mgr.is_essential("NokidoWebHub") is True
    assert mgr.is_essential("NokidoOllama") is True
    assert mgr.is_essential("graph") is False
    assert mgr.is_essential("tui") is False
    assert mgr.is_essential("llamacpp_chat") is False

    res_sleep = mgr.sleep_if_unused("NokidoMCP")
    assert res_sleep["slept"] is False
    assert res_sleep["reason"] == "essential"
    assert sleeps == []


# ── 3. Interdits : aucun démarrage sans intention & jamais NokidoGraph :7474 ────────────────────


def test_aucun_demarrage_sans_intention_et_jamais_nokidograph_7474(tmp_path):
    mgr, clock, ready, _, wakes, sleeps = _make_manager(tmp_path)

    # Lire l'état ou lister ne démarre jamais rien
    lst = mgr.list_services_status()
    assert lst
    assert all(item["state"] == "éteint" for item in lst)
    assert wakes == []

    # NokidoGraph :7474 est DISABLED par choix owner -> refus strict
    for nom_interdit in ("NokidoGraph", "nokidograph", "graph_7474"):
        r = mgr.declare_intention(nom_interdit, "page:evil:1")
        assert r["ok"] is False
        assert r["error"] == "disabled_by_owner"
    assert wakes == []

    # Porteur vide refusé -> aucun démarrage
    r_empty = mgr.declare_intention("graph", "   ")
    assert r_empty["ok"] is False
    assert wakes == []


# ── 4. Endpoints authentifiés, /hub groupé, page /service/{slug} & redirection /graph/ ────────


@pytest.fixture
def web_client(monkeypatch, tmp_path):
    token = "nr-n3-admin-token-99"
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

    login_rate_limiter._by_ip.clear()
    mgr, clock, ready, externals, wakes, sleeps = _make_manager(tmp_path)
    monkeypatch.setattr(si, "_MANAGER", mgr)

    anon = TestClient(app)
    authed = TestClient(app)
    r_login = authed.post(
        "/auth/login",
        data={"admin_token": token},
        headers={"Accept": "application/json"},
    )
    assert r_login.status_code in (200, 303)
    return anon, authed, mgr, clock, ready, wakes, sleeps


def test_routes_intention_exigent_authentification(web_client):
    anon, authed, mgr, clock, ready, wakes, sleeps = web_client

    assert anon.get("/api/services/etat").status_code == 401
    assert anon.post("/api/services/intention/open", json={"service_id": "graph", "porteur": "p1"}).status_code == 401
    assert anon.post("/api/services/intention/heartbeat", json={"service_id": "graph", "porteur": "p1"}).status_code == 401
    assert anon.post("/api/services/intention/close", json={"service_id": "graph", "porteur": "p1"}).status_code == 401
    # Un navigateur anonyme sur /service/graph est redirigé vers /auth/login, jamais un démarrage
    r_html = anon.get("/service/graph", headers={"Accept": "text/html"}, follow_redirects=False)
    assert r_html.status_code == 303
    assert "/auth/login" in r_html.headers["location"]
    assert wakes == []


def test_flux_http_complet_ouverture_demarrage_pret_fermeture_sommeil(web_client):
    _, authed, mgr, clock, ready, wakes, sleeps = web_client

    # 1. Etat initial : éteint, aucun réveil
    r0 = authed.get("/api/services/etat")
    assert r0.status_code == 200
    d0 = r0.json()
    graph0 = next(s for s in d0["services"] if s["slug"] == "graph")
    assert graph0["state"] == "éteint"
    assert wakes == []

    # 2. Naviguer vers /graph/ quand il est éteint redirige vers /service/graph (état démarrage, pas erreur)
    r_nav = authed.get("/graph/", headers={"Accept": "text/html"}, follow_redirects=False)
    assert r_nav.status_code == 307
    assert r_nav.headers["location"] == "/service/graph"
    assert wakes == []

    # 3. La page /service/graph rend un écran de démarrage (200 HTML) avec script local
    r_page = authed.get("/service/graph", headers={"Accept": "text/html"})
    assert r_page.status_code == 200
    assert "Démarrage" in r_page.text
    assert "/static/service_demand.js" in r_page.text

    # 4. Le script appelle POST /api/services/intention/open -> déclare l'intention et réveille
    r_open = authed.post(
        "/api/services/intention/open",
        json={"service_id": "graph", "porteur": "page:graph:t1", "ttl_s": 5.0},
    )
    assert r_open.status_code == 200
    assert r_open.json()["state"] == "démarrage…"
    assert wakes == ["graph"]

    # 5. Le service répond -> /api/services/etat annonce « prêt »
    ready["graph"] = True
    r_etat = authed.get("/api/services/etat")
    graph_ready = next(s for s in r_etat.json()["services"] if s["slug"] == "graph")
    assert graph_ready["state"] == "prêt"

    # 6. Fermeture -> POST /api/services/intention/close -> relâche et endort
    r_close = authed.post(
        "/api/services/intention/close",
        json={"service_id": "graph", "porteur": "page:graph:t1"},
    )
    assert r_close.status_code == 200
    # Adapte (11/12) : delai de grace avant l'extinction, puis balayage d'expiration.
    assert r_close.json()["slept"] is False
    assert sleeps == []
    clock.avancer(46.0)
    mgr.expire_intentions()
    assert sleeps == ["graph"]


def test_accueil_hub_regroupe_services_eteints_et_affiche_tuile_quand_pret(web_client):
    _, authed, mgr, clock, ready, wakes, sleeps = web_client

    # Quand graph et tui sont éteints : UNE seule zone « Services à démarrer », PAS de tuile tile-graph / tile-tui
    r1 = authed.get("/hub")
    assert r1.status_code == 200
    assert "Services à démarrer" in r1.text
    assert 'id="hub-services-to-start"' in r1.text
    assert "/static/hub_services_live.js" in r1.text
    assert 'data-testid="tile-graph"' not in r1.text
    assert 'data-testid="tile-tui"' not in r1.text

    # Quand graph sert (« prêt ») : la tuile tile-graph apparaît comme fonction sur l'accueil
    ready["graph"] = True
    r2 = authed.get("/hub")
    assert r2.status_code == 200
    assert 'data-testid="tile-graph"' in r2.text
    assert 'data-testid="tile-tui"' not in r2.text


def test_js_n_appelle_jamais_demarrage_direct_sans_intention():
    for rel in (
        "app/web_hub/static/service_demand.js",
        "app/web_hub/static/hub_services_live.js",
        "app/web_hub/static/nokido_nav.js",
    ):
        txt = (ROOT / rel).read_text(encoding="utf-8")
        assert "/supervisor/" not in txt, f"{rel} ne doit jamais appeler /supervisor/"
        assert not re.search(r"/api/launcher/[^/]+/start", txt), f"{rel} ne doit pas appeler launcher start direct"
        assert not re.search(r"/api/services/[^/]+/start", txt), f"{rel} doit passer par /api/services/intention/open"
    sd = (ROOT / "app/web_hub/static/service_demand.js").read_text(encoding="utf-8")
    assert "visibilityState" in sd and "visibilitychange" in sd
    assert "/api/services/intention/open" in sd
    assert "/api/services/intention/heartbeat" in sd
    assert "/api/services/intention/close" in sd

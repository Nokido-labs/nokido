# -*- coding: utf-8 -*-
"""NR — Colonne de navigation sans 404, un seul menu sur /hub, style console :8766 (N6).

Couvre la consigne `nav_n6_colonne_propre_style_8766_20261123` :
  1. Toute entrée de `config/ui_navigation.json` sert (200 sans saut pour les pages internes,
     et page de démarrage N3 pour Graph/TUI/CTF/Recon quand le service dort — jamais 404).
  2. Aucune canonique sans slash final quand la route en exige un (ex. `/mcp_lab/`).
  3. `/hub?view=persona` est adressable directement ; `/services` est une page réelle ;
     `/ctf/` et `/recon/` servent la page N3 quand éteints (jamais 404).
  4. Un seul menu sur `/hub` : uniquement `#nokido-nav-aside`, aucune 2e barre latérale `.hub-aside` ;
     vues de la coquille exposées en barre d'onglets `.nk-tabs`.
  5. Jetons/CSS partagés (`nokido.css`, `nokido_nav.css`) alignés sur `:8766/forge/network`.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

NAV_JSON = ROOT / "config" / "ui_navigation.json"
TOML = ROOT / "proxy_deno" / "core" / "services.toml"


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
    token = "nr-n6-admin-token-42"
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
    mgr = si.ServiceIntentionManager(
        services_toml_path=TOML,
        sandbox_dir=tmp_path / "sandbox",
        probe_fn=lambda slug: bool(ready.get(slug, False)),
        wake_fn=lambda slug: {"ok": True, "service": slug},
        sleep_fn=lambda slug: {"ok": True, "service": slug},
        external_holders_fn=lambda slug: [],
        redteam_installed_fn=lambda: False,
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
    return authed, app, mgr, ready


def _routes_connues(app) -> set[str]:
    paths: set[str] = set()

    def _walk(routes, prefix: str = "") -> None:
        for r in routes:
            ctx = getattr(r, "include_context", None)
            if ctx is not None:
                _walk(ctx.included_router.routes, prefix + (ctx.prefix or ""))
            else:
                p = prefix + (getattr(r, "path", "") or "")
                if p:
                    paths.add(p)
                    # Un mount `/graph` sert aussi `/graph/`
                    if getattr(r, "app", None) is not None and not p.endswith("/"):
                        paths.add(p + "/")

    _walk(app.routes)
    return paths


def test_toutes_entrees_ui_navigation_ont_route_declaree_et_servent(web_client):
    authed, app, _, _ = web_client
    nav = json.loads(NAV_JSON.read_text(encoding="utf-8"))
    connues = _routes_connues(app)

    for rubrique in nav["rubriques"]:
        for entry in rubrique["entries"]:
            if entry.get("externe"):
                continue  # servie par un autre port local : contrat dans test_entree_externe_*
            canonical = entry["canonical"]
            base_path = canonical.split("?", 1)[0]
            assert base_path in connues, f"Route manquante pour {entry['slug']}: {canonical}"

            r = authed.get(canonical, headers={"Accept": "text/html"}, follow_redirects=False)
            if canonical in ("/graph/", "/tui/"):
                assert r.status_code == 307, f"{canonical} devrait rediriger vers /service/..."
                r_follow = authed.get(
                    r.headers["location"],
                    headers={"Accept": "text/html"},
                    follow_redirects=False,
                )
                assert r_follow.status_code == 200, f"{canonical} -> {r.headers['location']} != 200"
            else:
                assert r.status_code == 200, (
                    f"{entry['slug']} ({canonical}) doit servir 200 sans saut, reçu {r.status_code}"
                )


def test_aucune_canonique_sans_slash_final_si_route_exige_slash(web_client):
    authed, _, _, _ = web_client
    nav = json.loads(NAV_JSON.read_text(encoding="utf-8"))
    for rubrique in nav["rubriques"]:
        for entry in rubrique["entries"]:
            canonical = entry["canonical"]
            if canonical in ("/graph/", "/tui/") or entry.get("externe"):
                continue
            r = authed.get(canonical, headers={"Accept": "text/html"}, follow_redirects=False)
            assert r.status_code != 307, (
                f"{entry['slug']} ({canonical}) provoque un saut 307 (slash final manquant ?)"
            )
            assert r.status_code == 200


def test_entree_externe_pointe_le_loopback_et_ouvre_un_onglet():
    """Owner 08/12 : une entree `externe` (netcfg :7500/ui#dashboard) n'est pas servie par le
    hub web. Elle reste bornee : URL absolue vers le LOOPBACK seulement (jamais un hote distant
    depuis le menu), et rendue avec target=_blank. Une entree interne ne porte jamais le drapeau."""
    from app.web_hub.nav_commune import clear_navigation_cache, render_nav_sidebar

    nav = json.loads(NAV_JSON.read_text(encoding="utf-8"))
    externes = [e for r in nav["rubriques"] for e in r["entries"] if e.get("externe")]
    assert externes, "aucune entree externe : le lien netcfg du 08/12 a disparu"
    for e in externes:
        assert e["canonical"].startswith("http://127.0.0.1:"), e
    clear_navigation_cache()
    rendu = render_nav_sidebar("/hub")
    for e in externes:
        assert f'href="{e["canonical"]}" class="nk-nav-link" target="_blank" rel="noopener"' in rendu
    for r in nav["rubriques"]:
        for e in r["entries"]:
            if not e.get("externe"):
                assert e["canonical"].startswith("/"), f"entree interne non relative : {e['slug']}"


def test_persona_vue_adressable_directement_sur_hub(web_client):
    authed, _, _, _ = web_client
    r = authed.get("/hub?view=persona", headers={"Accept": "text/html"}, follow_redirects=False)
    assert r.status_code == 200
    assert "URLSearchParams" in r.text
    # N9 (23/11) : build CSP d'Alpine -> plus d'appel `hub('persona')` dans x-data (expression
    # interdite) ; la vue initiale passe par un attribut lu par le composant Alpine.data('hub').
    assert 'x-data="hub"' in r.text and 'data-view="persona"' in r.text
    assert "/api/hub/persona" in r.text

    # Anciennes URL redirigent proprement vers la canonique
    r_alias = authed.get("/persona", headers={"Accept": "text/html"}, follow_redirects=False)
    assert r_alias.status_code == 308
    assert r_alias.headers["location"] == "/hub?view=persona"


def test_services_page_reelle_consomme_api_services_etat(web_client):
    authed, _, _, _ = web_client
    r = authed.get("/services", headers={"Accept": "text/html"}, follow_redirects=False)
    assert r.status_code == 200
    assert "/api/services/etat" in r.text
    assert "/static/nokido.css" in r.text
    assert "nk-table-dense" in r.text


def test_ctf_et_recon_servent_page_demarrage_n3_jamais_404(web_client):
    authed, _, _, _ = web_client
    for path in ("/ctf/", "/recon/"):
        for accept in ("text/html", "*/*"):
            r = authed.get(path, headers={"Accept": accept}, follow_redirects=False)
            assert r.status_code == 200, f"{path} ({accept}) a rendu {r.status_code}"
            assert "nk-service-demand" in r.text
            assert "/static/service_demand.js" in r.text

    for slug in ("ctf", "recon"):
        r_svc = authed.get(f"/service/{slug}", headers={"Accept": "text/html"}, follow_redirects=False)
        assert r_svc.status_code == 200
        assert "nk-service-demand" in r_svc.text


def test_hub_un_seul_menu_et_style_console_8766(web_client):
    authed, _, _, _ = web_client
    r = authed.get("/hub", headers={"Accept": "text/html"}, follow_redirects=False)
    assert r.status_code == 200
    body = r.text
    # Un seul menu latéral (#nokido-nav-aside), aucune 2e barre latérale (.hub-aside)
    assert body.count('id="nokido-nav-aside"') == 1
    assert body.count("<aside") == 1
    assert 'class="hub-aside"' not in body
    # Onglets de la coquille intégrés dans la page
    assert "nk-tabs" in body
    assert 'data-testid="nav-accueil"' in body
    assert 'data-testid="nav-cap"' in body
    assert 'data-testid="nav-federation"' in body
    assert 'data-testid="nav-maison"' in body
    assert 'data-testid="nav-persona"' in body
    assert 'data-testid="nav-souverainete"' in body
    # Style console :8766 partagé (bandeau haut, barre vitaux, onglets)
    assert "nk-console-head" in body
    assert "nk-vitals-bar" in body
    assert "/static/nokido.css" in body


def test_css_partages_alignes_sur_tokens_8766():
    nokido_css = (ROOT / "app" / "web_hub" / "static" / "nokido.css").read_text(encoding="utf-8")
    nav_css = (ROOT / "app" / "web_hub" / "static" / "nokido_nav.css").read_text(encoding="utf-8")
    for cls in (".nk-console-head", ".nk-vitals-bar", ".nk-tabs", ".nk-table-dense"):
        assert cls in nokido_css, f"{cls} absent de app/web_hub/static/nokido.css"
    assert "var(--bg-1" in nav_css
    assert "var(--purple" in nav_css
    assert "var(--border" in nav_css
    assert "var(--text-primary" in nav_css

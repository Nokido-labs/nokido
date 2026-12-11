"""NR owner 08/12 « étends la campagne et corrige les rouges ».

Deux rouges de la campagne ui-acceptance n'etaient pas des pannes de page :
  * /reports/ : « Page.captureScreenshot : Unable to capture screenshot » -- echec de l'INSTRUMENT
    (capture pleine page), le service repondait. Repli zone visible, DIT (`derniere_capture`).
  * /dashboard : contrat « nokido hub / web hub » perime -- depuis N6 (23/11) la route atterrit sur /hub,
    ce titre n'existe plus. Le contrat juge la page servie : ses mots doivent exister dans la navigation.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


class _PageFactice:
    def __init__(self, pleine_ok: bool):
        self.pleine_ok = pleine_ok
        self.appels = []

    async def screenshot(self, path, full_page):
        self.appels.append(full_page)
        if full_page and not self.pleine_ok:
            raise RuntimeError("Protocol error (Page.captureScreenshot): Unable to capture screenshot")
        Path(path).write_bytes(b"png")


def _navigateur(page):
    import forge_playwright_browser as F

    br = object.__new__(F.PlaywrightBrowser)
    br._page = page
    return br


def test_capture_pleine_impossible_replie_sur_la_zone_visible_et_le_dit(tmp_path):
    page = _PageFactice(pleine_ok=False)
    br = _navigateur(page)
    sortie = asyncio.run(br.screenshot(tmp_path / "reports.png"))
    assert Path(sortie).is_file()
    assert page.appels == [True, False]
    assert br.derniere_capture == "zone_visible_repli"


def test_capture_pleine_reussie_ne_replie_pas(tmp_path):
    page = _PageFactice(pleine_ok=True)
    br = _navigateur(page)
    asyncio.run(br.screenshot(tmp_path / "ok.png"))
    assert page.appels == [True]
    assert br.derniere_capture == "pleine_page"


def test_contrat_dashboard_porte_sur_la_page_servie_pas_sur_un_titre_disparu():
    import forge_ui_campaign as C

    must = C.CONTRACTS["/dashboard"]["must"]
    assert "web hub" not in must and "nokido hub" not in must
    nav = json.dumps(json.loads((ROOT / "config" / "ui_navigation.json").read_text(encoding="utf-8")),
                     ensure_ascii=False).lower()
    for mot in must:
        assert mot in nav, "mot exige absent de la navigation servie : %s" % mot


# ── Catalogue des endpoints visibles (owner 08/12 : chaque endpoint visible reference) ──────────

def test_endpoint_vu_ne_retient_que_les_api_sans_query_et_octets_inconnus_non_zero():
    import forge_ui_campaign as C

    assert C.endpoint_vu("get", "http://h:7400/static/app.css", 200, "10") is None
    e = C.endpoint_vu("get", "http://h:7400/api/agents?x=1", 401, None)
    assert e == {"methode": "GET", "chemin": "/api/agents", "statut": 401, "octets": None}
    assert C.endpoint_vu("GET", "http://h/config/x.json", 200, "0")["octets"] == 0


def test_dedoublonnage_garde_le_pire_statut_et_compte_les_appels():
    import forge_ui_campaign as C

    vus = [C.endpoint_vu("GET", "/api/a", 200, "5"), C.endpoint_vu("GET", "/api/a?p=2", 503, "9")]
    (e,) = C.dedoublonner_endpoints(vus)
    assert e["statut"] == 503 and e["appels"] == 2


def test_catalogue_dit_les_intitules_sans_donnee_et_les_routes_non_mesurees():
    import forge_ui_campaign as C

    results = [
        {"route": "/postal", "label": "Postal", "final_url": "/postal",
         "endpoints": [C.endpoint_vu("GET", "/api/agents", 401, None),
                       C.endpoint_vu("GET", "/api/postal/stats", 200, "120")]},
        {"route": "/vide", "label": "Vide", "endpoints": [C.endpoint_vu("GET", "/api/rien", 200, "0")]},
        {"route": "/reports/", "label": "Rapports", "FAIL": "crash"},
    ]
    cat = C.catalogue_endpoints(results)
    sans = {(s["route"], s["endpoint"]) for s in cat["intitules_sans_donnee"]}
    assert ("/postal", "GET /api/agents") in sans and ("/vide", "GET /api/rien") in sans
    assert ("/postal", "GET /api/postal/stats") not in sans
    assert cat["non_mesurees"] == ["/reports/"]          # crash != « aucun endpoint »
    assert cat["endpoints"]["GET /api/agents"]["routes"] == ["/postal"]


def test_une_taille_non_annoncee_est_inconnue_jamais_rangee_saine():
    import forge_ui_campaign as C

    cat = C.catalogue_endpoints([{"route": "/x", "label": "X",
                                  "endpoints": [C.endpoint_vu("GET", "/api/flux", 200, None)]}])
    assert cat["intitules_sans_donnee"] == []
    assert cat["donnee_inconnue"] == [{"route": "/x", "endpoint": "GET /api/flux", "statut": 200}]


def test_un_flux_sse_est_range_a_part_ni_sain_ni_inconnu():
    import forge_ui_campaign as C

    cat = C.catalogue_endpoints([{"route": "/vitals", "label": "V",
                                  "endpoints": [C.endpoint_vu("GET", "/api/vitals/sse", 200, None)]}])
    assert cat["donnee_inconnue"] == [] and cat["intitules_sans_donnee"] == []
    assert cat["flux_non_mesures"] == [{"route": "/vitals", "endpoint": "GET /api/vitals/sse", "statut": 200}]


def test_le_lien_ouvrir_des_organes_va_directement_au_hub():
    # L'URL du manifeste est une ORIGINE sans chemin (http://127.0.0.1:7400) : mesure 08/12 apres
    # restart, la premiere correction (url == "/") laissait le saut en place.
    src = (ROOT / "app" / "web_hub" / "manifest_cards.py").read_text(encoding="utf-8")
    assert '_p.path in ("", "/")' in src and '+ "/hub"' in src and ">ouvrir</a>" in src


def test_toute_entree_du_menu_est_jugee_par_la_campagne():
    import json

    import forge_ui_campaign as C

    nav = json.loads((ROOT / "config" / "ui_navigation.json").read_text(encoding="utf-8"))
    jugees = {C._cle_route(r) for r, _ in C.ROUTES}
    manque = [e["canonical"] for rub in nav["rubriques"] for e in rub.get("entries", [])
              if str(e.get("canonical", "")).startswith("/") and C._cle_route(e["canonical"]) not in jugees]
    assert manque == [], "entrees du menu non jugees : %s" % manque


def test_menu_illisible_est_dit_et_ne_rend_rien(tmp_path, capsys):
    import forge_ui_campaign as C

    f = tmp_path / "nav.json"
    f.write_text("{pas du json", encoding="utf-8")
    assert C.routes_du_menu(nav_path=f) == []
    assert "ILLISIBLE" in capsys.readouterr().out


def test_nom_de_capture_valide_sous_windows_et_corps_sans_menu():
    src = (ROOT / "tools" / "forge_ui_campaign.py").read_text(encoding="utf-8")
    assert "re.sub(r'[<>:\"\\\\|?*=&]', \"_\"" in src          # /hub?view=persona -> OSError 22 sinon
    assert '"corps_head": _corps' in src and "[role=navigation]" in src


def test_doc_organes_est_jugee_par_la_campagne():
    import forge_ui_campaign as C

    assert "/forge/doc-organes" in [r for r, _ in C.ROUTES]


def test_les_retours_vont_directement_au_hub_sans_double_saut():
    web = ROOT / "app" / "web_hub"
    assert '<a href="/">&larr; Hub</a>' not in (web / "launcher_html.py").read_text(encoding="utf-8")
    assert '<a href="/">Tuiles</a>' not in (web / "provider_views.py").read_text(encoding="utf-8")
    rbac = (web / "rbac_views.py").read_text(encoding="utf-8")
    assert '<a href="/">' not in rbac and '<a href="/hub">' in rbac


def test_une_vue_adressable_view_est_une_destination_distincte():
    import forge_ui_campaign as C

    accueil = C.resous_destination("/hub", {}, exclus=())
    persona = C.resous_destination("/hub?view=persona", {}, exclus=())
    assert accueil["finale"] == "/hub" and persona["finale"] == "/hub?view=persona"
    assert C.resous_destination("/hub?x=1", {}, exclus=())["finale"] == "/hub"   # seule view fait identite


def test_le_gate_ne_conseille_plus_un_sandbox_refuse_par_le_hub():
    gate = (ROOT / "tools" / "hook_capability_gate.py").read_text(encoding="utf-8")
    assert 'run action=shell sandbox=\\"online\\"' not in gate
    assert "trusted_script path=tools/NOM.py" in gate

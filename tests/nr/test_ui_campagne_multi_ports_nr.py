"""NR — la campagne UI couvre toutes les interfaces web (multi-ports) sans tuer la passe si un port est fermé.
Livraison AGY 991f549fe (audit GUI owner 23/11), intégrée par fusion 3 voies."""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_ui_campaign as m  # noqa: E402


def test_url_de_trois_formes():
    assert m.url_de("/rag") == m.BASE + "/rag"
    assert m.url_de("@8766/forge/rings") == m.HUB_BASE + "/forge/rings"
    for port in ("7474", "7401", "7430", "7500"):
        assert m.url_de("@%s/" % port) == "http://127.0.0.1:%s/" % port


def test_routes_multi_ports_presentes():
    routes = {p for p, _ in m.ROUTES}
    for attendu in ("@7401/", "@7430/", "/graph/", "@7500/"):
        assert attendu in routes, f"route multi-port absente de ROUTES : {attendu}"
    # 23/11 (Chrome) : :7420 en direct refuse /static/* (garde a jeton, forge_graph_explorer.py:73) ; le navigateur
    # passe par le relais du portail /graph/, l'adresse canonique. Auditer :7420 direct jugerait un acces interne.
    assert "@7420/" not in routes
    # 23/11 : NokidoGraph :7474 est DISABLED par choix owner (services.toml, un seul explorateur) ; l'explorateur
    # actif est NokidoGraphExplorer :7420. Auditer :7474 = juger un service volontairement eteint.
    assert "@7474/" not in routes


def test_port_ferme_classe_non_juge_jamais_contrat_viole():
    results = [
        {"route": "@7474/", "FAIL": "Error: page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1:7474/"},
        {"route": "@7430/", "FAIL": "Error: page.goto: NS_ERROR_CONNECTION_REFUSED at http://127.0.0.1:7430/"},
        {"route": "/rag", "contract_ok": True, "redirected_login": False},
    ]
    infra, auth_ko, ko = m._classer_routes(results)
    assert [r["route"] for r in infra] == ["@7474/", "@7430/"]
    assert not auth_ko
    assert not ko

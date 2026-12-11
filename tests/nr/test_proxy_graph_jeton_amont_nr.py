"""NR 23/11 (owner, Chrome) : « la page graph ne rend rien si tu cliques sur des boutons ! ». Le relais du portail
/graph/ transmettait les requetes a NokidoGraphExplorer :7420 SANS le jeton que son garde exige
(app/forge_graph_explorer.py:73) : POST /graph/api/load/generator -> 401, et la page n'affichait rien. Le relais
ajoute le jeton COTE SERVEUR pour cette cible seulement ; le navigateur ne le voit jamais."""
import sys
from pathlib import Path

import httpx
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.testclient import TestClient

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE), str(RACINE / "app")]

from app.web_hub import proxy as P  # noqa: E402


def _relais(cible, vus):
    def _amont(req: httpx.Request) -> httpx.Response:
        vus.append(dict(req.headers))
        # Flux, comme un vrai amont : le relais lit la reponse en `stream=True`.
        return httpx.Response(200, headers={"content-type": "application/json"},
                              stream=httpx.ByteStream(b'{"ok": true}'))

    rp = P.ReverseProxy(target=cible)
    rp._client = httpx.AsyncClient(transport=httpx.MockTransport(_amont))
    return TestClient(Starlette(routes=[Mount("/graph", app=rp)]))


def test_le_relais_du_graphe_porte_le_jeton_amont(monkeypatch):
    monkeypatch.setenv("FORGE_MCP_TOKEN", "jeton-de-test")
    vus = []
    r = _relais("http://127.0.0.1:7420", vus).post("/graph/api/load/generator", json={"n": 5})
    assert r.status_code == 200
    assert vus and vus[0].get("authorization") == "Bearer jeton-de-test"
    assert "jeton-de-test" not in r.text


def test_une_autre_cible_ne_recoit_aucun_jeton(monkeypatch):
    monkeypatch.setenv("FORGE_MCP_TOKEN", "jeton-de-test")
    vus = []
    _relais("http://127.0.0.1:7410", vus).get("/graph/api/status")
    assert vus and "authorization" not in vus[0]


def test_sans_jeton_disponible_rien_n_est_invente(monkeypatch):
    monkeypatch.delenv("FORGE_MCP_TOKEN", raising=False)
    monkeypatch.setattr(P, "_secret_amont", lambda nom: None)
    vus = []
    _relais("http://127.0.0.1:7420", vus).get("/graph/api/status")
    assert vus and "authorization" not in vus[0]

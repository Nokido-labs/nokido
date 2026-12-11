"""NR lot 1 temoin OpenObserve (decision owner 24/11, rouvert 25/11, repris par Claude 30/11) : lecteur UNIQUE.

`lire_serie(flux, fenetre_s)` -> [(ts_s, valeur)] lu dans OO ; OO absent, illisible ou refus -> None (INCONNU), jamais
une valeur inventee ; serie lue mais vide -> [] (distinct d'INCONNU). Faux serveur OO local, aucun reseau externe.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import tools.forge_otel_export as oe


class _FauxOO(BaseHTTPRequestHandler):
    hits: list = []
    statut = 200
    vu: dict = {}

    def do_POST(self):  # noqa: N802 - API http.server
        n = int(self.headers.get("Content-Length") or 0)
        _FauxOO.vu = {"path": self.path, "auth": self.headers.get("Authorization"),
                      "corps": json.loads(self.rfile.read(n) or b"{}")}
        self.send_response(_FauxOO.statut)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"hits": _FauxOO.hits}).encode())

    def log_message(self, *a):
        pass


@pytest.fixture
def faux_oo(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _FauxOO)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("LAFORGE_OO_URL", "http://127.0.0.1:%d/api/default" % srv.server_address[1])
    monkeypatch.setattr(oe, "_secret_oo", lambda: "mot-de-passe-de-test")
    yield _FauxOO
    srv.shutdown()


def test_lit_une_serie_triee(faux_oo):
    faux_oo.statut = 200
    faux_oo.hits = [{"_timestamp": 2_000_000, "value": 0.5}, {"_timestamp": 1_000_000, "value": 0.25}]
    s = oe.lire_serie("system_cpu_utilization", fenetre_s=300)
    assert s == [(1.0, 0.25), (2.0, 0.5)]
    assert faux_oo.vu["path"].startswith("/api/default/_search")
    assert faux_oo.vu["auth"].startswith("Basic ")
    assert '"system_cpu_utilization"' in faux_oo.vu["corps"]["query"]["sql"]


def test_serie_vide_est_lue_pas_inconnue(faux_oo):
    faux_oo.statut = 200
    faux_oo.hits = []
    assert oe.lire_serie("system_cpu_utilization", fenetre_s=60) == []


def test_refus_ou_absence_rend_inconnu(faux_oo, monkeypatch):
    faux_oo.statut = 401
    assert oe.lire_serie("system_cpu_utilization") is None
    monkeypatch.setenv("LAFORGE_OO_URL", "http://127.0.0.1:9/api/default")   # personne n'ecoute
    assert oe.lire_serie("system_cpu_utilization") is None


def test_secret_absent_ou_flux_invalide_rend_inconnu(faux_oo, monkeypatch):
    assert oe.lire_serie('flux"; DROP') is None          # nom de flux non conforme : jamais injecte dans le SQL
    monkeypatch.setattr(oe, "_secret_oo", lambda: None)
    assert oe.lire_serie("system_cpu_utilization") is None

"""NR 08/12 -- une route admin appelee SANS portee n'accepte qu'un JWT ADMIN (`admin:*`), jamais un JWT etroit.

Audit secu 08/12 (skill Cloudflare, quick), candidat `hub/admin-jwt-no-scope` CONFIRME sur pieces : `_admin_tok_ok`
passait `required_scope=None` a `verify_token`, qui accepte alors TOUT JWT valide. `/mcp/batch` (et toute route
admin sans portee declaree) executait donc en ring 0 pour un porteur d'un JWT etroit (`rag:query`, ou un JWT
utilisateur emis par forge_user_layer). Correctif : sans portee demandee, le chemin JWT exige `admin:*`.
Harnais : `_fonction_du_hub` de test_guichet_seul_2b2_nr (le hub n'est pas importe).
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tests" / "nr"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from test_guichet_seul_2b2_nr import _fonction_du_hub  # noqa: E402

PORTEES = {"jwt.etroit.nr": ["rag:query"], "jwt.admin.nr": ["admin:*"], "jwt.services.nr": ["services:start"]}


@pytest.fixture()
def admin_tok_ok(monkeypatch):
    jwt = importlib.import_module("nokido_agent.app.forge_auth_jwt")
    demandes = []

    def _verify(tok, required_scope=None, leeway_s=30):
        demandes.append(required_scope)
        accordees = PORTEES.get(tok)
        if accordees is None:
            return None
        if required_scope is not None and not jwt._scope_matches(required_scope, accordees):
            return None
        return {"sub": "nr", "scope": accordees}

    monkeypatch.setattr(jwt, "verify_token", _verify)
    fs = importlib.import_module("nokido_agent.app.forge_secrets")
    monkeypatch.setattr(fs, "get_secret", lambda k, required=False: None)
    monkeypatch.delenv("FORGE_MCP_TOKEN", raising=False)
    monkeypatch.delenv("LAFORGE_NO_AUTH", raising=False)
    refus = []
    f = _fonction_du_hub("_admin_tok_ok", {
        "_journaliser_refus_admin": lambda req, tok, motif, scope: refus.append(motif),
        "_ADMIN_ORGANES": frozenset(),
        "logger": __import__("logging").getLogger("nr"),
    })
    return f, demandes, refus


class _Req:
    def __init__(self, jeton):
        self.headers = {"authorization": "Bearer " + jeton}
        self.client = None
        self.method = "POST"
        self.scope = {"path": "/mcp/batch"}


def test_jwt_etroit_refuse_sur_route_admin_sans_portee(admin_tok_ok):
    f, demandes, refus = admin_tok_ok
    assert f(_Req("jwt.etroit.nr")) is False, "un JWT rag:query ouvre une route admin (ring 0)"
    assert demandes and demandes[0] == "admin:*"


def test_jwt_admin_accepte_sur_route_admin_sans_portee(admin_tok_ok):
    f, _, _ = admin_tok_ok
    assert f(_Req("jwt.admin.nr")) is True


def test_portee_explicite_de_l_appelant_inchangee(admin_tok_ok):
    f, demandes, _ = admin_tok_ok
    assert f(_Req("jwt.services.nr"), required_scope="services:start") is True
    assert demandes[-1] == "services:start"
    assert f(_Req("jwt.etroit.nr"), required_scope="services:start") is False

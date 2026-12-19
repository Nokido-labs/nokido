from __future__ import annotations

import inspect

import forge_authz_shadow


def test_temps2_anonyme_sur_route_absente_est_shadow_deny():
    res = forge_authz_shadow.decider("/api/agents", -1, "", "anonyme")
    assert res["decision"] == "SHADOW_DENY"
    assert res["classe"] == "AUTH"


def test_temps2_anonyme_sur_health_et_well_known_est_shadow_allow():
    for route in ("/health", "/.well-known/jwks.json"):
        res = forge_authz_shadow.decider(route, -1, "", "anonyme")
        assert res["decision"] == "SHADOW_ALLOW", f"{route} devrait etre SHADOW_ALLOW"
        assert res["classe"] == "PUBLIC"


def test_temps2_identite_prouvee_sur_route_absente_est_shadow_allow():
    res = forge_authz_shadow.decider("/api/agents", 2, "agt_test", "bearer")
    assert res["decision"] == "SHADOW_ALLOW"
    assert res["classe"] == "AUTH"


def test_temps2_interne_observe_reste_inchange(monkeypatch):
    route = "/api/interne/observe_test"
    monkeypatch.setitem(forge_authz_shadow.INTERNE_OBSERVE, route, "appelant interne observe")
    auth, _motif = forge_authz_shadow.authentification_de(route)
    assert auth == "UNKNOWN"
    res = forge_authz_shadow.decider(route, -1, "", "anonyme")
    assert res["decision"] == "AUTHZ_UNKNOWN"


def test_temps2_signature_decider_sans_pid_ni_process():
    params = set(inspect.signature(forge_authz_shadow.decider).parameters.keys())
    assert "pid" not in params
    assert "process" not in params

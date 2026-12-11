"""NR : le lag de l'event loop (>= 1 s, 3 pics / 60 s) deleste les DIFFERABLE et epargne VITAL."""
from __future__ import annotations

from nokido_agent.app import forge_loop_sentinel as ls
from nokido_agent.app import forge_resource_manager as rm


def _reset_sentinel():
    ls._lag_pics_ts.clear()


# Doublure de services.toml : declarations REELLES lues par `classe_hamilton`
# (essential / wave / heartbeat_tier / neverSleep), pas une cle inventee.
_TOML = {
    "svc_diff": {"essential": False, "wave": 5, "heartbeat_tier": "slow"},
    "svc_vital": {"essential": True, "wave": 1},
}
_REGISTRE = {"svc_diff": 1001, "svc_vital": 1002}


def test_doublure_classes_attendues_nr():
    assert rm.classe_hamilton(_TOML["svc_diff"], False) == "DIFFERABLE"
    assert rm.classe_hamilton(_TOML["svc_vital"], True) == "VITAL"


def test_lag_declenche_delestage_differable_nr():
    _reset_sentinel()
    for _ in range(3):
        ls._record_lag(1200.0)
    pics = ls.stats()["lag_pics_60s"]
    assert pics >= 3

    res = rm.regulation_lag(
        pics, _TOML, _REGISTRE,
        est_critique=lambda name: name == "svc_vital",
    )
    delestes = [d["service"] for d in res["delester"]]
    epargnes = [e["service"] for e in res["epargnes"]]
    assert "svc_diff" in delestes
    assert "svc_vital" not in delestes
    assert "svc_vital" in epargnes


def test_lag_isole_ne_deleste_pas_nr():
    _reset_sentinel()
    ls._record_lag(1500.0)
    pics = ls.stats()["lag_pics_60s"]
    assert pics == 1

    res = rm.regulation_lag(
        pics, _TOML, _REGISTRE,
        est_critique=lambda name: name == "svc_vital",
    )
    assert res["delester"] == []

"""NR 25/11 (owner « CPU a 93 % = pas du tout ! ») : le garde d'admission refusait un run_job sur UN tick du sampler
(« RISQUE EMBOLIE CPU (93.0% > 90.0%, mesure sur tick du sampler) ») alors que psutil mesurait 15-24 %. Un tick haut
ne decide plus seul : contre-mesure directe, le MINIMUM des deux observateurs fait foi (RULES_SONDE_UNIQUE)."""
import time

import psutil

from nokido_agent.app import forge_lane_admission as la
from nokido_agent.app import forge_resource_manager as rm


def _snap(cpu):
    return lambda: {"ts": time.time(), "cpu_pct": cpu}


def test_tick_haut_contredit_par_mesure_directe(monkeypatch):
    monkeypatch.setattr(rm, "get_snapshot", _snap(93.0))
    monkeypatch.setattr(psutil, "cpu_percent", lambda interval=None, percpu=False: 20.0)
    h = la._get_system_health()
    assert h["cpu_pct"] == 20.0 and h.get("cpu_sampler_pct") == 93.0 and "contre" in h["source"]


def test_saturation_vue_par_les_deux_reste_saturee(monkeypatch):
    monkeypatch.setattr(rm, "get_snapshot", _snap(93.0))
    monkeypatch.setattr(psutil, "cpu_percent", lambda interval=None, percpu=False: 97.0)
    assert la._get_system_health()["cpu_pct"] == 93.0


def test_tick_bas_sans_contre_mesure(monkeypatch):
    monkeypatch.setattr(rm, "get_snapshot", _snap(30.0))

    def _interdit(*a, **k):
        raise AssertionError("pas de contre-mesure sous le seuil")

    monkeypatch.setattr(psutil, "cpu_percent", _interdit)
    assert la._get_system_health()["cpu_pct"] == 30.0

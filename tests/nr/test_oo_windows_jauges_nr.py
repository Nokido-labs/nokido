"""NR 30/11 (owner : « étends otel et openobserve aux métrics windows ») : les jauges Windows exportent le DETAIL lu
par les capteurs du corps (tags de pool noyau, detenteurs de handles tous comptes), cardinalite bornee, et rien
d'invente quand le capteur est illisible."""

from __future__ import annotations

import pytest

pytest.importorskip("opentelemetry.metrics")

import tools.forge_otel_export as oe  # noqa: E402
from nokido_agent.app import forge_resource_manager as rm  # noqa: E402


class _FauxMeter:
    def __init__(self):
        self.jauges = {}

    def create_observable_gauge(self, nom, callbacks, unit=""):
        self.jauges[nom] = callbacks[0]


@pytest.fixture
def meter(monkeypatch):
    monkeypatch.setitem(oe._METRIQUES, "inst_windows", False)
    monkeypatch.setitem(oe._METRIQUES, "windows_cache", None)
    m = _FauxMeter()
    return m


def test_jauges_portent_tags_et_handles(meter, monkeypatch):
    monkeypatch.setattr(rm, "tags_pool_noyau", lambda **k: [
        {"tag": "FMfn", "pagine_mo": 9632.6, "non_pagine_mo": 0.0, "allocs_vivantes": 28243849}])
    monkeypatch.setattr(rm, "processus_systeme", lambda: [
        {"pid": 4, "nom": "System", "handles": 21598}, {"pid": 9, "nom": "x.exe", "handles": 3}] +
        [{"pid": 100 + i, "nom": "p%d" % i, "handles": i} for i in range(20)])
    oe._enregistrer_jauges_windows(meter)
    pag = meter.jauges["nokido.windows.pool.pagine"](None)
    assert pag[0].value == pytest.approx(9632.6 * 2 ** 20) and pag[0].attributes["nokido.pool.tag"] == "FMfn"
    assert meter.jauges["nokido.windows.pool.allocs"](None)[0].value == 28243849
    h = meter.jauges["nokido.windows.process.handles"](None)
    assert len(h) == 10 and h[0].attributes["process.executable.name"] == "System"


def test_capteur_illisible_aucune_observation_inventee(meter, monkeypatch):
    def casse(**k):
        raise OSError("refuse")
    monkeypatch.setattr(rm, "tags_pool_noyau", casse)
    oe._enregistrer_jauges_windows(meter)
    assert meter.jauges["nokido.windows.pool.pagine"](None) == []
    assert meter.jauges["nokido.windows.process.handles"](None) == []

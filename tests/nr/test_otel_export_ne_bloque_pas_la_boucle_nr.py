# -*- coding: utf-8 -*-
"""NR : export_span ne bloque JAMAIS la boucle asyncio sur la sonde du collecteur.

Constat 2026-11-20 (logs/loop_lag.log) : export_span -> _get_tracer -> _collector_present
faisait une connexion TCP SYNCHRONE dans la boucle ; collecteur absent = la boucle
entiere attendait le delai de connexion (4 s a 10 s).

Ce NR verifie, avec une sonde factice qui dort 2 s :
(a) une coroutine concurrente n'est pas retardee de plus de 200 ms par export_span ;
(b) 20 appels successifs ne declenchent qu'UNE sonde pendant la duree de vie du cache.

Pur : aucune connexion reelle, aucun service.
"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_otel_export as OTEL  # noqa: E402


def _reset():
    OTEL._tracer = None
    OTEL._disabled_reason = None
    OTEL._probe_state = None
    OTEL._probe_ts = 0.0
    OTEL._probe_inflight = False


def _attendre_sonde(delai=5.0):
    fin = time.monotonic() + delai
    while OTEL._probe_inflight and time.monotonic() < fin:
        time.sleep(0.02)


def test_export_span_ne_bloque_pas_la_boucle(monkeypatch):
    _reset()
    appels = []

    def _sonde_lente(endpoint):
        appels.append(endpoint)
        time.sleep(2.0)  # collecteur absent : le delai de connexion
        return False

    monkeypatch.setattr(OTEL, "_collector_present", _sonde_lente)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:59998")

    retards = []

    async def _concurrente():
        for _ in range(20):
            t0 = time.monotonic()
            await asyncio.sleep(0.01)
            retards.append(time.monotonic() - t0 - 0.01)

    async def _export_repete():
        for _ in range(20):
            OTEL.export_span("boucle_test", "abc", duration_ms=1)
            await asyncio.sleep(0)

    async def _principal():
        await asyncio.gather(_concurrente(), _export_repete())

    try:
        asyncio.run(_principal())
        assert max(retards) < 0.2, "export_span a bloque la boucle : retard %.3f s" % max(retards)
    finally:
        _attendre_sonde()
        _reset()


def test_vingt_exports_ne_declenchent_qu_une_sonde(monkeypatch):
    _reset()
    appels = []

    def _sonde_lente(endpoint):
        appels.append(endpoint)
        time.sleep(2.0)
        return False

    monkeypatch.setattr(OTEL, "_collector_present", _sonde_lente)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:59998")

    async def _rafale():
        for _ in range(20):
            OTEL.export_span("rafale", "abc", duration_ms=1)
            await asyncio.sleep(0)

    try:
        asyncio.run(_rafale())
        _attendre_sonde()
        # Sonde terminee : l'absence est memorisee, aucun nouvel appel.
        for _ in range(20):
            OTEL.export_span("rafale", "abc", duration_ms=1)
        assert len(appels) == 1, "une seule sonde par periode de cache, obtenu %d" % len(appels)
    finally:
        _attendre_sonde()
        _reset()

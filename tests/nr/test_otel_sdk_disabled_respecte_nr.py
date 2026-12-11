# -*- coding: utf-8 -*-
"""NR -- 24/11 OTEL_SDK_DISABLED est un INTERRUPTEUR, les metriques le respectent et le disent.

Le lot A (19a01c1a0) retirait la variable le temps de creer le MeterProvider : une fuite de test
(test_ask_vide_identite_nr la posait a l'import) etait corrigee dans la PRODUCTION, et l'interrupteur
standard ne coupait plus rien. Contrat :
(a) OTEL_SDK_DISABLED=true -> _init_metriques rend False, la panne NOMME l'interrupteur, la variable reste posee ;
(b) sans la variable -> les metriques s'arment (lecteur en memoire, sans reseau).
"""
import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytest.importorskip("opentelemetry.sdk.metrics")


def _module():
    spec = importlib.util.spec_from_file_location("forge_otel_export_nr_interrupteur", ROOT / "tools" / "forge_otel_export.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _lecteur():
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader
    return InMemoryMetricReader()


def test_interrupteur_pose_metriques_coupees_et_dites(monkeypatch):
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    m = _module()
    assert m._init_metriques(lecteur=_lecteur(), fil_surfaces=False) is False
    assert "OTEL_SDK_DISABLED" in m._METRIQUES.get("panne", "")
    assert os.environ.get("OTEL_SDK_DISABLED") == "true"


def test_publier_vitaux_ne_leve_pas_mais_dit_sa_panne(monkeypatch):
    m = _module()

    def _boom(row, snap=None):
        raise RuntimeError("aplatir en panne")

    monkeypatch.setattr(m, "aplatir", _boom)
    m.publier_vitaux({"x": 1})
    assert "aplatir en panne" in m._METRIQUES.get("panne", "")


def test_sans_interrupteur_metriques_armees(monkeypatch):
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    m = _module()
    assert m._init_metriques(lecteur=_lecteur(), fil_surfaces=False) is True
    assert m._METRIQUES.get("meter") is not None

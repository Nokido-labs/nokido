"""NR 30/11 : `forge_otel_export.lire_serie` melangeait les series d'un flux multi-etiquettes.

Mesure (job_aafad47dd034) : `nokido_windows_pool_pagine` porte une serie PAR tag de pool (etiquette `nokido_pool_tag` :
FMfn, File, IoNm, Ntfc, D2d...). Lu sans filtre, le flux rendait premier=0 (un tag vide) et dernier=10 088 769 126
(FMfn) : une « pente » de 10,5 Mo/h fabriquee par le melange. Contrat : flux a plusieurs series sans filtre = None
(ILLISIBLE, jamais une valeur inventee) ; filtre `etiquettes` valide = clause WHERE ; valeur d'etiquette non conforme =
None (jamais injectee dans le SQL)."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "tools", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_otel_export as f  # noqa: E402


class _Rep(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _brancher(monkeypatch, hits):
    vus = []

    def faux_urlopen(req, timeout=None):
        vus.append(json.loads(req.data.decode())["query"]["sql"])
        return _Rep(json.dumps({"hits": hits}).encode())

    monkeypatch.setattr(f, "_secret_oo", lambda: "x")
    monkeypatch.setattr("urllib.request.urlopen", faux_urlopen)
    return vus


def test_flux_multi_series_sans_filtre_illisible(monkeypatch):
    _brancher(monkeypatch, [
        {"_timestamp": 1_000_000, "value": 0.0, "__hash__": 1, "nokido_pool_tag": "File"},
        {"_timestamp": 2_000_000, "value": 10_088_769_126.4, "__hash__": 2, "nokido_pool_tag": "FMfn"},
    ])
    assert f.lire_serie("nokido_windows_pool_pagine") is None, "series melangees rendues comme une seule"


def test_filtre_etiquette_dans_le_sql(monkeypatch):
    vus = _brancher(monkeypatch, [
        {"_timestamp": 1_000_000, "value": 9.0e9, "__hash__": 2, "nokido_pool_tag": "FMfn"},
        {"_timestamp": 2_000_000, "value": 9.1e9, "__hash__": 2, "nokido_pool_tag": "FMfn"},
    ])
    s = f.lire_serie("nokido_windows_pool_pagine", etiquettes={"nokido_pool_tag": "FMfn"})
    assert s == [(1.0, 9.0e9), (2.0, 9.1e9)]
    assert "nokido_pool_tag" in vus[0] and "'FMfn'" in vus[0]


def test_valeur_etiquette_non_conforme_jamais_injectee(monkeypatch):
    vus = _brancher(monkeypatch, [])
    assert f.lire_serie("nokido_windows_pool_pagine", etiquettes={"nokido_pool_tag": "x' OR '1'='1"}) is None
    assert f.lire_serie("nokido_windows_pool_pagine", etiquettes={"tag; DROP": "FMfn"}) is None
    assert vus == [], "une etiquette non conforme a atteint le SQL"


def test_flux_mono_serie_inchange(monkeypatch):
    _brancher(monkeypatch, [
        {"_timestamp": 2_000_000, "value": 2.0, "__hash__": 7},
        {"_timestamp": 1_000_000, "value": 1.0, "__hash__": 7},
    ])
    assert f.lire_serie("nokido_vitaux_mem_pool_pagine_mo") == [(1.0, 1.0), (2.0, 2.0)]

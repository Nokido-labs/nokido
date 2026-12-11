"""NR -- census vivant des providers LLM (section I, consigne ui_lot_owner_20261123_soir).

Teste le VRAI `census_providers` (aucun mock de la fonction testee) ; seules les sources
(`get_all_quotas`) sont injectees pour fixer les cas. Regle : absent = « non mesurable » + raison.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nokido_agent.app import forge_quota_tracker as fqt  # noqa: E402


def _source(monkeypatch):
    def fake(fetch_live=False):
        return {"ts": "t", "providers": {
            "groq": {"local_24h": {"ok": True, "source": "token_usage_24h", "rows": [
                {"n_calls": 10, "avg_lat_ms": 100.0}, {"n_calls": 30, "avg_lat_ms": 200.0}]},
                "live": {"ok": True, "remaining_requests": "1500"}},
            "openrouter": {"local_24h": {"ok": True, "rows": []},
                           "live": {"ok": True, "limit_remaining_usd": 0}},
            "gemini": {"local_24h": {"ok": True, "rows": []},
                       "live": {"ok": False, "error": "no headers cached yet"}},
            "mistral": {"local_24h": {"ok": False, "error": "db"}, "live": {}},
            "casse": {"error": "boom"},
        }}
    monkeypatch.setattr(fqt, "get_all_quotas", fake)


def _by(monkeypatch):
    _source(monkeypatch)
    return {r["provider"]: r for r in fqt.census_providers()["providers"]}


def test_appels_et_latence_ponderee(monkeypatch):
    g = _by(monkeypatch)["groq"]
    assert g["appels"] == 40
    assert g["latence_ms"] == 175.0  # (10*100+30*200)/40


def test_quota_mesurable_zero_reste_un_vrai_zero(monkeypatch):
    q = _by(monkeypatch)["openrouter"]["quota"]
    assert q["mesurable"] is True and q["valeur"] == 0


def test_quota_non_mesurable_dit_pourquoi(monkeypatch):
    q = _by(monkeypatch)["gemini"]["quota"]
    assert q["mesurable"] is False
    assert q["valeur"] == "non mesurable" and "headers" in q["raison"]


def test_source_illisible_n_invente_pas_zero(monkeypatch):
    m = _by(monkeypatch)
    assert m["mistral"]["appels"] is None
    assert m["casse"]["appels"] is None and m["casse"]["quota"]["raison"] == "boom"


def test_erreurs_non_mesurables_avec_raison(monkeypatch):
    g = _by(monkeypatch)["groq"]
    assert g["erreurs"] == "non mesurable" and g["erreurs_raison"]


def test_route_census_declaree():
    src = (ROOT / "app/web_hub/provider_views.py").read_text(encoding="utf-8")
    assert '"/api/providers/census"' in src

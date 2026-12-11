# -*- coding: utf-8 -*-
"""NR 23/11 (audit GUI owner) : /llm_dashboard (/providers) doit afficher
« interdit par politique » pour une cle interdite par politique owner, jamais
« cle absente », et masquer le bouton d'enregistrement au coffre.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "app")]


def test_api_catalogue_relaie_disabled_by_policy(monkeypatch):
    import app.web_hub.provider_views as PV  # noqa: PLC0415

    async def _faux_vers_hub(methode, chemin, json_corps=None, delai=8.0, sujet=None):
        assert methode == "GET"
        assert chemin == "/api/providers"
        return 200, [
            {
                "name": "claude_sonnet",
                "tier": "paid_api",
                "capabilities": ["chat"],
                "context": 200000,
                "quota": "paid",
                "vault_key": "ANTHROPIC_API_KEY",
                "has_key": False,
                "notes": "Anthropic",
                "perime": None,
                "monthly_calls": 0,
                "daily_calls": 0,
                "disabled_by_policy": "DISABLED_BY_POLICY: ANTHROPIC_API_KEY interdite",
            },
            {
                "name": "groq_llama",
                "tier": "free",
                "capabilities": ["chat"],
                "context": 128000,
                "quota": "free",
                "vault_key": "GROQ_API_KEY",
                "has_key": False,
                "notes": "Groq",
                "perime": None,
                "monthly_calls": 0,
                "daily_calls": 0,
                "disabled_by_policy": None,
            },
        ]

    monkeypatch.setattr(PV, "_vers_hub", _faux_vers_hub)
    monkeypatch.setattr(PV, "_inscriptions_par_cle", lambda: {})

    resp = asyncio.run(PV.api_catalogue())
    assert resp.status_code == 200
    data = json.loads(resp.body.decode("utf-8"))
    assert data["ok"] is True
    by_name = {p["name"]: p for p in data["providers"]}
    assert by_name["claude_sonnet"]["disabled_by_policy"] == (
        "DISABLED_BY_POLICY: ANTHROPIC_API_KEY interdite"
    )
    assert by_name["groq_llama"]["disabled_by_policy"] is None


def test_js_porte_branche_disabled_by_policy():
    js_path = ROOT / "app" / "web_hub" / "static" / "providers.js"
    js = js_path.read_text(encoding="utf-8")
    assert "p.disabled_by_policy" in js, "providers.js doit tester p.disabled_by_policy"
    assert "interdit par politique" in js, "providers.js doit afficher 'interdit par politique'"
    assert "if (!p.disabled_by_policy)" in js, (
        "providers.js doit masquer l'action coffre quand disabled_by_policy est actif"
    )
    # Relecture 23/11 : « tester » appelait encore le fournisseur interdit -> desactive, motif en infobulle.
    assert "if (p.disabled_by_policy) { tester.disabled = true; tester.title = p.disabled_by_policy; }" in js

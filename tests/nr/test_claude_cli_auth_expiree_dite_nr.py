# -*- coding: utf-8 -*-
"""NR 05/12 soir (job_b924882c2518) : session claude.ai expiree -> `claude -p` repond en TEXTE « Failed to authenticate:
your claude.ai login expired. Claude Code tried ... (Claude Console) instead, but it doesn't have enough credit » ;
ClaudeCLI le rendait comme une REPONSE (jure « inexploitable (259 car.) », cause tue) et la CLI se rabat sur l'org
Console = API facturee (interdite par l'owner). Echec d'auth ou de credit = EchecSortieCLI DIT, par le relais comme
en direct ; une vraie reponse passe."""
import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_agent_proxy as P  # noqa: E402

REEL = ("Failed to authenticate: your claude.ai login expired. Claude Code tried “user's Individual Org” "
        "(Claude Console) instead, but it doesn't have enough credit. Run `claude auth login` to sign in again, or add "
        "funds: https://platform.claude.com/settings/billing")


def test_detecteur_reconnait_auth_et_credit():
    assert P._echec_auth_claude(REEL)
    assert P._echec_auth_claude("Credit balance is too low")
    assert P._echec_auth_claude("Invalid API key · Please run /login")
    assert P._echec_auth_claude("PONG") is None
    assert P._echec_auth_claude('[{"n": 1, "verdict": "SUPPORTED"}]') is None


def test_voie_relais_leve_echec_dit(monkeypatch):
    import io
    import json
    import urllib.request

    class _R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.delenv("LAFORGE_AGY_RELAY_INTERNE", raising=False)
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _R(json.dumps({"response": REEL}).encode()))
    with pytest.raises(P.EchecSortieCLI) as e:
        asyncio.run(P.ClaudeCLI().ask("juge", [], "", 100, 30))
    assert "claude auth login" in str(e.value) or "expired" in str(e.value)

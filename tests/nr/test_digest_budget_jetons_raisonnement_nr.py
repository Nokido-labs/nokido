"""NR 04/12 : `_hub_json` demandait max_tokens=700 en dur. Un modèle de RAISONNEMENT (gpt-oss-120b, mesuré au
pilote n8n/Nod) dépense ce budget à penser et rend un JSON COUPÉ -> lot perdu. Le budget est un réglage
(NOKIDO_DIGEST_MAX_TOKENS), au moins 2 000 par défaut."""
import asyncio
import sys
import types

from nokido_agent.app import forge_veille_digest as D


def _capture(monkeypatch):
    vu = {}

    async def faux_ask(provider, prompt, **kw):
        vu.update(kw)
        return {"ok": True, "text": '{"suggestions": []}'}

    proxy = types.ModuleType("nokido_agent.app.forge_agent_proxy")
    proxy.ask = faux_ask
    fw = types.ModuleType("nokido_agent.app.forge_semantic_firewall")
    fw.redact_text = lambda t, session_id=None: (t, {})
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_agent_proxy", proxy)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_semantic_firewall", fw)
    return vu


def test_budget_par_defaut_suffit_a_un_modele_de_raisonnement(monkeypatch):
    monkeypatch.delenv("NOKIDO_DIGEST_MAX_TOKENS", raising=False)
    vu = _capture(monkeypatch)
    D._hub_json("groq", "matiere")
    assert vu["max_tokens"] >= 2000, vu


def test_budget_reglable(monkeypatch):
    monkeypatch.setenv("NOKIDO_DIGEST_MAX_TOKENS", "4096")
    vu = _capture(monkeypatch)
    D._hub_json("groq", "matiere")
    assert vu["max_tokens"] == 4096, vu

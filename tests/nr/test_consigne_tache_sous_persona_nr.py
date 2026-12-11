# -*- coding: utf-8 -*-
"""NR 06/12 (canari, choix owner « consigne de tache en tete ») : `raw=True` rendait system_prompt="" puis l'enveloppe
des fournisseurs (_ensure_persona, AXE 8 inbypassable) l'enveloppait de la persona Nokido SEULE -- gemini repondait
« Contexte tronque... Local-first actif », flash_lite « SYSTEME OPERATIONNEL », au lieu de la consigne d'analyse.
La persona reste ; `ask(..., consigne_systeme=...)` lui donne la tache en role_overlay, et l'organe de veille la passe
a chaque appel de grand modele."""
import asyncio

from nokido_agent.app import forge_agent_proxy as P
from nokido_agent.app import forge_watch_agent as W


def test_raw_transmet_la_consigne_systeme(monkeypatch):
    vu = {}

    class Faux(P.Provider):
        name = "faux_nr"
        display_name = "faux"
        model = "faux-1"
        api_key_env = ""

        def is_available(self):
            return True

        async def ask(self, message, thread_messages, system_prompt, max_tokens, timeout, *a, **kw):
            vu["system"] = system_prompt
            return {"text": "ok", "model": self.model}

    monkeypatch.setattr(P, "get_provider", lambda n: Faux())
    monkeypatch.setattr(P, "_ensure_persona", lambda sp: "[PERSONA]\n" + (sp or ""))
    asyncio.run(P.ask("faux_nr", "analyse ceci", raw=True, rag_context=False, consigne_systeme="TACHE STRICTE X"))
    assert "TACHE STRICTE X" in (vu.get("system") or ""), vu


def test_veille_passe_une_consigne_de_tache(monkeypatch):
    appels = []

    async def faux_ask(f, pf, **kw):
        appels.append(kw)
        return {"text": "[]", "model": "m"}

    monkeypatch.setattr(P, "ask", faux_ask)
    monkeypatch.setattr("nokido_agent.app.forge_semantic_firewall.redact_text", lambda t, **k: t)
    # 08/12 : rouge le jour ou gemini est exclu (exclusion datee jusqu'au 13/12) ou epuise : le test lisait l'etat
    # VIVANT des quotas. Isole : aucune exclusion, aucun epuise.
    from nokido_agent.app import forge_veille_digest as D
    monkeypatch.setattr(W, "_EXCLUSIONS_DATEES", {})
    monkeypatch.setattr(D, "_purger_epuises", lambda *a, **k: None)
    monkeypatch.setattr(D, "_EPUISES", type(D._EPUISES)())
    W._llm_grand_modele("consigne", fournisseurs=["gemini"], timeout=30)
    assert appels and appels[0].get("raw") is True
    c = appels[0].get("consigne_systeme") or ""
    assert "format" in c.lower() and "etat" in c.lower(), c

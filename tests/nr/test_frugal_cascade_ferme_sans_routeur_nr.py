# -*- coding: utf-8 -*-
"""NR : forge_frugal_cascade.cascade ne joint JAMAIS un fournisseur cloud en direct quand le routeur souverain echoue.

Avant : le `except` de `cascade` (routeur indisponible OU exception levee PENDANT call_cascade, y compris une garde
qui refuse en levant) tombait sur `_call_llm`, appel urllib brut sans pre_flight/redact_text/DLP/SecretGuard : un
refus de garde devenait un envoi en clair. Doctrine owner 15/12 : le Core peut se degrader, jamais sa securite.
Signale par la preparation B90-1 lot 3 (b80ac01c1), contre-verifie dans le code.
"""
import sys
import types

from nokido_agent.app import forge_frugal_cascade as fc


def _routeur_qui_leve(monkeypatch, exc):
    class _R:
        def call_cascade(self, *a, **k):
            raise exc

    faux = types.ModuleType("nokido_agent.app.forge_llm_router")
    faux.get_router = lambda: _R()
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_llm_router", faux)


def _interdire_appel_direct(monkeypatch):
    """16/12 : piege le RESEAU (urllib.request.urlopen), pas `_call_llm` -- le code mort qui le portait est retire
    (B90-1 lot 3) ; la garantie « aucun envoi direct » ne doit pas dependre d'un nom de fonction."""
    import urllib.request

    appels = []

    def _espion(req, *a, **k):
        appels.append(getattr(req, "full_url", str(req))[:80])
        raise AssertionError("appel reseau direct depuis forge_frugal_cascade")

    monkeypatch.setattr(urllib.request, "urlopen", _espion)
    return appels


def test_garde_qui_leve_pendant_call_cascade_ne_part_pas_en_direct(monkeypatch):
    appels = _interdire_appel_direct(monkeypatch)
    _routeur_qui_leve(monkeypatch, PermissionError("pre_flight : DLP refuse"))
    r = fc.cascade("secret: sk-xxxx", use_case="general")
    assert appels == [], f"appel cloud direct sans garde : {appels}"
    assert r["response"] is None
    assert "routeur" in r.get("route", "")


def test_routeur_non_importable_ne_part_pas_en_direct(monkeypatch):
    appels = _interdire_appel_direct(monkeypatch)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_llm_router", None)
    r = fc.cascade("bonjour", use_case="code")
    assert appels == []
    assert r["response"] is None
    assert r.get("echecs"), "l'echec doit etre NOMME"


def test_routeur_sain_inchange(monkeypatch):
    appels = _interdire_appel_direct(monkeypatch)

    class _R:
        def call_cascade(self, *a, **k):
            return {"ok": True, "text": "ok routeur", "provider": "ollama_local", "attempts": [("ollama_local", None)]}

    faux = types.ModuleType("nokido_agent.app.forge_llm_router")
    faux.get_router = lambda: _R()
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_llm_router", faux)
    r = fc.cascade("bonjour")
    assert r["response"] == "ok routeur" and appels == []

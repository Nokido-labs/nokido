# -*- coding: utf-8 -*-
"""NR 16/11 (owner « go modal » sur le palier CHAUD) : masquer_pour_cloud ne redigeait que secrets et infrastructure ;
un chunk portant un sujet prive (config/sujets_prives.txt, take-home) partait BRUT chez Cloudflare/Modal.
Contrat : un lot qui touche un sujet prive n'est PAS envoye (None, fail-closed) ; un lot propre part masque."""
import importlib

from app import forge_embed_router as er


def _juge(monkeypatch, fn):
    for nom in ("nokido_agent.app.forge_web_fallback", "app.forge_web_fallback", "forge_web_fallback"):
        try:
            monkeypatch.setattr(importlib.import_module(nom), "sujet_prive", fn)
        except Exception:  # noqa: BLE001 - alias absent : un autre suffit
            pass


def test_lot_avec_sujet_prive_n_est_pas_envoye(monkeypatch):
    _juge(monkeypatch, lambda q: "projet-secret-x" in (q or ""))
    assert er.masquer_pour_cloud(["texte banal", "notes sur projet-secret-x"], "modal_embed") is None


def test_lot_propre_part(monkeypatch):
    _juge(monkeypatch, lambda q: False)
    r = er.masquer_pour_cloud(["texte banal", "autre texte"], "modal_embed")
    assert r is not None and len(r) == 2

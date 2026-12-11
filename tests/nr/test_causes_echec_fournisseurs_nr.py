# -*- coding: utf-8 -*-
"""NR critique externe 06/12 (« separer les causes d'echec des fournisseurs ») + constitution TRANSPORT != APPLICATIF
!= CAPACITE : chaque essai rate du grand modele porte une CAUSE classee, pas seulement un texte. INDISPONIBLE (backend
non pret, cle absente), QUOTA (epuise), TRANSPORT (exception, delai), FORMAT (reponse inexploitable), VIDE, APPLICATIF
(erreur rendue par le fournisseur)."""
import asyncio

from nokido_agent.app import forge_agent_proxy as P
from nokido_agent.app import forge_veille_digest as D
from nokido_agent.app import forge_watch_agent as W

REPONSES = {
    "a": {"ok": False, "error": "Provider 'a' indisponible : backend non pret"},
    "b": {"ok": False, "error": "429 quota exceeded for this model"},
    "c": TimeoutError("trop long"),
    "d": {"ok": True, "text": "SYSTEME OPERATIONNEL"},
    "e": {"ok": True, "text": ""},
    "f": {"ok": False, "error": "500 internal error"},
    "g": {"ok": True, "text": "[1]", "model": "m-g"},
}


def test_causes_classees(monkeypatch):
    async def faux(f, pf, **kw):
        r = REPONSES[f]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(P, "ask", faux)
    monkeypatch.setattr("nokido_agent.app.forge_semantic_firewall.redact_text", lambda t, **k: t)
    monkeypatch.setattr(D, "_EPUISES", set())
    m = {}
    t = W._llm_grand_modele("p", fournisseurs=list("abcdefg"), meta=m, valide=lambda x: x.startswith("["))
    assert t == "[1]"
    assert [c["cause"] for c in m["causes"]] == ["INDISPONIBLE", "QUOTA", "TRANSPORT", "FORMAT", "VIDE",
                                                 "APPLICATIF"], m["causes"]
    assert [c["fournisseur"] for c in m["causes"]] == list("abcdef")
    assert m["causes_compte"]["FORMAT"] == 1

"""NR 16/12 (revue B90-1 d012eb75a, ecart 2) : SecretGuard.scan_outbound sur la voie FOURNISSEUR.

`call_cascade` scanne le prompt avant chaque slot cloud (forge_llm_router L1872) ; la voie
`forge_agent_proxy` (route_task -> route_taches -> Provider.ask) ne le faisait pas : seul pre_flight
(DLP) la gardait. Le scan est cable dans l'enveloppe de Provider.__init_subclass__, donc inbypassable :
cloud (cost_tier > 0) -> scan du message REELLEMENT envoye ; secret -> refus, rien ne part.
"""
from __future__ import annotations

import asyncio

import pytest

from nokido_agent.app import forge_agent_proxy as ap
from nokido_agent.app import forge_secret_guard as sg


class _Faux(ap.Provider):
    envoye: list = []

    async def ask(self, message, thread_messages, system_prompt, max_tokens, timeout):
        _Faux.envoye.append(message)
        return "REPONSE"


def _prov(cost_tier):
    p = object.__new__(_Faux)
    p.name, p.model, p.cost_tier = "faux", "faux-1", cost_tier
    return p


@pytest.fixture(autouse=True)
def _isole(monkeypatch):
    _Faux.envoye = []
    monkeypatch.setenv("FORGE_AGENTPROXY_FIREWALL", "0")

    async def _sans_symbiose(self, message):
        return message

    monkeypatch.setattr(ap.Provider, "_symbiose_pre", _sans_symbiose)

    def _scan(prompt, provider="unknown", local_only=False):
        if not local_only and "SECRET_FACTICE" in prompt:
            raise sg.SecretLeakBlocked("test", "SECRET_FAC***")

    monkeypatch.setattr(sg, "scan_outbound", _scan)


def test_secret_vers_cloud_refuse_rien_ne_part():
    rep = asyncio.run(_prov(1).ask("voici SECRET_FACTICE", [], "", 10, 5))
    assert _Faux.envoye == []
    assert "SECRETGUARD" in rep


def test_message_propre_part():
    assert asyncio.run(_prov(1).ask("bonjour", [], "", 10, 5)) == "REPONSE"
    assert len(_Faux.envoye) == 1


def test_local_non_scanne():
    assert asyncio.run(_prov(0).ask("voici SECRET_FACTICE", [], "", 10, 5)) == "REPONSE"

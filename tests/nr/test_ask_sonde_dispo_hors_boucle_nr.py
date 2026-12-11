"""NR 21/11 (anti-embolie event_loop) : `ask` ne doit pas bloquer la boucle asyncio du hub pendant la sonde de
disponibilite d'un fournisseur.

Mesure : pic de 3 736 ms a 11 h 22 (logs/loop_lag.log, pile LoopSentinel) =
nokido_hub._tool_call -> handle_ask -> forge_agent_proxy.ask -> provider.is_available() -> _cached_ready ->
_http_ready -> urllib.request.urlopen SYNCHRONE dans la boucle. Le contrat : la sonde tourne hors de la boucle ;
un battement de 50 ms continue de battre (pire ecart < 300 ms) pendant une sonde lente de 600 ms.
"""
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "app", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_agent_proxy as ap  # noqa: E402


_APPELS = []


def _sonde_lente():
    _APPELS.append(time.monotonic())
    time.sleep(0.6)  # sonde HTTP lente simulee (hermetique, aucun reseau)
    return False


def test_sonde_de_disponibilite_ne_bloque_pas_la_boucle(monkeypatch):
    # le VRAI fournisseur du cas mesure (ollama), seule sa sonde est remplacee
    prov = ap._PROVIDERS["ollama"]
    monkeypatch.setattr(prov, "is_available", _sonde_lente)

    async def scenario():
        battements = []

        async def battement():
            for _ in range(14):
                await asyncio.sleep(0.05)
                battements.append(time.monotonic())

        tache = asyncio.create_task(battement())
        # le battement doit DEJA battre avant ask : sinon un blocage synchrone au demarrage d'ask precede le
        # premier battement et n'est jamais mesure (faux vert constate 21/11)
        await asyncio.sleep(0.15)
        reponse = await ap.ask("ollama", "bonjour", rag_context=False)
        await tache
        ecarts = [b - a for a, b in zip(battements, battements[1:])]
        return reponse, max(ecarts)

    _APPELS.clear()
    reponse, pire = asyncio.run(scenario())
    # sans cet appel, le test passerait trivialement sur un refus anterieur a la sonde
    assert _APPELS, "la sonde is_available n'a pas ete atteinte : %r" % (reponse,)
    assert reponse.get("ok") is False, reponse
    assert pire < 0.3, "la sonde is_available a bloque la boucle %.2f s" % pire


def test_agent_debate_ne_bloque_pas_la_boucle(monkeypatch):
    """agent_debate (async) sondait chaque agent PUIS list_providers(only_available=True) (une sonde par fournisseur)
    dans la boucle : meme contrat que ask (mesure AST 21/11, l. 4297 et 4305)."""
    prov = ap._PROVIDERS["ollama"]
    monkeypatch.setattr(prov, "is_available", _sonde_lente)

    def _liste_lente(only_available=False):
        time.sleep(0.4)  # sonde de tous les fournisseurs simulee, sans reseau
        return []

    monkeypatch.setattr(ap, "list_providers", _liste_lente)

    async def scenario():
        battements = []

        async def battement():
            for _ in range(24):
                await asyncio.sleep(0.05)
                battements.append(time.monotonic())

        tache = asyncio.create_task(battement())
        await asyncio.sleep(0.15)
        reponse = await ap.agent_debate("sujet", rounds=1, agents=["ollama"], synthesize=False)
        await tache
        ecarts = [b - a for a, b in zip(battements, battements[1:])]
        return reponse, max(ecarts)

    _APPELS.clear()
    reponse, pire = asyncio.run(scenario())
    assert _APPELS, "la sonde is_available n'a pas ete atteinte : %r" % (reponse,)
    assert reponse.get("ok") is False and "indisponibles" in reponse.get("error", ""), reponse
    assert pire < 0.3, "agent_debate a bloque la boucle %.2f s" % pire

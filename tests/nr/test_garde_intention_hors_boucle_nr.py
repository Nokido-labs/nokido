"""NR 22/11 (owner : « ENCORE une alerte anti embolie ! tu peux pas les capter a l'emetteur », puis « garde mcp sans
embedding !! ») : `dispatch` (coroutine du registre MCP, dans la boucle du hub) appelait `evaluate_intent` en
SYNCHRONE ; depuis 4b80e89de le garde embarque bge-m3 par urlopen vers :8099. logs/loop_lag.log : 106 dumps sur 125
depuis le restart, 589 s de gel, max 29 896 ms, pile forge_intent_risk._embed_local -> forge_embed_router._appel_8099
-> socket.readinto. Alertes 951 (EMBOLIE event_loop) et 952 (garde sans embedding) = meme cause.

Contrat : un garde LENT ne gele plus la boucle (il tourne hors boucle) ; le verdict du garde reste applique."""
import asyncio
import importlib
import inspect
import time

reg = importlib.import_module("nokido_agent.app.forge_mcp_registry")


def _classe_dispatch():
    for c in vars(reg).values():
        if inspect.isclass(c) and c.__module__ == reg.__name__ and inspect.iscoroutinefunction(
                inspect.unwrap(getattr(c, "dispatch", None) or (lambda: None))):
            return c
    return None


def test_garde_lent_ne_gele_pas_la_boucle_et_bloque_toujours(monkeypatch):
    C = _classe_dispatch()
    assert C is not None, "classe portant `async def dispatch` introuvable"

    def garde_lent(_payload):
        time.sleep(0.6)  # :8099 lent
        return {"bloque": True}

    monkeypatch.setattr(reg, "evaluate_intent", garde_lent)
    monkeypatch.setattr(reg, "intent_bloque", lambda r: bool(r and r.get("bloque")))
    ticks = []

    async def battement():
        # demarre AVANT l'appel et le couvre entierement (1,0 s > 0,6 s de garde)
        t0 = time.monotonic()
        while time.monotonic() - t0 < 1.0:
            ticks.append(time.monotonic())
            await asyncio.sleep(0.02)

    async def appel():
        await asyncio.sleep(0.05)  # le battement tourne deja
        return await C.dispatch(object.__new__(C), "run", {"explanation": "nr"}, "TEST_NR", 0)

    async def principal():
        return await asyncio.gather(battement(), appel())

    _, rendu = asyncio.run(principal())
    assert "SECURITY" in str(rendu), rendu  # le verdict du garde est toujours applique
    ecart_max = max(b - a for a, b in zip(ticks, ticks[1:]))
    assert ecart_max < 0.3, f"boucle gelee {ecart_max:.2f} s pendant le garde (doit tourner hors boucle)"

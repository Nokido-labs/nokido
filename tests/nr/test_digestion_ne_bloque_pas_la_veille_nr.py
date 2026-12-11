"""NR 03/12 (owner : « le travail nocturne ne doit pas empecher le travail diurne ! ») : la digestion nocturne tourne
en TACHE DE FOND, un seul lot a la fois ; la boucle de veille (execute_pending + pouls) continue pendant ce temps.

Avant : `await asyncio.to_thread(_tick_digestion_nocturne)` dans `_loop` -> tant que le lot de digestion durait,
plus aucune chaine de veille n'avancait et le pouls ne battait plus."""
from __future__ import annotations

import asyncio
import importlib.util
import inspect
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("forge_watch_agent_worker_nr_digestion",
                                               ROOT / "tools" / "forge_watch_agent_worker.py")
w = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(w)


def test_la_digestion_rend_la_main_aussitot_et_reste_unique():
    libere = threading.Event()
    appels = []

    def tick_lent():
        appels.append(1)
        libere.wait(5)
        return {"etat": "FAIT"}

    async def scenario():
        t0 = time.time()
        t = w._lancer_digestion(None, tick_lent)
        await asyncio.sleep(0.05)
        assert w._lancer_digestion(t, tick_lent) is t, "un second lot ne demarre pas pendant le premier"
        assert time.time() - t0 < 1.0, "la boucle a attendu la digestion"
        libere.set()
        await t
        t2 = w._lancer_digestion(t, lambda: {"etat": "HORS_NUIT"})
        await t2
        assert t2 is not t

    asyncio.run(scenario())
    assert len(appels) == 1


def test_cliquet_la_boucle_n_attend_pas_la_digestion():
    boucle = inspect.getsource(w._loop)
    assert "await asyncio.to_thread(_tick_digestion_nocturne)" not in boucle
    assert "_lancer_digestion(" in boucle

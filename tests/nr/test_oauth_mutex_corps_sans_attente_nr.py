# -*- coding: utf-8 -*-
"""NR 05/12 (job_e6ca422835b7, job_2518a26ec767) : un corps de `oauth_mutex` qui ne cede jamais la boucle
(appel bloquant, ex. relais owner :8770 pour claude_cli) laisse la tache heartbeat annulee AVANT son
premier pas ; `await hb` relevait alors CancelledError (BaseException) a la sortie du contexte et la
reponse du jure, deja obtenue, etait perdue. Une annulation VENUE DE L'EXTERIEUR doit, elle, se propager."""

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_oauth_mutex as M  # noqa: E402


@pytest.fixture
def mutex_libre(monkeypatch):
    async def _acquis(*a, **k):
        return True
    monkeypatch.setattr(M, "mutex_acquire", _acquis)
    monkeypatch.setattr(M, "_free", lambda *a, **k: None)
    monkeypatch.setattr(M, "_renew", lambda *a, **k: None)


def test_corps_sans_attente_rend_sa_valeur(mutex_libre):
    async def _appel():
        async with M.oauth_mutex("claude_cli") as got:
            assert got is True
            return "PONG"  # aucun await : le heartbeat n'a jamais tourne
    assert asyncio.run(_appel()) == "PONG"


def test_annulation_exterieure_se_propage(mutex_libre):
    async def _appel():
        async with M.oauth_mutex("claude_cli"):
            await asyncio.sleep(10)

    async def _principal():
        t = asyncio.create_task(_appel())
        await asyncio.sleep(0.05)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t
    asyncio.run(_principal())

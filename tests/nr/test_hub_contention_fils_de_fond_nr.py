"""NR 08/12 : le `git grep` du garde anti-recopie ne doit pas tenir la boucle du hub.

Mesure (logs/loop_lag.log, 08/12 de 04h a 07h) : 14 releves sur 45 avaient le fil principal dans
`handle_task_assign -> servir_consignes_a_l_assignation -> refuser_si_recopie -> subprocess.run`.
Chemin reel : le handler async et le garde ; seul `subprocess.run` est remplace (lent et deterministe).
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import threading
import time

from nokido_agent.app.forge_mcp_registry import ToolRegistry


def test_garde_anti_recopie_hors_de_la_boucle(monkeypatch):
    fils_git: list[int] = []
    vrai_run = subprocess.run

    def run_lent(cmd, *a, **k):
        if "grep" not in cmd:
            return vrai_run(cmd, *a, **k)
        fils_git.append(threading.get_ident())
        time.sleep(0.5)
        return subprocess.CompletedProcess(cmd, 0, stdout="app/x.py:1:recopie\n", stderr="")

    monkeypatch.setattr(subprocess, "run", run_lent)
    desc = "consigne: aucune.\n" + "ligne assez longue pour que le garde interroge git grep " * 2

    async def scenario():
        ticks = 0

        async def battre():
            nonlocal ticks
            while True:
                await asyncio.sleep(0.02)
                ticks += 1

        battement = asyncio.create_task(battre())
        await asyncio.sleep(0)
        rendu = await ToolRegistry.handle_task_assign(object(), {"task": desc}, "TEST", 1)
        battement.cancel()
        return rendu, ticks, threading.get_ident()

    rendu, ticks, fil_boucle = asyncio.run(scenario())

    reponse = json.loads(rendu)
    assert reponse["ok"] is False and "recopie refusee" in reponse["error"]  # le garde reste arme
    assert fils_git and fil_boucle not in fils_git
    assert ticks >= 5, "boucle gelee pendant git grep (%d battements)" % ticks

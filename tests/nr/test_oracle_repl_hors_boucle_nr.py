"""NR (19/11, alerte anti-embolie owner) : oracle_python_repl n'execute jamais son bac a sable SUR la boucle du hub.

Mesure : logs/loop_lag.log 22:42:55 lag=6338 ms puis 22:43:04 lag=6376 ms, pile du thread de la boucle asyncio dans
_handle_oracle_python_repl -> spawn_as_sandbox (appel synchrone) : chaque appel gelait tout le hub, deux appels = EMBOLIE
event_loop et alerte owner. trusted_script, lui, passait deja par run_in_executor.
"""
from __future__ import annotations

import asyncio
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_sandbox_exec as sx  # noqa: E402
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402


def test_oracle_execute_hors_du_thread_de_la_boucle(monkeypatch, tmp_path):
    vu = {}

    def _faux(cmd, **kw):
        vu["thread"] = threading.get_ident()
        return {"exit_code": 0, "timed_out": False, "stdout": "ok", "stderr": ""}

    monkeypatch.setattr(sx, "spawn_as_sandbox", _faux)
    monkeypatch.setattr(sx, "WORKSPACE", tmp_path)
    # SEC-COF-017 (17/12) : identifiants factices du compte Exec -- plus de repli muet sur Offline si illisibles.
    monkeypatch.setattr(sx, "_load_creds", lambda: {sx.USER_EXEC: "x"})
    reg = ToolRegistry.__new__(ToolRegistry)
    reg.root = ROOT

    async def _scenario():
        vu["boucle"] = threading.get_ident()
        return await reg._handle_oracle_python_repl("oracle_python_repl", {"code": "print(1)"}, "T", 0)

    out = asyncio.run(_scenario())
    assert "VÉRITÉ" in out
    assert vu["thread"] != vu["boucle"], "spawn_as_sandbox tourne sur le thread de la boucle : le hub gele"

"""NR 08/12 -- le 1er import du SDK google.genai ne gele plus la boucle du hub.

Gel PROUVE : loop_lag.log 2026-12-08 19:27:43, 4143 ms, thread de la boucle (0x45d8) dans
nokido_hub._one -> _tool_call -> handle_ask_gemini -> forge_agent_proxy.Gemini.ask -> `from google import genai`
(job_c35bb3b8f6be). Correctif : `importer_hors_boucle` (thread) pour le SDK.
"""
from __future__ import annotations

import ast
import asyncio
import importlib
import inspect
import sys
import textwrap
import threading

AP = importlib.import_module("nokido_agent.app.forge_agent_proxy")


def test_gemini_ask_n_importe_pas_le_sdk_sur_la_boucle():
    src = textwrap.dedent(inspect.getsource(AP.Gemini.ask))
    imports = [n for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom))]
    google = [ast.unparse(n) for n in imports
              if (getattr(n, "module", "") or "").startswith("google") or any(a.name.startswith("google") for a in n.names)]
    assert not google, "import synchrone du SDK sur la boucle : %s" % google
    assert "importer_hors_boucle(" in src


def test_import_hors_boucle_se_fait_dans_un_autre_thread(monkeypatch):
    boucle, vus = [], []

    def _faux_import(nom):
        vus.append((nom, threading.get_ident()))
        return "module:" + nom

    monkeypatch.setattr(importlib, "import_module", _faux_import)
    monkeypatch.delitem(sys.modules, "nr_module_absent_xyz", raising=False)

    async def _go():
        boucle.append(threading.get_ident())
        return await AP.importer_hors_boucle("nr_module_absent_xyz")

    assert asyncio.run(_go()) == "module:nr_module_absent_xyz"
    assert vus and vus[0][1] != boucle[0], "l'import a tourne sur le thread de la boucle"


def test_module_deja_charge_rendu_sans_thread(monkeypatch):
    appels = []
    monkeypatch.setattr(importlib, "import_module", lambda nom: appels.append(nom))
    assert asyncio.run(AP.importer_hors_boucle("json")) is sys.modules["json"]
    assert not appels

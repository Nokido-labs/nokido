"""NR coagulation 13/12 : `run action=integrer` ne calcule plus l'empreinte canonique (git par fichier) SUR la boucle
asyncio du hub (lag 3652 ms mesure, pile logs/loop_lag.log : _handle_integrer -> _contenu_canonique_integrer ->
subprocess.run). Le test passe par la vraie methode ToolRegistry._handle_integrer."""
import asyncio
import threading
from pathlib import Path

import pytest

from app import forge_mcp_registry as R


class _Arret(Exception):
    pass


def test_empreinte_canonique_calculee_hors_de_la_boucle(monkeypatch, tmp_path):
    vu = {}

    def _faux_contenu(val, depot, args=None):
        vu["thread"] = threading.get_ident()
        raise _Arret()

    monkeypatch.setattr(R, "_contenu_canonique_integrer", _faux_contenu)
    reg = object.__new__(R.ToolRegistry)
    reg.root = str(tmp_path)
    monkeypatch.setattr(reg, "_valider_args_integrer", lambda args, agent, ring, depot: ({"agent": "X"}, None),
                        raising=False)

    async def _scenario():
        vu["boucle"] = threading.get_ident()
        with pytest.raises(_Arret):
            await reg._handle_integrer({"sha": "abc"}, "X", 1)

    asyncio.run(_scenario())
    assert "thread" in vu, "_contenu_canonique_integrer n'a pas ete appele : le NR ne prouve rien"
    assert vu["thread"] != vu["boucle"], "empreinte canonique calculee sur le thread de la boucle asyncio"

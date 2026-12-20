# -*- coding: utf-8 -*-
"""NR : le portail ne relaie au hub (avec le jeton du coffre) que des chemins /api/... a segments simples.

CodeQL py/partial-ssrf, critique, premiere analyse publique du 19/12 (run 50446076284) : `provider` / `cle` venus de
l'URL du portail etaient concatenes au chemin relaye ; `..`, `?`, `#`, `%`, `\\` permettaient de faire emettre au
hub, sous l'identite du portail, une requete que l'appelant ne peut pas emettre.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.web_hub import provider_views as pv  # noqa: E402


def test_chemins_legitimes_admis():
    for c in ("/api/providers", "/api/access", "/api/providers/groq/key", "/api/providers/open-router_2/test",
              "/api/access/github.token"):
        assert pv.chemin_hub_sur(c), c


def test_chemins_detournes_refuses():
    for c in ("/api/providers/../admin/key", "/api/providers/../../token", "/api/providers/x?admin=1/key",
              "/api/access/a#b", "/api/providers/a%2F..%2Fb/key", "/api/access/a\\b", "/api/providers/ /key",
              "/api/providers//key", "/autre", "api/providers", "/api/providers/" + "a" * 81 + "/key", "", None):
        assert not pv.chemin_hub_sur(c), c


def test_vers_hub_refuse_avant_jeton_et_avant_reseau(monkeypatch):
    appels = []
    monkeypatch.setattr(pv, "_hub_token", lambda: appels.append("jeton") or "x")
    code, corps = asyncio.run(pv._vers_hub("POST", "/api/providers/../admin/key", json_corps={"api_key": "v"}))
    assert code == 400 and corps["ok"] is False
    assert appels == []          # le jeton du coffre n'est meme pas lu


def test_chemin_reconstruit_identique_sur_chemin_admis():
    """Seconde barriere (owner 19/12) : neutre sur tout chemin que la liste blanche admet."""
    for c in ("/api/providers/groq/key", "/api/x.y/a_b-c"):
        assert pv.chemin_hub_sur(c)
        assert pv.chemin_hub_reconstruit(c) == c


def test_chemin_reconstruit_neutralise_les_separateurs():
    r = pv.chemin_hub_reconstruit("/api/a?x=1#f%2Fb\\c")
    assert "?" not in r and "#" not in r and "\\" not in r and r.count("/") == 2


def test_vers_hub_relaie_le_chemin_reconstruit():
    import inspect

    src = inspect.getsource(pv._vers_hub)
    assert "chemin = chemin_hub_reconstruit(chemin)" in src
    assert src.index("chemin = chemin_hub_reconstruit(chemin)") < src.index("c.request(")

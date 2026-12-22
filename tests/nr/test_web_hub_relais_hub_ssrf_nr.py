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
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast
    import inspect

    arbre = ast.parse(Path(inspect.getsourcefile(pv._vers_hub)).read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "_vers_hub")
    reconstruit = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Assign)
                   and [getattr(t, "id", None) for t in n.targets] == ["chemin"]
                   and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", None) == "chemin_hub_reconstruit"
                   and [getattr(a, "id", None) for a in n.value.args] == ["chemin"]]
    requetes = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute) and n.func.attr == "request"]
    assert reconstruit, "_vers_hub ne reconstruit plus le chemin avant de relayer"
    assert requetes and min(reconstruit) < min(requetes), "le chemin brut part au hub avant reconstruction"

# -*- coding: utf-8 -*-
"""NR : la methode add_key du routeur LLM range la cle au COFFRE, jamais en clair dans Nokido.env.

CodeQL py/clear-text-storage-sensitive-data (public, 19/12, app/forge_llm_router.py) : la cle API etait ecrite
en clair dans Nokido.env, contre la decision owner du 2026-10-01 (noms dans Nokido.env, valeurs au coffre).
"""
from __future__ import annotations

import ast
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "app" / "forge_llm_router.py"
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def test_add_key_n_ecrit_aucun_fichier():
    for n in ast.walk(ast.parse(SRC.read_text(encoding="utf-8"))):
        if isinstance(n, ast.FunctionDef) and n.name == "add_key":
            corps = [ast.unparse(s) for s in n.body[1:]]   # hors docstring
            assert not any("write_text" in c or "Nokido.env" in c for c in corps)
            return
    raise AssertionError("add_key introuvable")


def _add_key():
    import forge_llm_router as m
    for v in vars(m).values():
        if isinstance(v, type) and "add_key" in vars(v):
            return v.add_key
    raise AssertionError("aucune classe ne porte add_key")


def _appel(monkeypatch, retour_coffre: bool):
    poses = []
    faux = types.ModuleType("nokido_agent.app.forge_secrets")
    faux.set_secret = lambda k, v: poses.append((k, v)) or retour_coffre
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_secrets", faux)
    monkeypatch.delenv("NR_FAUSSE_CLE_API", raising=False)
    routeur = types.SimpleNamespace(_slots={"p": types.SimpleNamespace(env_key_name="NR_FAUSSE_CLE_API")})
    return _add_key()(routeur, "p", "valeur-factice", persist=True), poses


def test_cle_au_coffre(monkeypatch):
    ok, poses = _appel(monkeypatch, True)
    assert ok and poses == [("NR_FAUSSE_CLE_API", "valeur-factice")]


def test_coffre_indisponible_echec_ferme(monkeypatch):
    ok, poses = _appel(monkeypatch, False)
    assert ok is False and poses
    assert "NR_FAUSSE_CLE_API" not in os.environ

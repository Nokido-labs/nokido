# -*- coding: utf-8 -*-
"""NR -- forge_security_lab_adapter n'importe plus forge_ctf_prompts (inexistant) ; repli journalise."""
from __future__ import annotations

import ast
import importlib
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_security_lab_adapter as adapter  # noqa: E402


def test_repli_explicite_sans_import_forge_ctf_prompts_quand_lab_autorise(monkeypatch, caplog):
    monkeypatch.setenv("NOKIDO_SECURITY_LAB", "1")
    appels: list[str] = []
    vrai_import = importlib.import_module

    def _espion(nom, *args, **kwargs):
        appels.append(nom)
        if nom == "forge_ctf_prompts":
            raise ModuleNotFoundError("absent")
        return vrai_import(nom, *args, **kwargs)

    monkeypatch.setattr(adapter.importlib, "import_module", _espion)
    with caplog.at_level(logging.WARNING, logger=adapter.__name__):
        kw = adapter.get_ctf_keywords()
        prompt = adapter.get_ctf_system_prompt()
    assert kw == frozenset() and prompt == ""
    assert "forge_ctf_prompts" not in appels
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("get_ctf_keywords" in m for m in warnings)
    assert any("get_ctf_system_prompt" in m for m in warnings)


def test_fail_closed_quand_lab_desactive(monkeypatch, tmp_path):
    monkeypatch.delenv("NOKIDO_SECURITY_LAB", raising=False)
    monkeypatch.setattr(adapter, "_SENTINEL", tmp_path / "absent.enabled")
    assert adapter.get_ctf_keywords() == frozenset()
    assert adapter.get_ctf_system_prompt() == ""


def test_ast_aucun_import_casse_ni_except_muet_dans_getters():
    src = (ROOT / "app" / "forge_security_lab_adapter.py").read_text(encoding="utf-8")
    assert "forge_ctf_prompts" not in src
    arbre = ast.parse(src)
    cibles = {n.name: n for n in arbre.body if isinstance(n, ast.FunctionDef)
              and n.name in ("get_ctf_keywords", "get_ctf_system_prompt")}
    assert set(cibles) == {"get_ctf_keywords", "get_ctf_system_prompt"}
    for nom, noeud in cibles.items():
        assert [n for n in ast.walk(noeud) if isinstance(n, ast.ExceptHandler)] == [], nom

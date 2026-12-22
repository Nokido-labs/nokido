# -*- coding: utf-8 -*-
"""NR : le journal de demarrage (forge_logboot.installer) est cree en 0o600, jamais lisible par tous.

CodeQL py/overly-permissive-file (public, 19/12) : os.open(journal, ..., 0o644).
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _modes_os_open(src: str) -> list[int]:
    modes = []
    for n in ast.walk(ast.parse(src)):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "open"
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "os" and len(n.args) >= 3
                and isinstance(n.args[2], ast.Constant)):
            modes.append(n.args[2].value)
    return modes


def test_detecteur():
    assert _modes_os_open("import os\nos.open(p, f, 0o644)\n") == [0o644]


def test_journal_logboot_prive():
    modes = _modes_os_open((ROOT / "tools" / "forge_logboot.py").read_text(encoding="utf-8"))
    assert modes, "os.open du journal introuvable"
    assert all(m & 0o077 == 0 for m in modes), [oct(m) for m in modes]

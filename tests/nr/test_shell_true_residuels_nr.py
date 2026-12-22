"""NR A30-6 : suppression des appels subprocess avec shell=True residuels."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP_DIR = ROOT / "app"
TOOLS_DIR = ROOT / "tools"

# Liste blanche explicite (vide : aucun shell=True actif toléré dans app/)
WHITELIST_SHELL_TRUE: set[str] = set()


def test_resource_manager_is_docker_running_sans_shell(monkeypatch: pytest.MonkeyPatch) -> None:
    """ResourceManager.is_docker_running() doit appeler subprocess.run avec une liste et sans shell=True."""
    from app.forge_resource_manager import ResourceManager

    calls: list[tuple[tuple, dict]] = []

    def fake_run(*args, **kwargs):
        calls.append((args, kwargs))
        return MagicMock(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    rm = ResourceManager()
    assert rm.is_docker_running() is True
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert isinstance(args[0], list)
    assert args[0] == ["docker", "info"]
    assert not kwargs.get("shell", False)


def test_forge_handlers_sans_shell_ni_wmic() -> None:
    """forge_handlers : ni shell=True, ni os.system (shell deguise), ni wmic (absent de Windows 11 26xxx :
    l'enumeration des enfants revenait vide sans un mot). Les enfants s'enumerent par psutil."""
    src = (APP_DIR / "forge_handlers.py").read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                pytest.fail(f"shell=True detecte dans forge_handlers.py ligne {node.lineno}")
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr == "system" and isinstance(f.value, ast.Name) and f.value.id == "os":
            pytest.fail(f"os.system detecte dans forge_handlers.py ligne {node.lineno}")
        if node.args and isinstance(node.args[0], ast.List) and node.args[0].elts:
            e0 = node.args[0].elts[0]
            if isinstance(e0, ast.Constant) and e0.value == "wmic":
                pytest.fail(f"wmic detecte dans forge_handlers.py ligne {node.lineno}")
    on_unmount_fn = next(
        (n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "on_unmount"),
        None,
    )
    assert on_unmount_fn is not None
    assert any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "children"
        and any(kw.arg == "recursive" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                for kw in n.keywords)
        for n in ast.walk(on_unmount_fn)
    ), "on_unmount doit enumerer les enfants par children(recursive=True)"


def test_aucun_shell_true_actif_dans_app() -> None:
    """Aucune occurrence active de shell=True dans app/ ni tools/ hors commentaires et hors liste blanche."""
    offenses: list[str] = []

    for base_dir in (APP_DIR, TOOLS_DIR):
        if not base_dir.exists():
            continue
        for py_file in sorted(base_dir.rglob("*.py")):
            rel = py_file.relative_to(ROOT).as_posix()
            if rel in WHITELIST_SHELL_TRUE:
                continue
            src = py_file.read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(src, filename=rel)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                            offenses.append(f"{rel}:{node.lineno}")

    assert not offenses, f"Occurrences actives de shell=True trouvees dans app/ ou tools/: {offenses}"


def test_aucun_pickle_load_dans_app_et_tools() -> None:
    """Aucune occurrence active de pickle.load/loads dans app/ ni tools/."""
    offenses: list[str] = []

    for base_dir in (APP_DIR, TOOLS_DIR):
        if not base_dir.exists():
            continue
        for py_file in sorted(base_dir.rglob("*.py")):
            rel = py_file.relative_to(ROOT).as_posix()
            src = py_file.read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(src, filename=rel)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    f = node.func
                    if (
                        isinstance(f, ast.Attribute)
                        and f.attr in ("load", "loads")
                        and isinstance(f.value, ast.Name)
                        and f.value.id == "pickle"
                    ):
                        offenses.append(f"{rel}:{node.lineno}")

    assert not offenses, f"Occurrences actives de pickle.load/loads trouvees dans app/ ou tools/: {offenses}"

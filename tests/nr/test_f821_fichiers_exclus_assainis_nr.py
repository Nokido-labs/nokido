"""Cliquet 19/12 (warnings_strict, OpenSSF) : fichiers EXCLUS de ruff.toml, assainis des noms indefinis (F821).

L'exclusion cache tout au lint du depot : 55 F821 y dormaient (dont `ci run` -> NameError dans forge_hub_handlers et
deux copies mortes dans forge_startup). Chaque fichier assaini entre dans cette liste et n'en ressort plus.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
ASSAINIS = ["app/forge_startup.py", "app/forge_handler_patch.py", "app/forge_hub_handlers.py",
            "app/forge_handlers.py"]


def _ruff():
    exe = shutil.which("ruff") or str(Path(sys.executable).parent / "Scripts" / "ruff.exe")
    return exe if Path(exe).exists() else None


@pytest.mark.parametrize("fichier", ASSAINIS)
def test_aucun_nom_indefini(fichier):
    ruff = _ruff()
    if ruff is None:
        pytest.skip("ruff absent de l'environnement")
    r = subprocess.run([ruff, "check", fichier, "--isolated", "--select", "F821", "--no-cache",
                        "--output-format", "concise"], cwd=RACINE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, r.stdout[-1500:]

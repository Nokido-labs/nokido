"""NR -- importer un handler ne charge plus faiss (OOM des shards de la suite pure).

Repro CI 13/12 (job_fc32200be006, blocs 6 et 14) : SHARD_OOM_CAP_EXCEEDED (plafond 2 662 Mo) puis MemoryError
dans testmon. Mesure job_179b81fb96eb : tests/nr/test_coverage_boost_nr.py::TestForgeHandlers::test_import
= +1 925 Mo a lui seul ; job_9c0f7149ce25 : `import forge_handlers` = +2 478 Mo en 1 s, chaine
forge_handlers > forge_handler_ci > app.forge_ui_widgets > faiss (import de module jamais utilise).
Sous-processus vierge : un sys.modules deja rempli par un autre test masquerait le defaut.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _modules_charges_par(module: str) -> set[str]:
    code = (
        "import sys\n"
        "sys.path[:0] = [%r, %r, %r]\n"
        "import %s\n"
        "print('\\n'.join(sorted(m.split('.')[0] for m in sys.modules)))\n"
    ) % (str(ROOT / "app"), str(ROOT / "tools"), str(ROOT), module)
    r = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300,
                       env=dict(os.environ, PYTHONNOUSERSITE="1"))
    assert r.returncode == 0, r.stderr[-2000:]
    return set(r.stdout.split())


def test_les_widgets_de_l_ui_ne_chargent_pas_faiss():
    assert "faiss" not in _modules_charges_par("app.forge_ui_widgets")


def test_importer_les_handlers_ne_charge_pas_faiss():
    assert "faiss" not in _modules_charges_par("forge_handlers")


def test_le_controle_voit_bien_un_module_charge():
    # temoin : la sonde detecte un import reel (sinon les deux NR ci-dessus passeraient a vide)
    assert "textual" in _modules_charges_par("app.forge_ui_widgets")

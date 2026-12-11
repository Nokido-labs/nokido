"""NR 01/12 -- forge_cli_version_watch doit importer l'organe veille SANS que la racine Nokido soit deja au sys.path.

Paye le 01/12 (job_309e34fdc4c3, rafraichissement de la doc Antigravity demande par l'owner) : lance par run_job,
`sys.path[0]` = tools/ ; `from nokido_agent.app.forge_db_path import db_path` echouait EN SILENCE (repli sur une AUTRE
base, ROOT/RAG/embeddings.db), puis `forge_watch_agent` tombait sur `ModuleNotFoundError: nokido_agent` : aucune
doc reingeree. Le chemin reel est rejoue dans un interpreteur isole (-I : ni cwd ni PYTHONPATH).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SONDE = r"""
import importlib.util, sys
racine = sys.argv[1]
sys.path = [p for p in sys.path if 'Nokido' not in p and 'Script python IA' not in p]
sys.path.insert(0, racine + '/tools')
spec = importlib.util.spec_from_file_location('forge_cli_version_watch', racine + '/tools/forge_cli_version_watch.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m._assurer_chemins()
m._assurer_chemins()  # idempotent : pas de doublon dans sys.path
import nokido_agent.app.forge_db_path  # noqa: F401
from forge_watch_agent import _step_ingest, _step_store  # noqa: F401
print('DOUBLONS', len(sys.path) - len(set(sys.path)))
print('IMPORTS_OK')
"""


def test_imports_organe_sans_racine_au_sys_path():
    r = subprocess.run([sys.executable, "-I", "-c", SONDE, str(ROOT).replace("\\", "/")], capture_output=True,
                       text=True, errors="replace", timeout=180)
    assert "IMPORTS_OK" in r.stdout, r.stdout[-800:] + r.stderr[-1500:]
    assert "DOUBLONS 0" in r.stdout

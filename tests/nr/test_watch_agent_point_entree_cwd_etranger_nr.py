"""NR 04/12 : le point d'entree de l'organe de veille (`python app/forge_watch_agent.py ...`, celui de trusted_script)
demarre depuis un cwd ETRANGER.

Mesure 04/12 : `run action=trusted_script path=app/forge_watch_agent.py --adopter ...` -> ModuleNotFoundError
« No module named 'nokido_agent' » ligne 35 : le paquet-pont vit a la RACINE du depot, absente de sys.path quand le
module est lance en script (meme defaut que forge_ingest_github_repo le 16/09, gotcha 01/12). `--redigerer-ingeres`
mourait de la meme facon.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_point_entree_demarre_depuis_un_cwd_etranger(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONNOUSERSITE"] = "1"
    p = subprocess.run([sys.executable, str(ROOT / "app" / "forge_watch_agent.py"), "--help"], cwd=str(tmp_path),
                       env=env, capture_output=True, text=True, errors="replace", timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    assert "--adopter" in p.stdout
    assert "--job" in p.stdout  # regenerer UNE veille sans en creer une seconde
    assert "--revalider" in p.stdout  # verdict recalcule apres promotion

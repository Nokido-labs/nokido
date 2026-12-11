"""NR 01/12 : le lanceur de regeneration des brouillons s'execute PAR SON CHEMIN (comme trusted_script).

Mesure : `trusted_script app/forge_watch_agent.py --redigerer-ingeres` -> ModuleNotFoundError nokido_agent (le chemin
d'import n'est pas pose quand un fichier app/ est lance directement). Le lanceur tools/ pose le chemin AVANT l'import
du namespace (patron 452b1bb09). --help n'ouvre aucune base."""
import subprocess
import sys
from pathlib import Path

_OUTIL = Path(__file__).resolve().parents[2] / "tools" / "forge_veille_redigerer.py"


def test_lanceur_par_chemin_importe_l_organe():
    p = subprocess.run([sys.executable, str(_OUTIL), "--help"], capture_output=True, text=True, errors="replace",
                       timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    assert "ModuleNotFoundError" not in p.stderr
    assert "--limite" in p.stdout
    assert "--candidats" in p.stdout  # vague 1 exposee par le lanceur (01/12)
    assert "--modele" in p.stdout  # choix du modele local (essai modele plus fort, owner 01/12)

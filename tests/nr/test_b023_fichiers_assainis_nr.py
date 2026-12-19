"""NR 19/12 (conformite CI/CD, ligne warnings_strict) : cliquet ruff B023 sur les fichiers assainis.

B023 = fonction definie dans une boucle qui lit une variable de cette boucle en liaison tardive. Ce n'est un defaut
que si la fonction s'execute APRES l'iteration (thread, rappel enregistre, coroutine qui survit a son delai) : elle lit
alors la valeur d'une iteration suivante. Defauts reels corriges le 19/12 :

- app/forge_resource_manager.py : les threads de reveil (evinces, reclames) lisaient la RAM au moment de leur
  execution, pas celle qui avait motive la decision ;
- tools/forge_ui_campaign.py : la sonde de page versait les erreurs console d'une page survivante dans la route
  suivante ; l'intercepteur d'ecritures non retire se reactivait au clic suivant et ecrivait dans son journal.

B023 reste dans les `ignore` de ruff.toml tant que les faux positifs du depot (fonction appelee dans l'iteration) ne
sont pas annotes ; ce cliquet empeche le retour du defaut dans les fichiers deja assainis.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
ASSAINIS = [
    "app/forge_resource_manager.py",
    "tools/forge_ui_campaign.py",
]


def _ruff():
    return shutil.which("ruff") or str(Path(sys.executable).parent / "Scripts" / "ruff.exe")


@pytest.mark.parametrize("chemin", ASSAINIS)
def test_fichier_sans_b023(chemin):
    ruff = _ruff()
    if not Path(ruff).exists() and not shutil.which("ruff"):
        pytest.skip("ruff absent de cet environnement")
    r = subprocess.run([ruff, "check", chemin, "--isolated", "--select", "B023", "--no-cache"], cwd=RACINE,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, "B023 revenu dans %s :\n%s" % (chemin, r.stdout[-1500:])

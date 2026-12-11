"""NR 2026-11-14 : test_faux_succes_livraison_nr ne doit pas polluer sys.modules pour les fichiers suivants.

Mesure (pre-vol job_78ff0afe59db, dichotomie job_529b82af2bd0) : sa fixture de module `guet`
posait `sys.modules["forge_task_executor"]` = une copie chargee par chemin, sans jamais la
restaurer. Tout fichier execute APRES dans le meme processus importait cette copie : les
espions poses par test_nokido_headless_facade_nr sur `forge_task_executor` ne voyaient
plus les appels de `nokido_headless` -> 4 KeyError, invisibles en execution isolee.

Le chemin reel est l'ordre du bloc pur : on rejoue donc la PAIRE dans un pytest enfant.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
POLLUEUR = "tests/nr/test_faux_succes_livraison_nr.py"
VICTIME = "tests/nr/test_nokido_headless_facade_nr.py"


@pytest.mark.timeout(330)   # sous-processus borne a 300 s : la borne pytest le couvre (cliquet R2)
def test_la_facade_reste_verte_apres_faux_succes_livraison(tmp_path):
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    # R3 du pre-vol 4 (15/11) : un basetemp SOUS tmp_path s'empile sous celui du bloc (worktree de reference) ;
    # au-dela de MAX_PATH le `git init` des victimes echouait « Filename too long » -> faux rouge d'ordre.
    # Basetemp court, hors de l'arbre du bloc, nettoye.
    import shutil
    import tempfile
    bt = tempfile.mkdtemp(prefix="nrp_")
    try:
        p = subprocess.run(
            [sys.executable, "-m", "pytest", POLLUEUR, VICTIME, "-q", "-p", "no:cacheprovider",
             "-p", "pytest_asyncio.plugin", "-p", "pytest_mock", "-p", "pytest_timeout",
             "-o", "addopts=", "--tb=line", "-rf", "--basetemp", bt],
            cwd=str(RACINE), env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=300,
        )
    finally:
        shutil.rmtree(bt, ignore_errors=True)
    rouges = [l for l in (p.stdout + p.stderr).splitlines() if l.startswith("FAILED")]
    assert p.returncode == 0 and not rouges, "pollution d'ordre : %s" % rouges[:6]


def test_la_fixture_guet_restaure_sys_modules():
    """Garde structurelle : la fixture qui pose l'alias doit le RENDRE (yield + restauration)."""
    src = (RACINE / POLLUEUR).read_text(encoding="utf-8")
    debut = src.index("def guet(")
    corps = src[debut: src.index("\n\n\n", debut)]
    assert "yield" in corps, "la fixture guet doit rendre la main par yield pour restaurer sys.modules"
    assert "sys.modules" in corps.split("yield", 1)[1], "restauration de sys.modules absente apres yield"

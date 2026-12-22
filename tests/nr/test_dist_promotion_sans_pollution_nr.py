"""NR 2026-11-14 : test_dist_promotion_gardes_nr ne doit pas remplacer sys.modules['dist_promotion'].

Mesure (pre-vol job_78ff0afe59db, famille D) : test_ci_reference_lecture_impossible_est_un_refus
importe `dist_promotion as DP` A LA COLLECTE puis y patche audit_manifestes_frais ; or
forge_ci_reference._audit_manifestes refait `import dist_promotion` A L'EXECUTION. Entre les deux,
`_module()` de test_dist_promotion_gardes_nr enregistrait un NOUVEL objet sous le vrai nom, sans
restaurer : le patch visait l'ancien, la vraie fonction repondait (« aucun audit... ») au lieu du
refus. Invisible en execution isolee. Meme famille que 0cf936a2f (alias non rendu).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
POLLUEUR = "tests/nr/test_dist_promotion_gardes_nr.py"
VICTIME = "tests/nr/test_ci_reference_exige_audit_manifestes_nr.py"


@pytest.mark.timeout(330)   # sous-processus borne a 300 s : la borne pytest le couvre (cliquet R2)
def test_l_audit_ci_reference_reste_vert_apres_les_gardes_dist_promotion(tmp_path):
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    # R3 du pre-vol 4 (15/11) : un basetemp SOUS tmp_path s'empile sous celui du bloc et depasse MAX_PATH
    # (faux rouge d'ordre mesure sur le NR jumeau). Basetemp court, hors de l'arbre du bloc, nettoye.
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


_REPETITION = r'''
import sys, types
racine = sys.argv[1]
sys.path[:] = [racine + "/tools"] + [p for p in sys.path if p and not p.replace("\\", "/").rstrip("/").endswith("Nokido")]
import dist_promotion as DP
DP.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="", stderr=""))
DP.auditer_snapshot = lambda essai: {"ok": True, "bloquants": [], "avertis": [], "illisibles": []}
purges = []
sys.modules["tools.forge_release_chaine"] = types.SimpleNamespace(
    purger_dossiers_release=lambda base, prefixe, succes: purges.append((prefixe, succes)))
rc = DP.repetition("0.0.1", "abc", essai=sys.argv[2])
print("RC", rc, "PURGES", purges)
'''


@pytest.mark.timeout(90)
def test_repetition_lancee_en_script_finit_son_menage(tmp_path):
    """22/12 (job_a961fe8248ab) : lance en script, sys.path ne porte que tools/ -- `from app...` levait
    ModuleNotFoundError APRES une repetition reussie, rc=1 a tort."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    p = subprocess.run([sys.executable, "-c", _REPETITION, str(RACINE), str(tmp_path / "essai")], cwd=str(tmp_path),
                       env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=80)
    assert "RC 0 PURGES [('dist_promo_', True)]" in p.stdout, (p.stdout + p.stderr)[-900:]


def test_module_rend_l_entree_sys_modules():
    """Garde structurelle : _module() restaure l'entree precedente apres exec_module."""
    src = (RACINE / POLLUEUR).read_text(encoding="utf-8")
    debut = src.index("def _module(")
    corps = src[debut: src.index("\n\n\n", debut)]
    assert "finally" in corps and "precedent" in corps, "_module doit restaurer sys.modules['dist_promotion']"

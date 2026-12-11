"""NR 08/12 -- `run action=python` avec un CHEMIN de fichier en `script` est signale (rien ne s'y execute).

Paye 2x le 08/12 : sondes du pid 21056 et de l'empreinte de consigne, sortie VIDE sans erreur, lue d'abord comme
« rien trouve ». `script` y est du code : le chemin est une expression nue.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import hook_capability_gate as g  # noqa: E402

OUTIL = "mcp__nokido-oauth__run"


def test_chemin_windows_signale_et_donne_la_bonne_forme():
    touche, msg = g.verdict_forme(OUTIL, {"action": "python", "script": "C:/tmp/drafts/qui_ci_21056.py"})
    assert touche is True
    assert "run_job" in msg and "trusted_script" in msg and "ILLISIBLE" in msg


def test_chemin_relatif_et_antislash_signales():
    assert g.verdict_forme(OUTIL, {"action": "python", "script": "tools\\forge_x.py"})[0] is True
    assert g.verdict_forme(OUTIL, {"action": "python", "script": "sonde.py"})[0] is True


def test_vrai_code_python_jamais_signale():
    for code in ("print(1)", "import os\nprint(os.getcwd())", "open('a.py').read()", "x = 'b.py'"):
        assert g.verdict_forme(OUTIL, {"action": "python", "script": code})[0] is False, code


def test_run_job_avec_chemin_jamais_signale_par_cette_regle():
    touche, msg = g.verdict_forme(OUTIL, {"action": "run_job", "script": "C:/tmp/drafts/x.py"})
    assert "run action=python" not in msg

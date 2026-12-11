"""NR 25/11 nuit (owner : « j'autorise le passthrough etroit ») : le CLI en service presente l'outil Monitor aux hooks
avec tool_name='Bash' (mesure : refus affichant « Outil : 'Bash' »). Le bloc Monitor de bash_guard ne se declenchait
plus -> le veilleur prescrit par le hook [forme] etait refuse. La forme CLOSE deja sanctionnee (_MONITOR_OK) passe
quel que soit le nom d'outil ; tout le reste reste refuse (chainage, substitution, autre script, chemin)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GARDE = ROOT / "tools" / "bash_guard.py"
PY = '"%USERPROFILE%/miniforge3/python.exe"'
CLI = '"%NOKIDO_ROOT%/tools/forge_job_watch_cli.py"'


def _rc(commande: str, outil: str) -> int:
    entree = json.dumps({"tool_name": outil, "tool_input": {"command": commande}})
    return subprocess.run([sys.executable, str(GARDE)], input=entree, capture_output=True, text=True,
                          errors="replace", timeout=60).returncode


def test_forme_close_passe_sous_le_nom_bash():
    for outil in ("Bash", "Monitor"):
        assert _rc(f"{PY} {CLI} --delegations --de CLAUDE --intervalle 30 --gel 900", outil) == 0
        assert _rc(f"{PY} {CLI} --task job_abc_1_claude_task_assign --flux", outil) == 0
        assert _rc(f"{PY} {CLI} --hub-restart", outil) == 0


def test_hors_forme_toujours_refuse_sous_bash():
    assert _rc(f"{PY} {CLI} --delegations && del x", "Bash") == 2
    assert _rc(f"{PY} {CLI} --delegations $(whoami)", "Bash") == 2
    assert _rc(f"{PY} {CLI} --delegations --de C:/chemin", "Bash") == 2
    assert _rc(f'{PY} "%NOKIDO_ROOT%/tools/forge_task_executor.py" --x', "Bash") == 2

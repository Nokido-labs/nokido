"""NR (owner 10/12) : le headless Claude peut deleguer a des sous-agents (outil Agent) ; Bash reste borne."""
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
fte = importlib.import_module("forge_task_executor")


def test_headless_peut_lancer_des_sous_agents():
    assert "Agent" in fte._OUTILS_CLAUDE.split()


def test_bash_reste_borne_aux_formes_listees():
    outils = fte._OUTILS_CLAUDE.split()
    assert "Bash" not in outils                      # jamais un Bash sans motif
    assert all(o.startswith("Bash(") for o in outils if o.startswith("Bash"))

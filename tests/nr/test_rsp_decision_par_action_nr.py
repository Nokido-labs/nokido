"""NR IDN-RSP-002 -- RSP decide PAR ACTION, la ou l'action est visible (17/12).

Mesure (job_cb7c0551e159) : 34 executions ring 3 en 8 j, dont 32 STATE_ENCODER ; enquete e3c48660f + relecture
7934ddfd2 : STATE_ENCODER n'appelle que `run` action=worker_status (lecture du pool, aucun shell). Le bloc
`[RSP][observe]` de forge_videur.authorize ne voyait ni l'action (appel sans args) ni le ring 3 (ring >= 4 seul).
Contrats (matrice identite, ligne IDN-RSP-002) :
  1. `run` worker_status / job_status au ring 3 : hors execution, jamais refuse ;
  2. `run` python (ou action inconnue / absente) au ring 3 : execution non conforme ; observe -> passe, enforce -> refus ;
  3. ring <= 2 : conforme ;
  4. interrupteur NOKIDO_RSP_MODE lu A CHAQUE APPEL, toute valeur hors 'enforce' = observe ;
  5. le controle de ring du registre (forge_mcp_registry) consulte decider_appel avec les args.
"""
# pylint: disable=wrong-import-position,import-error  # chemin amorce
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.tools import forge_rsp_gate as R  # noqa: E402


@pytest.mark.parametrize("action", ["worker_status", "job_status"])
def test_lecture_ring3_hors_execution(monkeypatch, action):
    """Lecture d'etat au ring 3 : hors execution, meme en enforce."""
    monkeypatch.setenv("NOKIDO_RSP_MODE", "enforce")
    d = R.decider_appel("run", {"action": action}, 3)
    assert d["execution"] is False
    assert d["refuser"] is False


@pytest.mark.parametrize("args", [{"action": "python"}, {"action": "action_inconnue"}, {}])
def test_execution_ring3_observe_passe(monkeypatch, args):
    """Execution ring 3 en observe : non conforme, journalisable, pas refusee."""
    monkeypatch.delenv("NOKIDO_RSP_MODE", raising=False)
    d = R.decider_appel("run", args, 3)
    assert d["execution"] is True
    assert d["verdict"] == "non_conforme"
    assert d["refuser"] is False


@pytest.mark.parametrize("outil", ["run", "run_job", "execute", "oracle_python_repl"])
def test_execution_ring3_enforce_refuse(monkeypatch, outil):
    """Execution ring 3 en enforce : refus."""
    monkeypatch.setenv("NOKIDO_RSP_MODE", "enforce")
    d = R.decider_appel(outil, {"action": "python"} if outil == "run" else {}, 3)
    assert d["refuser"] is True


def test_ring2_conforme(monkeypatch):
    """Ring <= 2 : conforme, jamais refuse."""
    monkeypatch.setenv("NOKIDO_RSP_MODE", "enforce")
    d = R.decider_appel("run", {"action": "python"}, 2)
    assert d["verdict"] == "conforme"
    assert d["refuser"] is False


def test_valeur_inattendue_vaut_observe(monkeypatch):
    """Interrupteur : une valeur inattendue n'arme pas le refus."""
    monkeypatch.setenv("NOKIDO_RSP_MODE", "ENFORCE ")
    assert R.decider_appel("run", {"action": "python"}, 3)["mode"] == "enforce"
    monkeypatch.setenv("NOKIDO_RSP_MODE", "oui")
    assert R.decider_appel("run", {"action": "python"}, 3)["refuser"] is False


def test_outil_hors_execution():
    """Un outil qui n'execute pas n'est pas juge par RSP."""
    assert R.decider_appel("read", {}, 3)["execution"] is False


def test_registre_consulte_decider_appel():
    """Cablage : le controle de ring du registre passe les args a decider_appel."""
    # 20/12 (cliquet CI-HERM-SOURCE-002) : lu sur l'ARBRE syntaxique, plus sur une sous-chaine du texte source.
    import ast
    arbre = ast.parse((ROOT / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8"))
    assert any(isinstance(c, ast.Call)
               and (c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", None)) == "decider_appel"
               and [getattr(a, "id", None) for a in c.args] == ["name", "args", "ring"]
               for c in ast.walk(arbre)), "le registre ne passe plus (name, args, ring) a decider_appel"

"""NR 20/11 -- moindre exposition PAR TACHE (owner : « adoptons la securite la plus adaptee, inutile d'exposer tout sur des
taches assignees »).

Mesure du jour : depuis l'ouverture du ring 1 aux sujets prives, `_avec_worktree_tache` ne retirait les fichiers prives
que pour un agent EXPOSE ; un agent ring 1 recevait donc tous les fichiers prives dans le worktree d'une tache qui n'en a
pas besoin. Repris du diff partiel de Codex (worktree codex_6701f4e9e729, non commite). Contrats :
  1. les fichiers prives ne restent que si la consigne touche un sujet prive ET que l'agent n'est pas expose ;
  2. toute autre combinaison les retire, ring 1 compris ;
  3. le worktree de tache applique cette regle avant de confier le worktree a l'agent.
Sujets FICTIFS : ce fichier part dans le depot public.
"""
from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402

pytestmark = pytest.mark.timeout(120)


@pytest.fixture(scope="module")
def executeur():
    spec = importlib.util.spec_from_file_location("moindre_exposition_executeur_nr", RACINE / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["moindre_exposition_executeur_nr"] = m
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("consigne,agent,garder", [
    ("analyse le projet fictif", "RING1_FICTIF", True),
    ("corrige le juge de livraison", "RING1_FICTIF", False),
    ("analyse le projet fictif", "EXPOSE_FICTIF", False),
    ("corrige le juge de livraison", "EXPOSE_FICTIF", False),
])
def test_garder_les_fichiers_prives_seulement_si_la_tache_les_exige(executeur, monkeypatch, consigne, agent, garder):
    monkeypatch.setattr(executeur, "_consigne_sujet_prive", lambda d: "projet fictif" in d)
    monkeypatch.setattr(M, "agent_expose", lambda a, ring=None: a == "EXPOSE_FICTIF")
    assert executeur._garder_fichiers_prives(consigne, agent) is garder


def _source_fonction(rel, nom):
    src = (RACINE / rel).read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom:
            return "\n".join(src.splitlines()[n.lineno - 1:n.end_lineno])
    raise AssertionError(nom)


def test_le_worktree_de_tache_applique_la_regle_avant_l_agent():
    corps = _source_fonction("tools/forge_task_executor.py", "_avec_worktree_tache")
    assert "_garder_fichiers_prives(" in corps
    assert corps.index("_garder_fichiers_prives(") < corps.index("_WT_TACHE.set(wt)")

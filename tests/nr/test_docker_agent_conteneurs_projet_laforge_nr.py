"""NR : le broker docker_action reconnait les conteneurs du projet compose « laforge » comme Nokido-geres.

Vecu 14/11 (MAJ Crawl4AI, GO owner) : `docker_action start laforge-crawl4ai-1` -> PARK « conteneur non-Nokido ».
Le projet compose de Nokido s'appelle toujours `laforge` (tools/forge_docker_keeper.CRAWL4AI_PROJET), ses conteneurs
sont donc `laforge-<service>-1` ; le renommage LaForge -> Nokido avait laisse `nokido-` seul dans les prefixes.
Reste strict : un conteneur etranger reste PARK.
"""
import os
import sys

import pytest

_APP = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "app")
if _APP not in sys.path:
    sys.path.insert(0, _APP)

agent = pytest.importorskip("forge_docker_agent", reason="broker non importable")


def test_conteneur_du_projet_laforge_autorise():
    decision = agent.decide(["start", "laforge-crawl4ai-1"])
    assert decision[0] == "ALLOW", decision


def test_conteneur_etranger_reste_parque():
    decision = agent.decide(["start", "postgres-etranger-1"])
    assert decision[0] == "PARK", decision

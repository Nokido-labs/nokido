"""NR -- Codex n'est plus filtre sur les sujets prives (decision owner du 2026-11-19).

Le 6/11 l'owner avait retenu les sujets prives pour tout client LLM hors liste blanche ; CODEX figurait parmi les
prefixes exposes. Le 19/11, deux consignes de debat ont ete refusees a Codex (« [SUJET PRIVE] consigne touchant un sujet
prive refusee pour CODEX ») et l'owner a tranche, informe que ce qui part vers Codex part chez son fournisseur :
« codex ne devrait pas avoir de frein sur sujet prive, il est ring 1 aussi », puis, au choix multiple, « Lever
entierement ».

Ce test tient la decision ET sa borne PAR NOM : hors registre, toute autre surface au prefixe expose le reste.
20/11 : l'owner a elargi la decision (« tout le ring 1 est ouvert », choix multiple « Tout le ring 1, sans
exception ») : un ring <= 1 au registre n'est plus expose, quel que soit son prefixe -- tenu par
test_membrane_ring1_sans_filtre_nr. Ici le registre est coupe pour tester les seules regles par nom.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))

from nokido_agent.app import forge_sovereign_membrane as M  # noqa: E402


def test_codex_n_est_plus_expose():
    assert M.agent_expose("CODEX") is False
    assert M.agent_expose("agt_codex") is False
    assert M.agent_expose("codex", ring=1) is False


def test_les_autres_surfaces_restent_exposees_hors_registre(monkeypatch):
    monkeypatch.setattr(M, "_ring_registre", lambda nom: None)
    for agent in ("OPENCODE_GLM", "OPENCODE_GPTOSS", "VIBE", "MISTRAL", "CLINE", "COPILOT", "MAMMOUTH", "BRIDGE_X"):
        assert M.agent_expose(agent) is True, agent


def test_une_identite_inconnue_de_ring_3_reste_exposee():
    assert M.agent_expose("INCONNU_XYZ", ring=3) is True

"""NR 16/12 : scan_outbound ne laisse plus partir un secret place AU-DELA de la borne de scan.

`scan_outbound` tronquait le prompt a _MAX_SCAN_LEN (256 Ko, borne anti-DoS) puis ne scannait que ce debut :
le reste partait au cloud sans examen (les contextes Gemini depassent largement 256 Ko). Le scan se fait
desormais par fenetres bornees qui se chevauchent : cout lineaire (la borne anti-DoS reste par fenetre), couverture
totale, y compris un secret a cheval sur deux fenetres. Cles factices construites a l'execution.
"""
from __future__ import annotations

import pytest

from nokido_agent.app import forge_secret_guard as sg

_CLE = "gh" + "p_" + "A" * 40  # forme GitHub, factice


@pytest.fixture(autouse=True)
def _petite_borne(monkeypatch):
    monkeypatch.setattr(sg, "_MAX_SCAN_LEN", 1000)


def test_secret_apres_la_borne_bloque():
    with pytest.raises(sg.SecretLeakBlocked):
        sg.scan_outbound("x " * 3000 + _CLE, provider="cloud")


def test_secret_a_cheval_sur_deux_fenetres_bloque():
    # Bourrage NEUTRE (mots courts : un long `yyyy...` declenche un autre motif et masquait le cas) ;
    # la cle commence a 990, la borne coupe a 1000.
    bourrage = "y " * 495
    sg.scan_outbound(bourrage, provider="cloud")  # temoin : le bourrage seul est propre
    with pytest.raises(sg.SecretLeakBlocked):
        sg.scan_outbound(bourrage + _CLE + " fin", provider="cloud")


def test_long_prompt_propre_passe():
    sg.scan_outbound("z " * 5000, provider="cloud")


def test_local_toujours_ignore():
    sg.scan_outbound("x " * 3000 + _CLE, provider="ollama", local_only=True)

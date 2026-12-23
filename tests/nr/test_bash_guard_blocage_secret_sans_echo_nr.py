"""NR : quand bash_guard bloque une commande pour FUITE DE SECRET, il ne la réaffiche pas.

Défaut (CodeQL py/clear-text-logging, tools/bash_guard.py) : le message de blocage contenait `command[:200]`,
c'est-à-dire le secret même que la règle protège ; stderr du hook remonte au transcript de l'agent.

Test d'EFFET : le hook est lancé tel qu'il est invoqué (JSON sur stdin, code de sortie et stderr lus).
`NR_BASH_GUARD_HOOK` permet de rejouer le test contre une autre version du hook (preuve rouge sur HEAD).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_HOOK = Path(os.environ.get("NR_BASH_GUARD_HOOK") or (_ROOT / "tools" / "bash_guard.py"))
BLOQUE = 2
MARQUEUR = "ZQ" + "marqueur" + "7319"  # valeur factice, assemblée pour ne ressembler à aucun secret dans la source


def juge(commande: str) -> tuple[int, str]:
    p = subprocess.run(
        [sys.executable, str(_HOOK)],
        input=json.dumps({"tool_input": {"command": commande}}),
        capture_output=True,
        text=True,
        errors="replace",
        timeout=60,
    )
    return p.returncode, p.stderr


@pytest.mark.parametrize(
    "commande",
    [
        "curl https://u:" + MARQUEUR + "@exemple.invalid/x",          # credentials dans l'URL
        "echo $" + MARQUEUR + "_TOKEN",                                # echo d'une variable de secret
    ],
)
def test_blocage_fuite_ne_reaffiche_pas_la_commande(commande):
    code, err = juge(commande)
    assert code == BLOQUE and "fuite de secret" in err, err
    assert MARQUEUR not in err, "le message de blocage réaffiche la commande (et donc le secret)"
    assert "masquee" in err


def test_blocage_ordinaire_garde_la_commande_lisible():
    """Le masquage est étroit : un refus qui n'est PAS une fuite de secret continue de montrer la commande."""
    code, err = juge("ls " + MARQUEUR)
    assert code == BLOQUE, err
    assert "fuite de secret" not in err
    assert MARQUEUR in err

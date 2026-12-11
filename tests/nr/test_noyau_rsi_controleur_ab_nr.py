"""NR lot G -- meta-controleur AB-MCTS minimal du noyau RSI : ELARGIR vs APPROFONDIR par Thompson (Beta), appris sur
les progres OBSERVES ; une evaluation inconnue (None) n'apprend rien ; un bras inconnu est refuse. Jamais un juge."""
from __future__ import annotations

import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_autonomous_loops as AL  # noqa: E402


def test_apprend_le_bras_qui_progresse():
    c = AL.ControleurAB(rng=random.Random(7))
    for _ in range(30):
        c.retour("elargir", True)
        c.retour("approfondir", False)
    choix = [c.choisir() for _ in range(200)]
    assert choix.count("elargir") > 180, choix.count("elargir")


def test_inconnu_n_apprend_rien_et_bras_inconnu_refuse():
    c = AL.ControleurAB(rng=random.Random(1))
    avant = c.etat()
    c.retour("approfondir", None)
    assert c.etat() == avant
    with pytest.raises(ValueError):
        c.retour("sauter", True)


def test_sans_donnees_explore_les_deux_bras():
    c = AL.ControleurAB(rng=random.Random(3))
    choix = {c.choisir() for _ in range(50)}
    assert choix == {"elargir", "approfondir"}

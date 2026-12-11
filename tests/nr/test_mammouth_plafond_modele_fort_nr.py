"""NR 24/11 : plafond Mammouth releve a 0,20 $ pour un modele FORT nomme explicitement (choix owner).

Mesure 24/11 : `ask provider=mammouth model=gpt-5.5` refuse a 1 500 jetons (0,0502 $ > 0,05 $), puis reponse VIDE a
1 100 jetons (modele a raisonnement : budget de sortie consomme). Choix owner (AskUserQuestion) : 0,20 $ par appel
SEULEMENT pour une consultation explicite (modele nomme), 0,05 $ reste le defaut (budget API 2 $, owner 20/11).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))

import forge_free_tier_census as FC  # noqa: E402

pytestmark = pytest.mark.timeout(30)


def test_plafonds_declares():
    # 28/11 : plafond fort releve a 0,50 $ (choix owner) ; defaut inchange.
    assert FC.MAMMOUTH_PLAFOND_APPEL_USD == pytest.approx(0.05)
    assert FC.MAMMOUTH_PLAFOND_APPEL_FORT_USD == pytest.approx(0.50)


def test_modele_nomme_recoit_le_plafond_fort():
    assert FC.plafond_appel_mammouth("gpt-5.5") == pytest.approx(0.50)


def test_defaut_ou_absent_garde_le_plafond_bas():
    assert FC.plafond_appel_mammouth(FC.MAMMOUTH_MODELE_DEFAUT) == pytest.approx(0.05)
    assert FC.plafond_appel_mammouth(None) == pytest.approx(0.05)
    assert FC.plafond_appel_mammouth("") == pytest.approx(0.05)


def test_le_plafond_fort_borne_toujours():
    cat = {"modeles": {"fort": {"prix_entree_usd_mtok": 10.0, "prix_sortie_usd_mtok": 40.0}}}
    ok, _, cout = FC.verifier_appel_mammouth("fort", 3000, 4000, cat, plafond=FC.plafond_appel_mammouth("fort"))
    assert ok and 0.05 < cout <= 0.50
    ok, raison, _ = FC.verifier_appel_mammouth("fort", 3000, 14000, cat, plafond=FC.plafond_appel_mammouth("fort"))
    assert not ok and "plafond" in raison

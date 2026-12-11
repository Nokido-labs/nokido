# -*- coding: utf-8 -*-
"""NR 2026-11-25 — Détection et rejet des pages de verification anti-robot (captcha).

Decision owner 25/11 : ajouter un garde `_is_captcha_page` dans `_step_ingest`
pour rejeter les pages 'Performing security verification' qui n'ont aucun
contenu scientifique. Voir consigne veille_anti_captcha_depollution.md.

Marqueur de regression : toute page dont le contenu contient
'performing security verification' doit etre excludee du vecteuriel.
"""

from __future__ import annotations

import sys
import os

# Pour accéder au module app depuis le repo racine
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))

from app.forge_watch_agent import _is_captcha_page


def test_is_captcha_page_doi():
    """Page captcha de doi.org signature 'Performing security verification'."""
    content = (
        "Performing security verification\n"
        "This page requires bot verification to continue.\n"
        "\n"
        "Continue with Google\n"
        "Continue with Microsoft Account\n"
    )
    assert _is_captcha_page(content) is True


def test_is_captcha_page_royal_society():
    """Page captcha de royal-society.org signature 'Performing security verification'."""
    content = (
        "Performing security verification\n"
        "We need to verify you are not a robot.\n"
        "\n"
        "Continue\n"
    )
    assert _is_captcha_page(content) is True


def test_is_captcha_page_not_captcha():
    """Article scientifique ne doit pas etre detecte comme captcha."""
    content = (
        "Morphogenesis is the process by which an organism takes shape.\n"
        "It involves local rules and a target form.\n"
        "Reacto-diffusion produces stable patterns from two morphogens.\n"
    )
    assert _is_captcha_page(content) is False


def test_is_captcha_page_empty():
    """Texte vide ne doit pas etre detecte comme captcha."""
    assert _is_captcha_page("") is False


def test_is_captcha_page_lowercase():
    """Detection en minuscule."""
    content = (
        "performing security verification\n"
        "this page requires bot verification\n"
    )
    assert _is_captcha_page(content) is True


if __name__ == "__main__":
    # Exécution directe pour vérification rapide
    import warnings
    warnings.filterwarnings("ignore")

    # Tests manuels
    assert _is_captcha_page("Performing security verification\ncontinue") is True
    assert _is_captcha_page("This is a normal article about biology") is False
    assert _is_captcha_page("") is False
    print("Tous les tests manuels reussis.")
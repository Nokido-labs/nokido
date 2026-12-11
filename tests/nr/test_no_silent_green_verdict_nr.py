# -*- coding: utf-8 -*-
"""NR — un verdict vert silencieux (0.assertion) ne doit jamais arriver.

Trois cas sur des suites factices (tmp_path) :
  0 test collecté        → pas vert (UNKNOWN ou FAIL)
  100 % skippés           → pas vert (UNKNOWN)
  1 test réel passant     → vert (PASS)

Verrouille le comportement de `verdict_bloc` ci_local.py pour qu'un bilan
à 0 test ne puisse jamais ressortir `PASS`.
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ci_local  # noqa: E402 - chargement après path update


def _bilan(tests=0, failures=0, errors=0, skipped=0):
    """Helper pour construire un bilan minimal."""
    from ci_local import bilan_preuve
    # On simule un seul bloc
    from ci_local import verdict_bloc, verdict_suite
    return {"suite pure": verdict_bloc(0, "", {
        "tests": tests, "failures": failures, "errors": errors, "skipped": skipped
    })}


# ----------------------------------------------------- ce qui NE doit PAS racheter

def test_zerotest_ne_vaut_pas_vert():
    """0 test collecté ne doit jamais donner PASS."""
    resultat = _bilan(tests=0, failures=0, errors=0, skipped=0)
    assert resultat["suite pure"] != "PASS", (
        "BUG : 0 test collecté ne doit pas valoir PASS (vert silencieux)"
    )


def test_100pourcent_skippe_ne_vaut_pas_vert():
    """Tout skippé (tests=0, skipped>0) ne doit jamais donner PASS."""
    resultat = _bilan(tests=0, failures=0, errors=0, skipped=10)
    assert resultat["suite pure"] != "PASS", (
        "BUG : 100 % skippé ne doit pas valoir PASS (vert silencieux)"
    )


def test_un_test_reel_passe_vert():
    """1 test réel passant doit donner PASS."""
    resultat = _bilan(tests=1, failures=0, errors=0, skipped=0)
    assert resultat["suite pure"] == "PASS", (
        "1 test réel passant doit valoir PASS"
    )

# ----------------------------------------------------- ce qui reste rouge

def test_zerotest_est_inconnu():
    """0 test collecté doit donner UNKNOWN, pas PASS."""
    resultat = _bilan(tests=0, failures=0, errors=0, skipped=0)
    assert resultat["suite pure"] == "UNKNOWN", (
        "0 test collecté doit valoir UNKNOWN, pas PASS"
    )


def test_100pourcent_skippe_est_inconnu():
    """Tout skippé doit donner UNKNOWN, pas PASS."""
    resultat = _bilan(tests=0, failures=0, errors=0, skipped=10)
    assert resultat["suite pure"] == "UNKNOWN", (
        "100 % skippé doit valoir UNKNOWN, pas PASS"
    )
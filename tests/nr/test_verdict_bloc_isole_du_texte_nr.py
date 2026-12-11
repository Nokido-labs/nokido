"""Un test ne fabrique pas de verdict de bloc : seul le signal du lanceur compte."""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
import ci_local as ci  # noqa: E402


def test_texte_imprime_par_un_test_ne_fabrique_pas_timeout_nr():
    out = "+++ Timeout +++\nTimeout ++++\n"
    assert ci.verdict_bloc(1, out, None) == "UNKNOWN"


def test_delai_mesure_par_le_parent_donne_timeout_nr():
    assert ci.verdict_bloc(1, "", None, delai_depasse=True) == "TIMEOUT"


def test_delai_ne_masque_pas_un_junit_nr():
    bilan = {"tests": 3, "problemes": 0}
    assert ci.verdict_bloc(0, "", bilan, delai_depasse=True) == "PASS"

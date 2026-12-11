"""NR 2026-11-14 : le budget interne declare d'un test (timeout=N d'un sous-processus) fait loi sur le
timeout global de la suite pure (--timeout=30).

Mesure (pre-vol job_78cd46c44b2d) : test_offline_trainer_pont_py314t_nr lance py314t avec timeout=120 ;
sous RAM a 85 % l'enfant a depasse 30 s, et pytest-timeout (methode thread, Windows) a tue TOUTE la
session : bloc pur ampute, verdicts C/D jamais obtenus. Famille mesuree (AST, job_2a2b1fac6fbf) : 26 tests
dont 2 NR ecrits le meme jour. La conftest NR ajoute timeout(budget + 30) quand aucun marqueur ne couvre.
"""
# pylint: disable=using-constant-test,wrong-import-position,missing-function-docstring
# using-constant-test : le `if False:` DECLARE un budget sans l'executer (c'est ce que la conftest lit) ;
# wrong-import-position : tests/nr ajoute a sys.path avant l'import (mode importlib, cf. garde threads).
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import _budget_timeout as B  # noqa: E402


def _fonction_a_budget():
    subprocess.run(["x"], timeout=120)


def test_le_budget_interne_est_lu():
    assert B.budget_interne(_fonction_a_budget) == 120
    assert B.timeout_requis(_fonction_a_budget) == 150


def test_sous_le_timeout_global_rien_n_est_requis():
    def petit():
        subprocess.run(["x"], timeout=10)

    assert B.timeout_requis(petit) is None


def test_source_illisible_ne_requiert_rien():
    assert B.timeout_requis(len) is None


def test_ce_test_recoit_son_marqueur_par_la_conftest(request):
    if False:  # budget DECLARE, jamais execute : c'est la declaration que la conftest lit
        subprocess.run(["x"], timeout=75)
    m = request.node.get_closest_marker("timeout")
    assert m is not None and m.args and m.args[0] >= 75, m

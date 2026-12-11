"""NR (23/11) : `ci_local --impacte` avec le moteur testmon ne doit pas desactiver le cacheprovider.

Mesure : la suite pure de `--impacte` mourait en INTERNALERROR des pytest_configure (testmon/configure.py :
`options["lf"]` -> KeyError: 'lf') parce que la commande portait `-p no:cacheprovider`, qui retire l'option
`--lf` dont testmon a besoin. Aucune iteration --impacte n'avait donc jamais pu tourner (SUITE_INCOMPLETE,
« 1 bloc sans preuve », jobs job_ecd4607b1604 et job_a983253867e7).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _ci_local():
    spec = importlib.util.spec_from_file_location("ci_local_nr_cache", RACINE / "tools" / "ci_local.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_testmon_garde_le_cacheprovider_et_range_son_cache_dans_sandbox():
    C = _ci_local()
    opts = C._options_cache_pytest(["-p", "testmon.pytest_testmon", "--testmon"])
    assert "no:cacheprovider" not in opts
    caches = [o for o in opts if o.startswith("cache_dir=")]
    assert len(caches) == 1 and "sandbox" in caches[0]


def test_sans_testmon_le_cacheprovider_reste_coupe():
    C = _ci_local()
    assert C._options_cache_pytest([]) == ["-p", "no:cacheprovider"]


def test_la_commande_de_la_suite_pure_passe_par_le_helper():
    src = (RACINE / "tools" / "ci_local.py").read_text(encoding="utf-8")
    debut = src.index("_cmd = [PY, \"-m\", \"pytest\", *_args_tests, *_impacte_args")
    assert "_options_cache_pytest(_impacte_args)" in src[debut:debut + 300]

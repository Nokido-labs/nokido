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


_TESTMON = ["-p", "testmon.pytest_testmon", "--testmon"]


def test_les_blocs_de_la_suite_pure_gardent_le_cacheprovider_sous_testmon(tmp_path):
    """Repro 13/12 (job_f3718c73401c) : les 17 blocs --impacte sortaient rc=3 en 0,7 s, INTERNALERROR
    KeyError: 'lf' -- le chemin PAR BLOCS ecrivait `-p no:cacheprovider` en dur, le helper n'etait suivi que
    par le chemin d'un seul tenant. Comportement observe sur la commande reellement lancee."""
    ci = _ci_local()
    cmds = []

    def faux_run(nom, cmd, **kw):
        cmds.append(list(cmd))
        return nom, True

    (tmp_path / "art").mkdir()
    ci._lancer_blocs_suite_pure(tmp_path, [["tests/nr/inexistant_nr.py"]], tmp_path / "art", tmp_path / "bt", [],
                                {}, run=faux_run, args_extra=list(_TESTMON))
    assert cmds, "aucun bloc lance"
    assert "no:cacheprovider" not in cmds[0], cmds[0]
    assert "--testmon" in cmds[0]


def test_sans_testmon_les_blocs_coupent_toujours_le_cacheprovider(tmp_path):
    ci = _ci_local()
    cmds = []
    (tmp_path / "art").mkdir()
    ci._lancer_blocs_suite_pure(tmp_path, [["tests/nr/inexistant_nr.py"]], tmp_path / "art", tmp_path / "bt", [],
                                {}, run=lambda nom, cmd, **kw: (cmds.append(list(cmd)), (nom, True))[1])
    assert cmds and "no:cacheprovider" in cmds[0], cmds


def test_la_collecte_des_attendus_garde_le_cacheprovider_sous_testmon(monkeypatch, tmp_path):
    ci = _ci_local()
    vus = []

    def faux(cmd, **kw):
        vus.append(list(cmd))
        raise OSError("nr : pas de lancement")

    monkeypatch.setattr(ci.subprocess, "run", faux)
    assert ci._collecter_attendus(tmp_path, ["tests/nr/x_nr.py"], ["tests/nr/x_nr.py", *_TESTMON], {}) is None
    assert vus and "no:cacheprovider" not in vus[0], vus


def test_la_commande_de_la_suite_pure_passe_par_le_helper():
    src = (RACINE / "tools" / "ci_local.py").read_text(encoding="utf-8")
    debut = src.index("_cmd = [PY, \"-m\", \"pytest\", *_args_tests, *_impacte_args")
    assert "_options_cache_pytest(_impacte_args)" in src[debut:debut + 300]

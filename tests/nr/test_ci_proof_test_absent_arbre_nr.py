"""NR P0-B2 : preuve « test absent / arbre exact » ; un skip n'est PAS un absent."""
from __future__ import annotations

import pathlib
import sys

RACINE = pathlib.Path(__file__).resolve().parents[2]
for _p in (RACINE / "tools", RACINE / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ci_local as cl  # noqa: E402
import forge_ci_proof as fp  # noqa: E402

_INNER = {"": "", "skipped": "<skipped/>", "failure": "<failure/>", "error": "<error/>"}


def _junit(chemin, cas):
    corps = "".join('<testcase classname="%s" name="%s">%s</testcase>' % (cn, n, _INNER[e])
                    for cn, n, e in cas)
    chemin.write_text('<testsuites><testsuite tests="%d">%s</testsuite></testsuites>'
                      % (len(cas), corps), encoding="utf-8")
    return chemin


def test_executes_inclut_skipped_et_compte(tmp_path):
    x = _junit(tmp_path / "a.xml", [("t.m", "a", ""), ("t.m", "b", "skipped"),
                                    ("t.m", "c", "failure"), ("t.m", "d", "error")])
    assert fp.tests_executes([x]) == {"t.m::a", "t.m::b", "t.m::c", "t.m::d"}
    assert fp.compte_skipped([x]) == 1


def test_normalize_id():
    n = fp.normalize_id
    assert n("tests/nr/test_x.py::test_a") == "tests.nr.test_x::test_a"
    assert n("tests/nr/test_x.py::TestC::test_a[1-a/b::c]") == "tests.nr.test_x.TestC::test_a[1-a/b::c]"
    assert n("tests/nr/test_x.py") is None


def test_skip_n_est_pas_absent():
    att = {"t.m::a", "t.m::b"}
    assert fp.compute_diff(att, {"t.m::a", "t.m::b"}) == set()
    assert fp.compute_diff(att, {"t.m::a"}) == {"t.m::b"}


def test_verdict_recalcule_depuis_junit(tmp_path):
    ok = _junit(tmp_path / "ok.xml", [("t.m", "a", ""), ("t.m", "b", "skipped")])
    ko = _junit(tmp_path / "ko.xml", [("t.m", "a", "failure")])
    assert fp.verdicts_junit([ok, ko]) == ["PASS", "FAIL"]
    assert fp.verdicts_junit([tmp_path / "absent.xml"]) == ["FAIL"]


def test_etat_arbre_illisible_non_certifiant():
    assert fp.etat_arbre(str(RACINE / "inexistant_xyz")) == "ILLISIBLE"
    m = {"schema_version": fp.SCHEMA, "extra": {"tree_state": "ILLISIBLE"}}
    ok, motif = fp.certifie_tests(m)
    assert not ok and "arbre" in motif


def _lancer(tmp_path, attendus_par_bloc, cas_par_bloc):
    def run(nom, cmd, blocking=True, env=None, cwd=None, veilleur=None):
        xml = [c.split("=", 1)[1] for c in cmd if c.startswith("--junitxml=")][0]
        i = int(xml.rsplit("_", 1)[1].split(".")[0])
        _junit(pathlib.Path(xml), cas_par_bloc[i - 1])
        run.par_nom[nom] = {"rc": 0, "sortie": "ok"}
        run.dernier = run.par_nom[nom]
        return nom, True
    run.par_nom = {}
    blocs = [["tests/nr/a%d.py" % i] for i in range(len(cas_par_bloc))]
    return cl._lancer_blocs_suite_pure(
        RACINE, blocs, tmp_path, tmp_path / "bt", [], {}, run=run,
        collecter=lambda racine, bloc, args, env: set(attendus_par_bloc[blocs.index(bloc)]))


def test_chemin_reel_test_attendu_sans_cas_rend_non_certifiant(tmp_path):
    res = _lancer(tmp_path, [{"t.m::a", "t.m::b"}], [[("t.m", "a", "")]])
    assert res["attendus"] == {"bloc 1/1": ["t.m::a", "t.m::b"]}
    assert res["executes"] == {"bloc 1/1": ["t.m::a"]}
    ex = fp.extra_test_absent(res, "")
    ok, motif = fp.certifie_tests({"schema_version": fp.SCHEMA, "extra": ex})
    assert not ok and "absent" in motif


def test_chemin_reel_skip_legitime_reste_vert(tmp_path):
    res = _lancer(tmp_path, [{"t.m::a", "t.m::b"}], [[("t.m", "a", ""), ("t.m", "b", "skipped")]])
    ex = fp.extra_test_absent(res, "")
    assert ex["skipped"] == 1 and ex["verdict_declare"] == ex["verdict_recalcule"] == "PASS"
    assert fp.certifie_tests({"extra": ex})[0]

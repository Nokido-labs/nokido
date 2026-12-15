"""NR -- etage 0 de la CI de reference (SPEC CI rev5 §5.1, Lot 0b ; owner 12/12 « lançons tous ces durcissements »).

Une CI complete de 60 min tombait sur ce qu'un controle de 5 min aurait vu (classes B cliquets, C generateurs, D code
modifie sans son test). L'etage 0 joue ces controles dans le worktree du SHA AVANT l'etage 1, avec les statuts de la
CI complete (bloquant la-bas <=> bloquant ici). Observe par `ci_local.etage0` (executeur simule), jamais le source.
"""
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import ci_local as cl  # noqa: E402

NODEIDS = ["tests/nr/test_a_nr.py::test_un", "tests/nr/test_a_nr.py::TestC::test_deux[p1]"]


def _wt(tmp_path, registre=NODEIDS):
    wt = tmp_path / "wt"
    for _l, argv, _b in cl.VERIFICATEURS_ETAGE0:
        (wt / argv[0]).parent.mkdir(parents=True, exist_ok=True)
        (wt / argv[0]).write_text("", encoding="utf-8")
    (wt / "tests" / "nr").mkdir(parents=True, exist_ok=True)
    if registre is not None:
        (wt / cl.REGISTRE_CLIQUETS).write_text(json.dumps({"nodeids": registre}), encoding="utf-8")
    (wt / "tests" / "nr" / "test_modifie_nr.py").write_text("", encoding="utf-8")
    return wt


def _executeur(rc_verif=None, joues=None, diff="tests/nr/test_modifie_nr.py\n", lent=None, appels=None):
    """rc_verif : {script: rc} ; joues : resume -rA des cliquets ; lent : script qui depasse son delai."""
    rc_verif = rc_verif or {}
    joues = "\n".join("PASSED %s" % n for n in NODEIDS) if joues is None else joues

    def run(argv, **k):
        if appels is not None:
            appels.append(list(argv))
        if argv[0] == "git":
            return types.SimpleNamespace(returncode=0, stdout=diff, stderr="")
        script = argv[1]
        if lent and script == lent:
            raise subprocess.TimeoutExpired(argv, k.get("timeout"))
        if script == "-m":   # pytest
            if "-rA" in argv:
                return types.SimpleNamespace(returncode=0 if joues.count("PASSED") == len(NODEIDS) else 1,
                                             stdout=joues, stderr="")
            return types.SimpleNamespace(returncode=0, stdout="1 passed", stderr="")
        return types.SimpleNamespace(returncode=rc_verif.get(script, 0), stdout="", stderr="")
    return run


def _e0(tmp_path, wt, **kw):
    return cl.etage0(wt, "a" * 40, {}, tmp_path / "preuve", base="b" * 40, executer=_executeur(**kw))


def test_tout_vert_donne_pass_et_une_preuve_ecrite(tmp_path):
    r = _e0(tmp_path, _wt(tmp_path))
    assert r["verdict"] == "PASS", r
    assert json.loads((tmp_path / "preuve" / "etage0.json").read_text(encoding="utf-8"))["verdict"] == "PASS"


def test_un_verificateur_bloquant_rouge_donne_fail(tmp_path):
    r = _e0(tmp_path, _wt(tmp_path), rc_verif={"tools/forge_module_census.py": 1})
    assert r["verdict"] == "FAIL"


def test_un_verificateur_non_bloquant_rouge_ne_fait_pas_echouer(tmp_path):
    """Miroir de la CI complete : spec_extractor y est blocking=False -- l'etage 0 n'invente pas de rouge."""
    r = _e0(tmp_path, _wt(tmp_path), rc_verif={"tools/forge_spec_extractor.py": 1})
    assert r["verdict"] == "PASS"
    assert any(e["etat"] == "INFO_ROUGE" for e in r["etapes"])


def test_un_cliquet_inscrit_non_joue_donne_fail(tmp_path):
    r = _e0(tmp_path, _wt(tmp_path), joues="PASSED %s" % NODEIDS[0])
    assert r["verdict"] == "FAIL"
    reg = [e for e in r["etapes"] if e["etape"] == "registre : prevu = joue"][0]
    assert reg["non_joues"] == [NODEIDS[1]]


def test_un_cliquet_saute_n_est_pas_joue(tmp_path):
    r = _e0(tmp_path, _wt(tmp_path), joues="PASSED %s\nSKIPPED %s" % tuple(NODEIDS))
    assert r["verdict"] == "FAIL"


def test_registre_absent_donne_fail(tmp_path):
    assert _e0(tmp_path, _wt(tmp_path, registre=None))["verdict"] == "FAIL"


def test_un_delai_depasse_est_incomplete_jamais_pass(tmp_path):
    r = _e0(tmp_path, _wt(tmp_path), lent="tools/forge_module_census.py")
    assert r["verdict"] == "INCOMPLETE"


def test_sans_base_de_diff_l_etage_est_incomplete(tmp_path):
    r = cl.etage0(_wt(tmp_path), "a" * 40, {}, tmp_path / "preuve", base="", executer=_executeur())
    assert r["verdict"] == "INCOMPLETE"


def test_les_tests_du_diff_sont_joues(tmp_path):
    appels = []
    cl.etage0(_wt(tmp_path), "a" * 40, {}, tmp_path / "preuve", base="b" * 40, executer=_executeur(appels=appels))
    assert any("tests/nr/test_modifie_nr.py" in a for a in appels), appels


def test_resume_pytest_lu_au_nodeid_exact():
    passes, autres = cl._nodeids_joues("PASSED tests/nr/x.py::TestC::test_y[a-b]\nFAILED tests/nr/x.py::test_z - e")
    assert passes == {"tests/nr/x.py::TestC::test_y[a-b]"} and autres == {"tests/nr/x.py::test_z"}
    assert cl._nodeids_joues("1 passed in 0.1s") == (None, None), "aucun resume = illisible, jamais 0 rouge"

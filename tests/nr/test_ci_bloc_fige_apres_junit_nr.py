"""NR -- un bloc pytest fige apres avoir ecrit son JUnit complet est tue et juge sur son JUnit.

Mesure (pre-vol 4) : le pytest du bloc 2 a ecrit son JUnit complet (1 430 verts)
puis est reste vivant 33 min (CPU 0) dans la finalisation de l'interpreteur ;
ci_local l'attendait sans fin.

Ce NR verifie sur le chemin reel de ci_local :
1. Un sous-processus `sys.executable -c` qui ecrit un JUnit valide et complet
   (1 testcase vert, balise fermante) au chemin attendu puis dort 600 s est
   arrete en moins de 60 s lorsque le seuil (NOKIDO_CI_FIGE_APRES_JUNIT_S=3)
   est depasse. Le verdict est lu sur le JUnit (PASS / vert), la pile py-spy
   est tentee a cote du JUnit (ou dite ILLISIBLE sans bloquer), et la cause est
   dite : « pytest fige apres son bilan, juge sur JUnit, processus tue ».
2. Contre-epreuve : un JUnit ABSENT ou INCOMPLET (sans balise fermante) ne
   declenche JAMAIS le veilleur (un bloc encore au travail n'est pas fige).
"""
from __future__ import annotations

import pathlib
import sys
import time

import pytest

RACINE = pathlib.Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))

pytestmark = pytest.mark.timeout(120)

JUNIT_COMPLET_VERT = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<testsuites><testsuite name="pytest" errors="0" failures="0" skipped="0" tests="1" time="0.01">'
    '<testcase classname="tests.nr.test_exemple" name="test_vert" time="0.001"/>'
    "</testsuite></testsuites>\n"
)

JUNIT_INCOMPLET_SANS_FERMANTE = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<testsuites><testsuite name="pytest" errors="0" failures="0" skipped="0" tests="1" time="0.01">'
    '<testcase classname="tests.nr.test_exemple" name="test_vert" time="0.001"/>'
)


@pytest.fixture()
def ci():
    import ci_local
    return ci_local


def _script_ecrit_et_dort(chemin_xml: pathlib.Path, contenu: str, duree_s: int = 600) -> str:
    return (
        "import pathlib, time\n"
        f"p = pathlib.Path({str(chemin_xml)!r})\n"
        "p.parent.mkdir(parents=True, exist_ok=True)\n"
        f"p.write_text({contenu!r}, encoding='utf-8')\n"
        "print('bilan ecrit', flush=True)\n"
        f"time.sleep({int(duree_s)})\n"
    )


@pytest.mark.timeout(120)
def test_detection_junit_complet_rejette_absent_ou_partiel(ci, tmp_path):
    """Un JUnit absent, vide ou tronque sans balise fermante n'est jamais dit complet."""
    absent = tmp_path / "absent.xml"
    assert ci._junit_complet(absent) is False

    vide = tmp_path / "vide.xml"
    vide.write_text("", encoding="utf-8")
    assert ci._junit_complet(vide) is False

    partiel = tmp_path / "partiel.xml"
    partiel.write_text(JUNIT_INCOMPLET_SANS_FERMANTE, encoding="utf-8")
    assert ci._junit_complet(partiel) is False

    complet = tmp_path / "complet.xml"
    complet.write_text(JUNIT_COMPLET_VERT, encoding="utf-8")
    assert ci._junit_complet(complet) is True


@pytest.mark.timeout(120)
def test_bloc_fige_apres_junit_complet_est_tue_et_juge_vert(ci, tmp_path, monkeypatch, capsys):
    """Chemin reel _lancer_blocs_suite_pure + _run : JUnit complet puis sleep(600) -> tue en < 60 s, PASS."""
    monkeypatch.setenv("NOKIDO_CI_FIGE_APRES_JUNIT_S", "3")
    artefacts = tmp_path / "artefacts"
    artefacts.mkdir()
    btmp = tmp_path / "btmp"
    xml_attendu = artefacts / "pytest_pur_junit_bloc_1.xml"
    code = _script_ecrit_et_dort(xml_attendu, JUNIT_COMPLET_VERT, duree_s=600)

    def _run_bloc_reel(nom, _cmd, blocking=True, env=None, cwd=None, veilleur=None, **kw):
        res = ci._run(
            nom,
            [sys.executable, "-c", code],
            blocking=blocking,
            env=env,
            cwd=cwd,
            veilleur=veilleur,
            veille_periode_s=0.3,
            timeout_s=60,
            **kw,
        )
        _run_bloc_reel.dernier = dict(ci._run.__dict__.get("dernier") or {})
        return res

    _run_bloc_reel.dernier = {}

    t0 = time.time()
    res = ci._lancer_blocs_suite_pure(
        tmp_path,
        [["tests/nr/test_factice_nr.py"]],
        artefacts,
        btmp,
        [],
        {},
        nom="pytest (suite pure)",
        timeout=None,
        run=_run_bloc_reel,
    )
    dt = time.time() - t0
    sortie = capsys.readouterr().out

    assert dt < 60, f"le bloc fige n'a pas ete arrete a temps ({dt:.1f} s)"
    assert res["verdict"] is True, res
    assert res["blocs"]["bloc 1/1"] == "PASS", res
    assert res["bilans"]["bloc 1/1"] is not None
    assert res["bilans"]["bloc 1/1"]["tests"] == 1
    assert res["bilans"]["bloc 1/1"]["problemes"] == 0
    assert "pytest fige apres son bilan, juge sur JUnit, processus tue" in sortie, sortie
    trace_pyspy = artefacts / "pytest_pur_junit_bloc_1_pyspy.txt"
    assert trace_pyspy.exists(), "la capture py-spy (ou mention ILLISIBLE) doit etre ecrite a cote du JUnit"


@pytest.mark.timeout(120)
def test_run_direct_fige_apres_junit_complet_arrete_et_juge_sur_junit(ci, tmp_path, capsys):
    """Chemin _run avec veilleur de bloc JUnit (seuil=2 s en parametre) : arrete en < 60 s et juge vert."""
    xml = tmp_path / "pytest_pur_junit_bloc_1.xml"
    code = _script_ecrit_et_dort(xml, JUNIT_COMPLET_VERT, duree_s=600)
    veilleur = ci._veilleur_bloc_junit(xml, seuil_s=2)

    t0 = time.time()
    _nom, ok = ci._run(
        "pytest (suite pure) [bloc 1/1]",
        [sys.executable, "-c", code],
        blocking=True,
        veilleur=veilleur,
        veille_periode_s=0.3,
        timeout_s=60,
    )
    dt = time.time() - t0
    sortie = capsys.readouterr().out
    der = ci._run.__dict__.get("dernier") or {}
    bilan = ci._lire_junit(xml)
    verdict = ci.verdict_bloc(der.get("rc"), der.get("sortie"), bilan)

    assert dt < 60, f"processus non tue a temps ({dt:.1f} s)"
    assert ok is True
    assert verdict == "PASS"
    assert "pytest fige apres son bilan, juge sur JUnit, processus tue" in sortie, sortie


@pytest.mark.timeout(120)
def test_contre_epreuve_junit_absent_ne_declenche_jamais_le_veilleur(ci, tmp_path, capsys):
    """Contre-epreuve : tant que le JUnit est absent, le veilleur ne tue JAMAIS le bloc."""
    xml = tmp_path / "pytest_pur_junit_bloc_absent.xml"
    veilleur = ci._veilleur_bloc_junit(xml, seuil_s=1)

    _nom, _ok = ci._run(
        "pytest (suite pure) [bloc absent]",
        [sys.executable, "-c", "import time\ntime.sleep(600)\n"],
        blocking=True,
        veilleur=veilleur,
        veille_periode_s=0.2,
        timeout_s=3,
    )
    sortie = capsys.readouterr().out
    der = ci._run.__dict__.get("dernier") or {}
    bilan = ci._lire_junit(xml) if xml.exists() else None
    verdict = ci.verdict_bloc(der.get("rc"), der.get("sortie"), bilan)

    assert "pytest fige apres son bilan, juge sur JUnit, processus tue" not in sortie, sortie
    assert not der.get("suite_figee"), der
    assert verdict != "PASS"


@pytest.mark.timeout(120)
def test_contre_epreuve_junit_incomplet_ne_declenche_jamais_le_veilleur(ci, tmp_path, capsys):
    """Contre-epreuve : un JUnit partiel (sans balise fermante) ne declenche JAMAIS le veilleur."""
    xml = tmp_path / "pytest_pur_junit_bloc_incomplet.xml"
    code = _script_ecrit_et_dort(xml, JUNIT_INCOMPLET_SANS_FERMANTE, duree_s=600)
    veilleur = ci._veilleur_bloc_junit(xml, seuil_s=1)

    _nom, _ok = ci._run(
        "pytest (suite pure) [bloc incomplet]",
        [sys.executable, "-c", code],
        blocking=True,
        veilleur=veilleur,
        veille_periode_s=0.2,
        timeout_s=3,
    )
    sortie = capsys.readouterr().out
    der = ci._run.__dict__.get("dernier") or {}
    bilan = ci._lire_junit(xml) if xml.exists() else None
    verdict = ci.verdict_bloc(der.get("rc"), der.get("sortie"), bilan)

    assert "pytest fige apres son bilan, juge sur JUnit, processus tue" not in sortie, sortie
    assert not der.get("suite_figee"), der
    assert verdict != "PASS"

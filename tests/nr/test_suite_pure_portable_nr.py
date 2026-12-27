# -*- coding: utf-8 -*-
"""NR : suite pure PORTABLE sur runner GitHub heberge -- second observateur de la CI de reference.

P1 p1_suite_pure_runners_github_publics_2026-10-14 (GO owner 14/10, apres la release 0.20.11) : la
suite pure de tools/ci_local.py saturait le disque du poste owner. Le lanceur rejoue la MEME liste
(lue par AST, jamais recopiee), ecarte ET NOMME les tests qui supposent le poste, et une suite
incomplete n'est jamais verte. Le workflow tourne en OBSERVATION, sans secret, actions epinglees.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
OUTIL = ROOT / "tools" / "forge_suite_pure_portable.py"
WF = ROOT / ".github" / "workflows" / "suite-pure.yml"


def _module():
    assert OUTIL.is_file(), "outil absent : %s" % OUTIL
    spec = importlib.util.spec_from_file_location("forge_suite_pure_portable", OUTIL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_lit_la_meme_liste_que_ci_local():
    pure, isoles = _module().lire_listes()
    assert isinstance(pure, list) and len(pure) > 500, len(pure)
    assert "tests/nr/test_suite_pure_portable_nr.py" in pure
    assert isoles and all(isinstance(t, str) and t.startswith("tests/") for t in isoles), isoles[:3]


def test_liste_illisible_refusee(tmp_path):
    faux = tmp_path / "ci_local.py"
    faux.write_text("PURE_TESTS = autre()\n", encoding="utf-8")
    with pytest.raises((SystemExit, ValueError)):
        _module().lire_listes(faux)


def test_ecart_poste_sans_raison_refuse_avec_raison_garde(tmp_path):
    m = _module()
    f = tmp_path / "poste.txt"
    f.write_text("tests/nr/test_x_nr.py\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        m.lire_poste_requis(f)
    f.write_text("# commentaire\n\ntests/nr/test_y_nr.py  # lit %NOKIDO_DATA%\n", encoding="utf-8")
    assert m.lire_poste_requis(f) == {"tests/nr/test_y_nr.py": "lit V:"}
    assert m.lire_poste_requis(tmp_path / "absent.txt") == {}


def test_junit_totalise_et_illisible_vaut_none(tmp_path):
    m = _module()
    j = tmp_path / "j.xml"
    j.write_text('<testsuites><testsuite tests="3" failures="1" errors="0" skipped="1"/>'
                 '<testsuite tests="2" failures="0" errors="1" skipped="0"/></testsuites>', encoding="utf-8")
    assert m.lire_junit(j) == {"tests": 5, "failures": 1, "errors": 1, "skipped": 1}
    (tmp_path / "k.xml").write_text("<pas fini", encoding="utf-8")
    assert m.lire_junit(tmp_path / "k.xml") is None
    assert m.lire_junit(tmp_path / "absent.xml") is None


def _faux_lancer(m, monkeypatch, bloquants):
    """Un test bloquant tue pytest AVANT le JUnit (--timeout, methode thread) : aucun fichier ecrit."""
    appels = []

    def lancer(tests, junit, base, timeout_s):
        appels.append(list(tests))
        if bloquants & set(tests):
            return 1
        junit.write_text('<testsuite tests="%d" failures="0" errors="0" skipped="0"/>' % len(tests), encoding="utf-8")
        return 0

    monkeypatch.setattr(m, "lancer", lancer)
    return appels


def test_un_test_bloque_ne_cache_plus_les_suivants(tmp_path, monkeypatch):
    """23/12, run public 51357118044 : un Timeout tuait le bloc principal entier, 320 tests executes au total."""
    m = _module()
    appels = _faux_lancer(m, monkeypatch, {"t3"})
    blocs = m.jouer_principal(["t%d" % i for i in range(6)], tmp_path, 30, taille=2)
    assert appels == [["t0", "t1"], ["t2", "t3"], ["t2"], ["t3"], ["t4", "t5"]]
    sans_preuve = [k for k, v in blocs.items() if v["junit"] is None]
    assert sans_preuve == ["principal 2/3", "t3"], "le lot mort ET le coupable restent dits, jamais blanchis"
    assert sum((v["junit"] or {}).get("tests", 0) for v in blocs.values()) == 5


def test_lot_mort_reste_rouge_meme_si_chaque_fichier_passe_seul(tmp_path, monkeypatch):
    m = _module()
    morts = iter([True])

    def lancer(tests, junit, base, timeout_s):
        if next(morts, False):
            return 1
        junit.write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"/>', encoding="utf-8")
        return 0

    monkeypatch.setattr(m, "lancer", lancer)
    blocs = m.jouer_principal(["a", "b"], tmp_path, 30, taille=2)
    assert [k for k, v in blocs.items() if v["junit"] is None] == ["principal 1/1"]


def test_junit_perime_ne_prouve_rien(tmp_path, monkeypatch):
    m = _module()
    _faux_lancer(m, monkeypatch, set())
    m.jouer_principal(["a"], tmp_path, 30, taille=2)
    _faux_lancer(m, monkeypatch, {"a"})
    assert all(v["junit"] is None for v in m.jouer_principal(["a"], tmp_path, 30, taille=2).values())


def _depot_factice(tmp_path, monkeypatch, liste, public=True):
    m = _module()
    t = tmp_path / "tests" / "nr"
    t.mkdir(parents=True)
    (t / "test_f_nr.py").write_text("def test_casse():\n    assert False\n\ndef test_bon():\n    pass\n\n"
                                    "def test_bon_aussi():\n    pass\n", encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")     # racine pytest = ce depot factice
    (tmp_path / "ecarts.txt").write_text(liste, encoding="utf-8")
    if public:
        (t / "_retraits_publication.txt").write_text("", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "ECARTS_PUBLICS", tmp_path / "ecarts.txt")
    monkeypatch.setattr(m, "RETRAITS_PUBLICATION", t / "_retraits_publication.txt")
    return m


def test_ecart_public_nomme_ecarte_ce_test_et_lui_seul(tmp_path, monkeypatch):
    """Decision owner 23/12 : un test incompatible avec la copie publique est ecarte par son NOM, avec sa raison."""
    m = _depot_factice(tmp_path, monkeypatch, "tests/nr/test_f_nr.py::test_casse  # donnee anonymisee\n")
    assert m.ecarts_publics() == {"tests/nr/test_f_nr.py::test_casse": "donnee anonymisee"}
    j = tmp_path / "j.xml"
    assert m.lancer(["tests/nr/test_f_nr.py"], j, tmp_path / "bt", 30) == 0
    assert m.lire_junit(j) == {"tests": 2, "failures": 0, "errors": 0, "skipped": 0}


def test_chaque_lot_declare_son_basetemp_a_ses_tests(tmp_path, monkeypatch):
    """CI-PROOF-BASETEMP : sans la declaration, ci_local refuse d'ecrire la preuve hors du dossier temporaire
    (16 echecs vus seulement sur le runner public, dont le depot est sur un autre disque que TEMP)."""
    monkeypatch.delenv("NOKIDO_PYTEST_BASETEMP", raising=False)
    m = _depot_factice(tmp_path, monkeypatch, "")
    (tmp_path / "tests" / "nr" / "test_g_nr.py").write_text(
        "import os\nfrom pathlib import Path\n\ndef test_declare(tmp_path):\n"
        "    assert Path(os.environ['NOKIDO_PYTEST_BASETEMP']).resolve() in tmp_path.resolve().parents\n", encoding="utf-8")
    assert m.lancer(["tests/nr/test_g_nr.py"], tmp_path / "j.xml", tmp_path / "bt", 30) == 0


@pytest.mark.parametrize("coupe", [True, False])
def test_le_lot_garde_sa_borne_avec_ou_sans_chargement_auto(tmp_path, monkeypatch, coupe):
    """24/12 : la CI de reference coupe le chargement auto des extensions ; pytest refusait `--timeout` (rc=4)."""
    monkeypatch.delenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", raising=False)
    if coupe:
        monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    m = _depot_factice(tmp_path, monkeypatch, "")
    (tmp_path / "tests" / "nr" / "test_h_nr.py").write_text("def test_bon():\n    pass\n", encoding="utf-8")
    assert m.lancer(["tests/nr/test_h_nr.py"], tmp_path / "j.xml", tmp_path / "bt", 30) == 0


def test_ecart_public_sans_effet_dans_le_depot_prive(tmp_path, monkeypatch):
    m = _depot_factice(tmp_path, monkeypatch, "tests/nr/test_f_nr.py::test_casse  # raison\n", public=False)
    assert m.ecarts_publics() == {}
    assert m.lancer(["tests/nr/test_f_nr.py"], tmp_path / "j.xml", tmp_path / "bt", 30) == 1


@pytest.mark.parametrize("ligne, motif", [
    ("tests/nr/test_f_nr.py::test_casse", "SANS raison"),
    ("tests/nr/test_f_nr.py  # fichier entier", "fichier::test"),
    ("tests/nr/test_f_nr.py::test_disparu  # raison", "perime"),
    ("tests/nr/test_f_nr.py::test_bon  # raison", "test_bon_aussi"),   # --deselect filtre par PREFIXE
])
def test_ecart_public_douteux_refuse(tmp_path, monkeypatch, ligne, motif):
    m = _depot_factice(tmp_path, monkeypatch, ligne + "\n")
    with pytest.raises(SystemExit, match=motif):
        m.ecarts_publics()


def test_la_liste_des_ecarts_publics_du_depot_est_saine(monkeypatch):
    m = _module()
    monkeypatch.setattr(m, "RETRAITS_PUBLICATION", ROOT / "tools" / "ci_local.py")   # tout fichier present : actif
    assert isinstance(m.ecarts_publics(), dict)


def test_workflow_en_observation_sans_secret_et_epingle():
    assert WF.is_file(), "workflow absent : %s" % WF
    t = WF.read_text(encoding="utf-8")
    assert "tools/forge_suite_pure_portable.py" in t and "--observation" in t
    assert "contents: read" in t
    assert "secrets." not in t
    uses = re.findall(r"uses:\s*(\S+)", t)
    assert uses and all(re.search(r"@[0-9a-f]{40}$", u) for u in uses), uses


def test_embarque_dans_le_dist():
    # Charge par FICHIER : `import forge_dist_publish` ne passait que si un test precedent avait mis tools/ dans
    # sys.path (echec joue seul, mesure 18/10) -- un test ne depend pas de l'ordre de la suite.
    spec = importlib.util.spec_from_file_location("forge_dist_publish", ROOT / "tools" / "forge_dist_publish.py")
    D = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(D)
    assert ".github/workflows/suite-pure.yml" in D.WORKFLOWS_DIST

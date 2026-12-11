# -*- coding: utf-8 -*-
"""NR -- 24/11 un pointer_ref vers le TEST DE CRITERE (preexistant, a ne pas toucher) n'est pas un « artefact non
produit » quand un commit de la tache a modifie un chemin du CONTRAT.

Paye le 24/11 : lots A et C2 du chantier metriques livres, verifies et integres (73404e188, eb6ef2d1c), mais juges
`failed` (« [ARTEFACT NON PRODUIT] tests/nr/test_couverture_metriques_nr.py existait deja ») -- la consigne demandait
de pointer le test d'arret, que l'agent ne doit justement pas modifier. Les faux echecs ont ouvert le coupe-circuit
de deux executeurs gratuits (OPENCODE_GLM, OPENCODE_DEFAUT2). La garde R3 (revue Codex 17/10 : pointer un fichier
preexistant SANS commit ne doit pas passer) reste entiere :
(a) commit sur un chemin du contrat + pointer_ref = test inchange -> accepte ;
(b) meme cas SANS contrat -> refuse (comportement anterieur) ;
(c) contrat mais AUCUN commit -> refuse ;
(d) commit hors contrat seulement -> refuse.
"""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
TEST_CRITERE = "tests/nr/test_critere_nr.py"
CIBLE = "app/forge_cible.py"


def _module():
    spec = importlib.util.spec_from_file_location("juge_test_critere_nr", RACINE / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _git(wd, *a):
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", str(wd), *a], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout.strip()


@pytest.fixture()
def depot(tmp_path):
    wd = tmp_path / "wt"
    (wd / "tests" / "nr").mkdir(parents=True)
    (wd / "app").mkdir()
    (wd / TEST_CRITERE).write_text("def test_x():\n    assert True\n", encoding="utf-8")
    (wd / CIBLE).write_text("A = 1\n", encoding="utf-8")
    (wd / "autre.txt").write_text("x\n", encoding="utf-8")
    _git(wd, "init", "-q")
    _git(wd, "-c", "user.email=nr@nokido.local", "-c", "user.name=nr", "add", "-A")
    _git(wd, "-c", "user.email=nr@nokido.local", "-c", "user.name=nr", "commit", "-q", "-m", "base")
    return wd, _git(wd, "rev-parse", "HEAD")


def _commit(wd, chemin, texte):
    (wd / chemin).write_text(texte, encoding="utf-8")
    _git(wd, "-c", "user.email=nr@nokido.local", "-c", "user.name=nr", "commit", "-q", "-am", "tache")


def _reponse():
    return "fait.\n" + json.dumps({"intent": "OK_DONE", "pointer_ref": TEST_CRITERE})


def test_commit_sur_contrat_pointeur_test_critere_accepte(depot):
    wd, h_av = depot
    _commit(wd, CIBLE, "A = 2\n")
    m = _module()
    assert m._artefact_non_produit(_reponse(), str(wd), (h_av, None), [CIBLE]) is None


def test_sans_contrat_refus_inchange(depot):
    wd, h_av = depot
    _commit(wd, CIBLE, "A = 2\n")
    m = _module()
    motif = m._artefact_non_produit(_reponse(), str(wd), (h_av, None))
    assert motif and "ARTEFACT NON PRODUIT" in motif


def test_contrat_sans_commit_refus(depot):
    wd, h_av = depot
    m = _module()
    motif = m._artefact_non_produit(_reponse(), str(wd), (h_av, None), [CIBLE])
    assert motif and "ARTEFACT NON PRODUIT" in motif


def test_commit_hors_contrat_refus(depot):
    wd, h_av = depot
    _commit(wd, "autre.txt", "y\n")
    m = _module()
    motif = m._artefact_non_produit(_reponse(), str(wd), (h_av, None), [CIBLE])
    assert motif and "ARTEFACT NON PRODUIT" in motif

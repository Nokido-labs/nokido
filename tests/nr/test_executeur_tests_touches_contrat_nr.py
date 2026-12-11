"""NR -- garde [TESTS TOUCHES] : un test existant nomme par le contrat de livrable peut etre modifie.

Cas 20/11 (job_e7ed548b) : contrat commit sur tests/nr/test_executeur_pouls_boucle_refile_nr.py, consigne = corriger
l'isolation de CE banc ; livraison correcte, statut failed a tort. Restent des echecs : test supprime, nombre d'assert
en baisse (au contrat comme hors contrat). 21/11 (job_d8cbe626, forge_task_executor l.~5361) : un test HORS contrat
ADAPTE sans baisse d'assert est accepte ; seul son affaiblissement est refuse (NR recale le 28/11).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_task_executor as m  # noqa: E402

CIBLE = "tests/nr/test_cible.py"
AUTRE = "tests/nr/test_autre.py"
DEUX = "def test_a():\n    assert 1 == 1\n    assert 2 == 2\n"


def _git(wd, *a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(wd), *a],
                   check=True, capture_output=True)


def _depot(tmp_path):
    (tmp_path / "tests" / "nr").mkdir(parents=True)
    _git(tmp_path, "init", "-q")
    for p in (CIBLE, AUTRE):
        (tmp_path / p).write_text(DEUX, encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "base")
    return str(tmp_path), m._etat_git(str(tmp_path))


def _livrer(wd, ecrire, supprimer=()):
    for p, txt in ecrire.items():
        (Path(wd) / p).write_text(txt, encoding="utf-8")
    for p in supprimer:
        (Path(wd) / p).unlink()
    _git(wd, "add", "-A")
    _git(wd, "commit", "-qm", "livraison")


def _juger(wd, avant):
    desc = "corriger l'isolation\n[LIVRABLE_CONTRAT] " + json.dumps(
        {"livrable": {"type": "commit", "chemins": [CIBLE]}})
    detail = '{"intent":"OK_DONE","pointer_ref":"%s","commit_message":"fix(x): y"}' % CIBLE
    return m._juger_livraison(True, detail, wd, avant, autorises=[], desc=desc)


def test_modifie_au_contrat_pas_failed(tmp_path):
    wd, avant = _depot(tmp_path)
    _livrer(wd, {CIBLE: DEUX + "    assert 3 == 3\n"})
    ok, effet, _ = _juger(wd, avant)
    assert "[TESTS TOUCHES]" not in effet
    assert "TESTS_TOUCHES_AU_CONTRAT" in effet
    assert ok


def test_modifie_hors_contrat_affaibli_failed(tmp_path):
    wd, avant = _depot(tmp_path)
    _livrer(wd, {CIBLE: DEUX + "    assert 3 == 3\n", AUTRE: "def test_a():\n    assert 1 == 1\n"})
    ok, effet, _ = _juger(wd, avant)
    assert not ok and "[TESTS TOUCHES]" in effet and "assert 2 -> 1" in effet


def test_adapte_hors_contrat_sans_baisse_accepte(tmp_path):
    wd, avant = _depot(tmp_path)
    _livrer(wd, {CIBLE: DEUX + "    assert 3 == 3\n", AUTRE: DEUX + "    assert 3 == 3\n"})
    ok, effet, _ = _juger(wd, avant)
    assert "[TESTS TOUCHES]" not in effet and ok


def test_supprime_failed(tmp_path):
    wd, avant = _depot(tmp_path)
    _livrer(wd, {CIBLE: DEUX + "    assert 3 == 3\n"}, supprimer=(AUTRE,))
    ok, effet, _ = _juger(wd, avant)
    assert not ok and "[TESTS TOUCHES]" in effet


def test_assertions_en_baisse_au_contrat_failed(tmp_path):
    wd, avant = _depot(tmp_path)
    _livrer(wd, {CIBLE: "def test_a():\n    assert 1 == 1\n"})
    ok, effet, _ = _juger(wd, avant)
    assert not ok and "[TESTS TOUCHES]" in effet

"""NR 10/12 : le pytest imbrique du rejeu RED reste dans son worktree jetable.

Rejeu certifiant 19bce8d41 (3 shards) : `_rejouer_tests_sur_commit` lancait pytest sans borne ; il remontait au-dessus du
worktree jetable (tmp du compte, dans le depot) chercher ini/conftest/rootdir pendant que les shards voisins modifiaient
cette arborescence -> FileNotFoundError en collecte, rc=2, preuve RED INDETERMINEE. Ici le parent du worktree est PIEGE :
un pytest.ini a addopts invalide et un conftest.py qui leve. Confine, le rejeu n'en voit rien.
"""
import subprocess
import tempfile

import pytest

try:
    from nokido_agent.tools import forge_task_executor as T
except ImportError:  # pragma: no cover - checkout sans le pont nokido_agent
    from tools import forge_task_executor as T


def _git(depot, *args):
    return subprocess.run(["git", "-c", "safe.directory=*", "-c", "user.name=nr", "-c", "user.email=nr@nr",
                           "-C", str(depot), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True)


@pytest.fixture()
def depot_et_piege(tmp_path, monkeypatch):
    depot = tmp_path / "depot"
    depot.mkdir()
    _git(depot, "init", "-q")
    (depot / "test_x.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    _git(depot, "add", "test_x.py")
    _git(depot, "commit", "-q", "-m", "x")
    sha = _git(depot, "rev-parse", "HEAD").stdout.strip()
    piege = tmp_path / "piege"
    piege.mkdir()
    (piege / "pytest.ini").write_text("[pytest]\naddopts = --option-qui-n-existe-pas\n", encoding="utf-8")
    (piege / "conftest.py").write_text("raise RuntimeError('conftest parent lu : rejeu non confine')\n",
                                       encoding="utf-8")
    monkeypatch.setattr(tempfile, "tempdir", str(piege))
    return depot, sha


def test_le_rejeu_ignore_ini_et_conftest_du_parent(depot_et_piege):
    depot, sha = depot_et_piege
    etat, extrait = T._rejouer_tests_sur_commit(str(depot), sha, ["test_x.py"])
    assert etat == "VERT", extrait


def test_un_vrai_rouge_reste_rouge_une_fois_confine(tmp_path, depot_et_piege):
    depot, _sha = depot_et_piege
    (depot / "test_x.py").write_text("def test_x():\n    assert False\n", encoding="utf-8")
    _git(depot, "commit", "-q", "-am", "rouge")
    sha = _git(depot, "rev-parse", "HEAD").stdout.strip()
    etat, extrait = T._rejouer_tests_sur_commit(str(depot), sha, ["test_x.py"])
    assert etat == "ROUGE", extrait

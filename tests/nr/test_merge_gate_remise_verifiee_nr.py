"""NR -- forge_merge_gate._remettre_alpha CONSTATE son effet (mesure 18/12, integration du lot A).

Un index.lock concurrent a fait echouer la remise en etat en silence : la decision disait « arbre remis a l'etat
d'alpha » alors que les 3 fichiers restaient indexes. La remise retente sur verrou, puis rend les fichiers restes
modifies (liste vide = remise constatee).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import tools.forge_merge_gate as mg


def _g(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=root, capture_output=True, text=True,
                          errors="replace", check=True).stdout


@pytest.fixture()
def depot(tmp_path: Path) -> Path:
    _g(tmp_path, "init", "-q")
    _g(tmp_path, "config", "user.email", "nr@example.invalid")
    _g(tmp_path, "config", "user.name", "nr")
    (tmp_path / "a.txt").write_text("alpha\n", encoding="utf-8")
    _g(tmp_path, "add", "a.txt")
    _g(tmp_path, "commit", "-q", "-m", "init")
    # extraction simulee : a.txt modifie et indexe, b.txt neuf et indexe
    (tmp_path / "a.txt").write_text("livraison\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("neuf\n", encoding="utf-8")
    _g(tmp_path, "add", "a.txt", "b.txt")
    return tmp_path


def test_remise_constatee_rend_liste_vide(depot: Path):
    residus = mg._remettre_alpha(["a.txt", "b.txt"], depot)
    assert residus == []
    assert (depot / "a.txt").read_text(encoding="utf-8") == "alpha\n"
    assert not (depot / "b.txt").exists()
    assert _g(depot, "status", "--porcelain") == ""


def test_index_lock_persistant_remise_dite_incomplete(depot: Path, monkeypatch):
    monkeypatch.setattr(mg.time, "sleep", lambda s: None)
    (depot / ".git" / "index.lock").write_text("", encoding="utf-8")
    residus = mg._remettre_alpha(["a.txt", "b.txt"], depot)
    assert sorted(residus) == ["a.txt", "b.txt"], residus


def test_index_lock_leve_pendant_les_essais_remise_aboutit(depot: Path, monkeypatch):
    verrou = depot / ".git" / "index.lock"
    verrou.write_text("", encoding="utf-8")
    monkeypatch.setattr(mg.time, "sleep", lambda s: verrou.unlink(missing_ok=True))
    assert mg._remettre_alpha(["a.txt", "b.txt"], depot) == []
    assert _g(depot, "status", "--porcelain") == ""


def test_suffixe_decision_dit_le_reel():
    assert mg._suffixe_remise([]) == "arbre remis a l'etat d'alpha"
    s = mg._suffixe_remise(["app/x.py"])
    assert "REMISE INCOMPLETE" in s and "app/x.py" in s

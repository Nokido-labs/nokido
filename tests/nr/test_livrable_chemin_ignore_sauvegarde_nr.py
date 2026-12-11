"""NR -- un livrable sous un chemin IGNORE par git n'est plus perdu (job_98fc7339, 24/11).

(a) fichier ignore cree -> nomme dans l'effet observe ; (b) avant retrait du worktree -> copie dans la sauvegarde
existante ; (c) cache __pycache__ ignore -> NON sauvegarde.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


def _git(d, *a):
    subprocess.run(["git", "-C", str(d), "-c", "user.email=a@b.c", "-c", "user.name=t", *a],
                   check=True, capture_output=True)


def _depot(tmp_path):
    d = tmp_path / "wt"
    d.mkdir()
    _git(d, "init", "-q")
    (d / ".gitignore").write_text("sandbox/workspace/\n__pycache__/\n", encoding="utf-8")
    (d / "a.txt").write_text("a\n", encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", "init")
    return d


def _produire(d):
    (d / "sandbox" / "workspace").mkdir(parents=True)
    (d / "sandbox" / "workspace" / "livrable.md").write_text("travail\n", encoding="utf-8")
    (d / "__pycache__").mkdir()
    (d / "__pycache__" / "x.pyc").write_bytes(b"\0")


def test_a_fichier_ignore_nomme_dans_effet(tmp_path):
    d = _depot(tmp_path)
    avant = T._etat_git(str(d))
    _produire(d)
    effet = T._effet_observe(str(d), avant)
    assert "fichiers ignores : 1" in effet and "sandbox/workspace/livrable.md" in effet
    assert "__pycache__" not in effet
    assert T._rien_produit(effet, "texte") is None


def test_contrat_mixte_commit_plus_livrable_ignore(tmp_path):
    """29/11 (R4b job_06a1ee66 failed a tort) : contrat commit = code suivi + compte rendu sous chemin ignore.
    Le chemin ignore n'etait admis que si 0 commit ; avec un commit il tombait en « absent de l'arbre »."""
    d = _depot(tmp_path)
    avant = T._etat_git(str(d))
    _produire(d)
    (d / "code.py").write_text("x = 1\n", encoding="utf-8")
    _git(d, "add", "code.py")
    _git(d, "commit", "-q", "-m", "feat: code")
    effet = T._effet_observe(str(d), avant)
    assert "commits produits : 1" in effet and "sandbox/workspace/livrable.md" in effet
    contrat = {"type": "commit", "chemins": ["code.py", "sandbox/workspace/livrable.md"]}
    assert T._verdict_contrat(contrat, "compte rendu du travail", str(d), effet) is None
    # un chemin ni committe ni ignore-produit reste rejete
    contrat_faux = {"type": "commit", "chemins": ["code.py", "absent.md"]}
    assert "absent de l'arbre" in (T._verdict_contrat(contrat_faux, "compte rendu du travail", str(d), effet) or "")


def test_b_et_c_sauvegarde_avant_retrait_sans_cache(tmp_path, monkeypatch):
    d = _depot(tmp_path)
    ouverture = T._chemins_ignores(str(d))
    _produire(d)
    monkeypatch.setattr(T, "_SAUVEGARDES", tmp_path / "sauv")
    note = T._sauver_ignores_avant_retrait(d, "job_x", "AGY", ouverture)
    dest = tmp_path / "sauv" / "AGY" / "job_x"
    assert (dest / "sandbox" / "workspace" / "livrable.md").is_file(), note
    assert not (dest / "__pycache__").exists()
    assert json.loads((dest / "manifeste.json").read_text(encoding="utf-8"))["fichiers"] == [
        "sandbox/workspace/livrable.md"]

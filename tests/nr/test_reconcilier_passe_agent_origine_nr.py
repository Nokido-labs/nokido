"""NR (18/11) : reconcilier / reconcilier_sauvegarde transmettent l'agent d'origine du lot a _achever.

Defaut mesure sur d15da167d (tache AGY 4024ea17) : _achever lit origine["agent"], mais ses deux appelants
passaient {"sha": ...} / {"sauvegarde": ...} -- le message de commit disait « INCONNU » pour un agent CONNU
(fausse incertitude). Un agent absent ou « ? » (defaut CLI) reste INCONNU : on ne fabrique pas d'identite.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import forge_merge_gate as mg  # noqa: E402


def _git(repo, *a):
    return subprocess.run(["git", "-c", "safe.directory=*", *a], cwd=str(repo), check=True,
                          capture_output=True, text=True, errors="replace").stdout.strip()


def _repo_avec_livraison(repo: Path) -> str:
    _git(repo, "init", "-q", "-b", "alpha")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "Tester")
    (repo / "a.txt").write_text("v1\n", encoding="utf-8")
    _git(repo, "add", "a.txt")
    _git(repo, "commit", "-q", "-m", "init")
    _git(repo, "checkout", "-q", "-b", "tache/x")
    (repo / "a.txt").write_text("v2\n", encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "livraison")
    sha = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "alpha")
    return sha


def _espion(monkeypatch):
    vu = {}

    def _faux_achever(r, plan, root, tests, message, origine=None):
        vu["origine"] = origine
        return r

    monkeypatch.setattr(mg, "_achever", _faux_achever)
    monkeypatch.setattr(mg, "_garde_critique_integration", lambda *a, **k: [])
    return vu


def test_reconcilier_transmet_agent_origine(monkeypatch, tmp_path):
    sha = _repo_avec_livraison(tmp_path)
    vu = _espion(monkeypatch)
    mg.reconcilier(sha, ["a.txt"], apply=True, agent="ANTIGRAVITY", root=tmp_path)
    assert vu["origine"]["agent"] == "ANTIGRAVITY"
    assert vu["origine"]["sha"] == sha


def test_reconcilier_agent_par_defaut_reste_inconnu(monkeypatch, tmp_path):
    sha = _repo_avec_livraison(tmp_path)
    vu = _espion(monkeypatch)
    mg.reconcilier(sha, ["a.txt"], apply=True, root=tmp_path)  # agent="?" par defaut
    assert not vu["origine"].get("agent")


def test_reconcilier_sauvegarde_transmet_agent_origine(monkeypatch, tmp_path):
    _repo_avec_livraison(tmp_path)
    d = tmp_path / "sauv"
    d.mkdir()
    (d / "a.txt").write_text("v3\n", encoding="utf-8")
    (d / "manifeste.json").write_text(json.dumps({"tache": "t1", "fichiers": ["a.txt"]}), encoding="utf-8")
    vu = _espion(monkeypatch)
    mg.reconcilier_sauvegarde(d, ["a.txt"], apply=True, agent="OPENCODE_GPTOSS", root=tmp_path)
    assert vu["origine"]["agent"] == "OPENCODE_GPTOSS"
    assert vu["origine"]["sauvegarde"] == "t1"

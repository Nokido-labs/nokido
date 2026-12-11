"""NR : `_delegate_to_agy` ne laisse JAMAIS agy:workdir LOCKED par nous apres sa sortie (fuite 15/11, job_eb13c12b)."""
import contextlib
import sqlite3
import subprocess
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as fte  # noqa: E402


class _LM:
    def __init__(self):
        self.tenus = set()
        self.dernier_refus = ""

    def acquerir(self, cle, owner, timeout=0.2):
        self.tenus.add(cle)
        return "jeton:" + cle

    def liberer(self, jeton):
        self.tenus.discard(jeton.split(":", 1)[1])


@pytest.fixture
def lm(monkeypatch, tmp_path):
    m = _LM()
    mod = types.ModuleType("nokido_agent.app.forge_lock_manager")
    mod.cle_workdir_agy = lambda wd: "agy:workdir"
    mod.get_lock_manager = lambda: m
    monkeypatch.setitem(sys.modules, "nokido_agent", types.ModuleType("nokido_agent"))
    monkeypatch.setitem(sys.modules, "nokido_agent.app", types.ModuleType("nokido_agent.app"))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_lock_manager", mod)
    monkeypatch.setattr(fte, "_bin_agy", lambda: sys.executable)
    monkeypatch.setattr(fte, "_workdir_agy", lambda: tmp_path)
    for n in ("_avec_carte_attention", "_absolutiser_chemins", "precharger_corps_consigne"):
        monkeypatch.setattr(fte, n, (lambda d, *a, **k: d))
    monkeypatch.setattr(fte, "servir_documents_cites", lambda d, **k: (d, None))
    monkeypatch.setattr(fte, "_chemins_hors_bac", lambda *a, **k: [])
    monkeypatch.setattr(fte, "_clore_delegation", lambda *a, **k: None)
    monkeypatch.setattr(fte, "_remettre_en_file", lambda *a, **k: None)
    monkeypatch.setattr(fte, "_etat_git", lambda *a, **k: "")
    monkeypatch.setattr(fte, "_chemins_status", lambda *a, **k: frozenset())
    monkeypatch.setattr(fte, "_battement_delegation", lambda *a, **k: contextlib.nullcontext())
    return m


def _tache():
    return {"id": "t1", "description": "taille: L faire", "agent": "ANTIGRAVITY"}


def _lancer():
    try:
        fte._delegate_to_agy(_tache(), "tok")
    except Exception:
        pass


def test_aucun_modele_servable(lm, monkeypatch):
    monkeypatch.setattr(fte, "_modele_agy", lambda d: None)
    monkeypatch.setattr(fte, "_db", lambda: sqlite3.connect(":memory:"))
    _lancer()
    assert not lm.tenus


def test_erreur_de_lancement(lm, monkeypatch):
    monkeypatch.setattr(fte, "_modele_agy", lambda d: "m")

    def boom(*a, **k):
        raise OSError("x")
    monkeypatch.setattr(subprocess, "run", boom)
    _lancer()
    assert not lm.tenus


def test_exception_avant_lancement(lm, monkeypatch):
    monkeypatch.setattr(fte, "_modele_agy", lambda d: "m")

    def boom(*a, **k):
        raise RuntimeError("git")
    monkeypatch.setattr(fte, "_etat_git", boom)
    _lancer()
    assert not lm.tenus

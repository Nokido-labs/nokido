"""NR 14/12 : rejoué sous le compte bac à sable, le post-commit a écrit « Fichiers modifiés: 0 / Aucun fichier
éligible » pour deux commits qui en modifiaient 1 et 3 (job_64389bb94070) : `get_changed_files` ignorait le code de
retour de `git diff-tree`. Un git qui échoue (sha inconnu, dépôt d'un autre compte) est ILLISIBLE, pas « rien » :
l'échec est désormais journalisé en erreur, avec le code et le message de git.
"""
from __future__ import annotations

import importlib
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

pc = importlib.import_module("forge_post_commit")


class _Rendu:
    def __init__(self, rc, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def _git(monkeypatch, rendu):
    # git simulé : le NR ne dépend ni du compte qui le lance ni de l'état du dépôt
    monkeypatch.setattr(pc.subprocess, "run", lambda *a, **k: rendu)


def test_git_en_echec_est_dit_pas_lu_comme_zero_fichier(monkeypatch, caplog):
    _git(monkeypatch, _Rendu(128, err="fatal: detected dubious ownership in repository"))
    with caplog.at_level(logging.ERROR, logger="post_commit"):
        fichiers = pc.get_changed_files("abc1234")
    assert fichiers == []
    msgs = [r.getMessage() for r in caplog.records if "ILLISIBLE" in r.getMessage()]
    assert msgs and "128" in msgs[0] and "dubious" in msgs[0], caplog.text


def test_git_qui_reussit_ne_journalise_aucune_erreur(monkeypatch, caplog):
    _git(monkeypatch, _Rendu(0, out="docs/inexistant_nr.md\n"))
    with caplog.at_level(logging.ERROR, logger="post_commit"):
        assert pc.get_changed_files("abc1234") == []
    assert not [r for r in caplog.records if "ILLISIBLE" in r.getMessage()], caplog.text

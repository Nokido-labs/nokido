# -*- coding: utf-8 -*-
"""NR -- le gate « transitoires » accepte le lock de build hashe (L4R-HERM-001, 17/12), refuse toujours un verrou
orphelin. Mesure : commit C10 bloque « requirements-build.lock (fichier transitoire, verrou orphelin) »."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_git_gate as gate  # noqa: E402


def test_lock_de_build_ajoute_n_est_pas_transitoire():
    assert gate._fichiers_transitoires(["requirements-build.lock"], []) == []


def test_verrou_orphelin_toujours_bloque():
    assert gate._fichiers_transitoires(["sandbox/foo.lock", "poetry.lock"], []) == ["sandbox/foo.lock", "poetry.lock"]


def test_lock_ci_reste_legitime():
    assert gate._fichiers_transitoires(["requirements-ci.lock"], []) == []

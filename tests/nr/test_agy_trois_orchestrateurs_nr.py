"""NR 16/12 (owner « sur neon, argon et carbon il doit repondre ») : AGY ne tombe pas hors Gemini tant qu'un des
trois orchestrateurs (Neon, Carbon, Argon) ou un Gemini 4 neon/carbon repond.

Avant : mode orchestrator = Neon seul puis la table (hydrogen) ; replis de table = Claude directement.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_palier_effort as fpe
import forge_task_executor as fte

NEON, CARBON, ARGON = ("gemini-pro-orchestrator-neon", "gemini-pro-orchestrator", "gemini-pro-orchestrator-argon")


def _resoudre(indispo: set, taille="M", mode=None):
    def _fake(modele, maintenant=None):
        return "quota_reached" if modele in indispo else None

    with patch.object(fte, "surface_est_indisponible", side_effect=_fake), \
         patch.object(fte, "_modele_hors_quota", return_value=None):
        return fpe.resoudre("agy", taille, census={}, mode=mode)


def test_orchestrateur_neon_d_abord():
    assert _resoudre(set(), mode="orchestrator")["modele"] == NEON


def test_neon_epuise_carbon():
    assert _resoudre({NEON}, mode="orchestrator")["modele"] == CARBON


def test_neon_carbon_epuises_argon():
    assert _resoudre({NEON, CARBON}, mode="orchestrator")["modele"] == ARGON


def test_trois_orchestrateurs_epuises_table():
    res = _resoudre({NEON, CARBON, ARGON}, mode="orchestrator")
    assert res["modele"] == fpe.TABLE["agy"]["M"][0]


@pytest.mark.parametrize("taille", ["S", "M", "L"])
def test_replis_gemini_neon_carbon_avant_claude(taille):
    replis = [m for m, _e in fpe.REPLIS["agy"][taille]]
    i_neon = next(i for i, m in enumerate(replis) if m.startswith("gemini-4-neon-"))
    i_carbon = next(i for i, m in enumerate(replis) if m.startswith("gemini-4-carbon-"))
    i_claude = next(i for i, m in enumerate(replis) if m.startswith("claude-"))
    assert i_neon < i_carbon < i_claude


def test_hydrogen_epuise_neon_puis_carbon_puis_claude():
    h = fpe.TABLE["agy"]["M"][0]
    assert _resoudre({h})["modele"].startswith("gemini-4-neon-")
    neon = _resoudre({h})["modele"]
    assert _resoudre({h, neon})["modele"].startswith("gemini-4-carbon-")
    carbon = _resoudre({h, neon})["modele"]
    assert _resoudre({h, neon, carbon})["modele"].startswith("claude-")

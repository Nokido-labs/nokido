from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_palier_effort as fpe
import forge_task_executor as fte


def _census_ok():
    return {
        "antigravity": {
            "gemini-pro-orchestrator-neon": {"req_per_min": 10},
            "gemini-4-hydrogen-low": {"req_per_min": 10},
            "gemini-4-hydrogen-high": {"req_per_min": 10},
        }
    }


def test_resoudre_mode_orchestrator_agy():
    with patch.object(fte, "surface_est_indisponible", return_value=None), \
         patch.object(fte, "_modele_hors_quota", return_value=None):
        res = fpe.resoudre("agy", "M", census=_census_ok(), mode="orchestrator")
    assert res["modele"] == "gemini-pro-orchestrator-neon"
    assert res["effort"] is None


def test_resoudre_sans_mode_inchange():
    with patch.object(fte, "surface_est_indisponible", return_value=None), \
         patch.object(fte, "_modele_hors_quota", return_value=None):
        res_defaut = fpe.resoudre("agy", "M", census=_census_ok())
        res_none = fpe.resoudre("agy", "M", census=_census_ok(), mode=None)
    assert res_defaut == res_none
    assert res_defaut["modele"] == fpe.TABLE["agy"]["M"][0]


def test_resoudre_mode_inconnu_value_error():
    with pytest.raises(ValueError):
        fpe.resoudre("agy", "M", census=_census_ok(), mode="inconnu")


def test_resoudre_orchestrator_indisponible_repli_journalise(caplog):
    # 16/12 : Neon seul indisponible bascule sur Carbon (test_agy_trois_orchestrateurs_nr) ; la table ne vient
    # qu'apres les trois orchestrateurs.
    def _fake_indispo(modele, maintenant=None):
        return "quota_reached" if modele in fpe.ORCHESTRATEURS_AGY else None

    with patch.object(fte, "surface_est_indisponible", side_effect=_fake_indispo), \
         patch.object(fte, "_modele_hors_quota", return_value=None):
        res = fpe.resoudre("agy", "M", census=_census_ok(), mode="orchestrator")
    assert res["modele"] == fpe.TABLE["agy"]["M"][0]
    assert any("gemini-pro-orchestrator-neon" in r.message for r in caplog.records)


def test_effort_pour_modele_orchestrator_sans_effort():
    assert fte.effort_pour_modele_agy("gemini-pro-orchestrator-neon", "high") == ""
    assert fte.effort_pour_modele_agy("gemini-pro-orchestrator", "low") == ""


def test_mode_tache_extrait_orchestrator_et_transmet_a_resoudre():
    desc = "taille: M mode: orchestrator\nFaire la tache."
    assert fte._mode_tache(desc) == "orchestrator"
    assert fte._mode_tache("taille: M\nSans mode.") is None

    with patch.object(fte, "surface_est_indisponible", return_value=None), \
         patch.object(fte, "_modele_hors_quota", return_value=None), \
         patch.dict("os.environ", {"LAFORGE_AGY_MODEL": ""}, clear=False):
        modele = fte._modele_agy(desc)
    assert modele == "gemini-pro-orchestrator-neon"

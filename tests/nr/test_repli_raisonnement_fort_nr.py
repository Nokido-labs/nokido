"""NR 25/11 : une tache `exigences: raisonnement_fort` n'est plus repliee sur OPENCODE_GPTOSS (2 RIEN PRODUIT mesures sur
B3 take-home, job_7e829011 et job_92ca0258) ; ses autres taches lui restent ouvertes (profil lot B livre, job_77d9ffd8)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))

import forge_task_executor as T  # noqa: E402

pytestmark = pytest.mark.timeout(60)


def test_exigence_lue_en_tete_de_consigne():
    assert "raisonnement_fort" in T.exigences_consigne("exigences: raisonnement_fort\nconsigne:x.md@abc")


def test_gptoss_ecarte_des_taches_a_raisonnement_fort():
    assert not T.surface_capable("OPENCODE_GPTOSS", {"raisonnement_fort"})


def test_gptoss_garde_ses_autres_taches():
    assert T.surface_capable("OPENCODE_GPTOSS", set())
    assert T.surface_capable("OPENCODE_GPTOSS", {"shell"})


def test_agy_porte_le_raisonnement_fort():
    assert T.surface_capable("ANTIGRAVITY", {"raisonnement_fort"})

"""NR 19/11 (lot 2-B, job_75769ca5) : une erreur INTERNE de pytest n'est jamais un test ROUGE.

Regle : rc 0 = VERT ; rc 5 = AUCUN test collecte ; rc 1 avec bilan lisible = ROUGE ; rc 2/3/4, bilan absent ou pas de
sortie = ILLISIBLE (non mesure, jamais rouge, jamais vert). Meme regle que scorecard_de_livraison.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


@pytest.mark.parametrize(
    "rc, bilan_lisible, attendu",
    [
        (0, True, "VERT"),
        (1, True, "ROUGE"),
        (2, True, "ILLISIBLE"),
        (3, True, "ILLISIBLE"),
        (4, True, "ILLISIBLE"),
        (5, False, "AUCUN"),
        (1, False, "ILLISIBLE"),     # rc 1 sans bilan passed/failed : illisible, pas rouge
        (None, False, "ILLISIBLE"),  # aucune sortie
        (137, True, "ROUGE"),        # rc inattendu AVEC bilan lisible : le bilan fait foi
        (137, False, "ILLISIBLE"),   # rc inattendu sans bilan : jamais rouge
    ],
)
def test_classement_du_rc(rc, bilan_lisible, attendu):
    assert T._classer_rc_pytest(rc, bilan_lisible) == attendu


def test_jamais_vert_hors_rc_zero():
    for rc in (None, 1, 2, 3, 4, 5, 137):
        for bilan in (True, False):
            assert T._classer_rc_pytest(rc, bilan) != "VERT"

# -*- coding: utf-8 -*-
"""Non-regression -- `nokido-doctor --vivant` ne range plus un organe ENDORMI par le superviseur parmi les morts.

Mesure 08/12 (job_b1fcf790d2fc) : des 38 organes affiches « NE BAT PLUS », 31 etaient `sleeping` au
superviseur -- endormis par le budget de repos « intention ou sommeil » (23/11), un etat VOULU. STALE != DEAD.
Le statut se demande a l'organe (`forge_nervous_map._statuts_superviseur`) ; illisible n'excuse rien.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DOC = pytest.importorskip("nokido_doctor")


def test_sleeping_range_endormi():
    assert DOC._groupe({"producteur_vivant": "NON", "statut_superviseur": "sleeping"}) == "ENDORMI"


def test_running_sans_pouls_reste_ne_bat_plus():
    assert DOC._groupe({"producteur_vivant": "NON", "statut_superviseur": "running"}) == "NON"


def test_superviseur_illisible_n_excuse_rien():
    assert DOC._groupe({"producteur_vivant": "NON"}) == "NON"


def test_pouls_frais_prime_sur_le_sommeil():
    assert DOC._groupe({"producteur_vivant": "OUI", "statut_superviseur": "sleeping"}) == "OUI"


def test_politique_prime_sur_le_sommeil():
    assert DOC._groupe({"producteur_vivant": "NON", "eteint_par_decision": True,
                        "statut_superviseur": "sleeping"}) == "COUPE"


def test_groupe_endormi_affiche():
    assert "ENDORMI" in dict(DOC._GROUPES_VIVANT)

"""NR : l'instrument KPI des methodes lit les formes REELLES qui attestent un RED vu avant le code.

Vecu 14/11 : `_RED = \\bred\\s+observ` ne reconnaissait que « RED observe » ; les commits ecrivent « vu rouge »,
« vus ROUGES », « RED 6c77e1878 » (sha du test rouge), « (RED ae3ac5e41) ». Mesure : 64/1885 correctifs « citant
leur RED » (3,4 %) -- l'instrument mesurait le vocabulaire, pas la methode (regle : un instrument lit le vocabulaire
reel). Reste strict : un correctif qui ne dit RIEN du rouge, ou qui parle de « rouge » sans l'avoir VU (CI rouge,
alerte rouge), ne compte pas.
"""
import os
import sys

import pytest

_TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

kpi = pytest.importorskip("forge_kpi_methode", reason="instrument non importable")

CITENT = [
    "NR test_roadmap_verif_owner_mandat_nr (vu rouge), inscrit dans PURE_TESTS.",
    "NR test_plan_puct_respecte_dependances_nr vu rouge (3/4), rejeu 235 verts.",
    "rendu hermetique avec NR vus ROUGES d'abord",
    "embed.max_workers : RED 6c77e1878, GREEN confie a NEMOTRON",
    "file owner du pont ombre CABLEE cf8608c18 (RED ae3ac5e41, enquete AGY)",
    "RED observe avant le code",
]
NE_CITENT_PAS = [
    "aligne le libelle du test",
    "la CI etait rouge sur alpha, relance",
    "alerte rouge du corps acquittee",
    "",
]


@pytest.mark.parametrize("corps", CITENT)
def test_formes_reelles_comptees(corps):
    assert kpi.part_red_cite([("fix(x): y", corps)]) == {"correctifs": 1, "red_cite": 1}


@pytest.mark.parametrize("corps", NE_CITENT_PAS)
def test_sans_rouge_vu_non_compte(corps):
    assert kpi.part_red_cite([("fix(x): y", corps)]) == {"correctifs": 1, "red_cite": 0}

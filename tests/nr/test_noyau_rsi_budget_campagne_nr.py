"""NR lot F4 -- budget de campagne du noyau RSI : postes SEPARES (tokens conseiller / travailleurs / cache, evaluations,
usd) et regles STOP (plafond atteint, N evaluations sans progres, frontiere qui ne bat pas le seuil apres essai).
Regle z.ai adoptee 28/11 : STOP si la frontiere reste >= 870 apres ~2000 evaluations.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_autonomous_loops as AL  # noqa: E402


def test_postes_separes_et_poste_inconnu_refuse():
    b = AL.BudgetCampagne({"tokens_conseiller": 100, "tokens_travailleurs": 1000, "tokens_cache": 50})
    b.consommer("tokens_conseiller", 60)
    b.consommer("tokens_travailleurs", 60)
    assert b.etat()["consomme"] == {"tokens_conseiller": 60, "tokens_travailleurs": 60, "tokens_cache": 0}
    with pytest.raises(ValueError):
        b.consommer("tokens_mystere", 1)
    assert b.doit_arreter() == (False, None)
    b.consommer("tokens_conseiller", 40)
    arret, motif = b.doit_arreter()
    assert arret and "tokens_conseiller" in motif


def test_stop_sans_progres():
    b = AL.BudgetCampagne({}, stop_sans_progres=3, sens="MIN")
    for v in (955, 950, 951, 952):
        b.noter_evaluation(v)
    assert b.doit_arreter() == (False, None)
    b.noter_evaluation(953)
    arret, motif = b.doit_arreter()
    assert arret and "sans progres" in motif and b.etat()["meilleur"] == 950


def test_stop_frontiere_au_dessus_du_seuil_apres_essai():
    b = AL.BudgetCampagne({}, seuil_frontiere=870, essai_min=5, sens="MIN")
    for v in (955, 940, 930, 920):
        b.noter_evaluation(v)
    assert b.doit_arreter() == (False, None)  # essai pas fini
    b.noter_evaluation(910)
    arret, motif = b.doit_arreter()
    assert arret and "870" in motif


def test_frontiere_qui_bat_le_seuil_continue():
    b = AL.BudgetCampagne({}, seuil_frontiere=870, essai_min=2, sens="MIN")
    b.noter_evaluation(900)
    b.noter_evaluation(860)
    assert b.doit_arreter() == (False, None)


def test_evaluation_inconnue_ne_compte_pas_comme_progres():
    b = AL.BudgetCampagne({"evaluations": 10}, stop_sans_progres=2)
    b.noter_evaluation(None)
    b.noter_evaluation(None)
    arret, motif = b.doit_arreter()
    assert arret and "sans progres" in motif and b.etat()["meilleur"] is None
    assert b.etat()["consomme"]["evaluations"] == 2

# -*- coding: utf-8 -*-
"""NR : bonus epistemique optionnel dans plan_puct (drapeau eteint par defaut)."""
import math
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT / "tools"), str(ROOT / "app")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_roadmap_keeper as frk  # noqa: E402


def _items_base():
    return [
        {"cle": "ITEM_LOW", "etat": "OUVERT", "priorite": "P1", "classe": "M:lit", "surprise": 0.1},
        {"cle": "ITEM_HIGH", "etat": "OUVERT", "priorite": "P1", "classe": "M:lit", "surprise": 2.5},
    ]


def _ctx():
    return {
        "maintenant": "2026-11-22",
        "go_owner": [],
        "ressources_occupees": [],
        "quotas": {},
        "en_cours": {},
        "ram_libre_gb": 16.0,
        "pression_ram": 0.1,
    }


def test_puct_drapeau_eteint_identique(monkeypatch):
    monkeypatch.delenv("PUCT_USE_EPISTEMIC", raising=False)
    items = _items_base()
    libres = ["AGT_A", "AGT_B"]
    visites = {"ITEM_LOW": 1, "ITEM_HIGH": 1}

    res = frk.plan_puct(items, libres, resultats=[], visites=visites, duel=False, contexte=_ctx())

    assert res["epistemic_actif"] is False
    assert res["epistemic_etat"] == "inactif"
    assert res["epistemic_erreurs"] == []
    assert len(res["attributions"]) == 2
    for attr in res["attributions"]:
        assert attr["bonus_epistemique"] == 0.0
    # A prior et visites egaux sans bonus, les deux items ont exactement le meme score
    scores = {a["cle"]: a["score"] for a in res["attributions"]}
    assert scores["ITEM_LOW"] == scores["ITEM_HIGH"]


def test_puct_drapeau_allume_favorise_incertitude(monkeypatch):
    monkeypatch.setenv("PUCT_USE_EPISTEMIC", "1")
    items = _items_base()
    libres = ["AGT_A", "AGT_B"]
    visites = {"ITEM_LOW": 1, "ITEM_HIGH": 1}

    res = frk.plan_puct(items, libres, resultats=[], visites=visites, duel=False, contexte=_ctx())

    assert res["epistemic_actif"] is True
    assert res["epistemic_etat"] == "actif"
    assert res["epistemic_erreurs"] == []
    by_cle = {a["cle"]: a for a in res["attributions"]}
    assert by_cle["ITEM_HIGH"]["bonus_epistemique"] > by_cle["ITEM_LOW"]["bonus_epistemique"] > 0.0
    assert by_cle["ITEM_HIGH"]["score"] > by_cle["ITEM_LOW"]["score"]


def test_puct_epistemic_value_exception_bonus_zero_et_etat_dit(monkeypatch):
    monkeypatch.setenv("PUCT_USE_EPISTEMIC", "1")
    items = _items_base()
    libres = ["AGT_A", "AGT_B"]
    visites = {"ITEM_LOW": 1, "ITEM_HIGH": 1}

    with patch("forge_active_inference.epistemic_value", side_effect=RuntimeError("capteur_hs")):
        res = frk.plan_puct(items, libres, resultats=[], visites=visites, duel=False, contexte=_ctx())

    assert res["epistemic_actif"] is True
    assert res["epistemic_etat"] == "erreur"
    assert len(res["epistemic_erreurs"]) == 2
    for attr in res["attributions"]:
        assert attr["bonus_epistemique"] == 0.0

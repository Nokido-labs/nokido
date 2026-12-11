"""NR 08/12 -- sous la politique KAGGLE, la campagne se regle sur le tier CHAUD, et le chaud non exporte a une voie.

Mesure du jour : deux campagnes VIDES ont relu 20 000 fragments FROIDS chacune pour n'en admettre aucun, alors que
la vraie dette chaude etait de 19 fragments prives -- vectorises NULLE PART (« laisse au local » etait faux : la
politique coupe le drain local). Decision owner (choix multiple) : voie locale BORNEE pour ce chaud, jamais en CI.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_embed_auto_trigger as T  # noqa: E402


@pytest.fixture()
def kaggle(monkeypatch):
    monkeypatch.setattr(T, "lire_politique", lambda: ("KAGGLE", "nr"))
    monkeypatch.setattr(T, "campagne_cloud_active", lambda: False)
    monkeypatch.setattr(T, "_lire_etat", lambda: {})
    appels = {"campagne": 0, "local": []}

    def _campagne(statut="COMPLETE"):
        def f():
            appels["campagne"] += 1
            return {"statut": statut, "ecrits": 7 if statut == "COMPLETE" else 0}
        return f

    def _local(n):
        appels["local"].append(n)
        return {"embedded": n, "errors": 0, "voie": "locale_bornee"}

    return appels, _campagne, _local


def test_tier_chaud_vide_aucune_campagne_et_motif_dit(kaggle):
    appels, camp, loc = kaggle
    r = T.tour_deporte(besoin=lambda: True, campagne=camp(), chauds=lambda n: 0, local=loc)
    assert appels == {"campagne": 0, "local": []} and "tier chaud vide" in r["abstention"]


def test_jauge_illisible_jamais_de_campagne(kaggle):
    appels, camp, loc = kaggle
    r = T.tour_deporte(besoin=lambda: True, campagne=camp(), chauds=lambda n: None, local=loc)
    assert appels["campagne"] == 0 and not appels["local"] and "ILLISIBLE" in r["abstention"]


def test_moins_d_un_lot_part_en_local_borne(kaggle):
    appels, camp, loc = kaggle
    r = T.tour_deporte(besoin=lambda: True, campagne=camp(), chauds=lambda n: 19, local=loc)
    assert appels["campagne"] == 0 and appels["local"] == [19] and r["voie"] == "locale_bornee"


def test_un_lot_complet_part_sur_kaggle(kaggle):
    appels, camp, loc = kaggle
    r = T.tour_deporte(besoin=lambda: True, campagne=camp(), chauds=lambda n: T.LOT_MIN, local=loc)
    assert appels["campagne"] == 1 and not appels["local"] and r["embedded"] == 7


def test_campagne_vide_rattrapee_par_la_voie_locale(kaggle):
    appels, camp, loc = kaggle
    r = T.tour_deporte(besoin=lambda: True, campagne=camp("VIDE"), chauds=lambda n: T.LOT_MIN, local=loc)
    assert appels["campagne"] == 1 and appels["local"] == [T.LOT_MIN] and r["local"]["voie"] == "locale_bornee"


def test_voie_locale_differee_pendant_une_ci(monkeypatch):
    import nokido_agent.app.forge_lane_admission as la
    monkeypatch.setattr(la, "ci_en_cours", lambda *a, **k: "Runner.Worker pid 1")
    monkeypatch.setattr(T, "run_pass", lambda: pytest.fail("run_pass pendant une CI"))
    r = T._drain_local_borne(5)
    assert r["embedded"] == 0 and "CI en cours" in r["abstention"]


def test_voie_locale_detection_ci_illisible_ne_draine_pas(monkeypatch):
    import nokido_agent.app.forge_lane_admission as la

    def _casse(*a, **k):
        raise RuntimeError("psutil")
    monkeypatch.setattr(la, "ci_en_cours", _casse)
    monkeypatch.setattr(T, "run_pass", lambda: pytest.fail("run_pass sur detection illisible"))
    assert "illisible" in T._drain_local_borne(5)["abstention"]

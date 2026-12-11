# -*- coding: utf-8 -*-
"""NR (consigne regulation_disque_pagination_20261124.md) : pagination memoire->disque
(mem.pages_disque_s) et latence disque (disque.latence_max_ms) entrees dans l'admission
des jobs lourds, sur un REGIME SOUTENU (mediane d'une fenetre), pas sur un pic.

Mesure job_f2de6a677c5b : pics 74 000 pages/s et 3 308 ms, ZERO consommateur avant ce
branchement. Verrouille :
  1. les emetteurs dernier_pagination_disque / derniere_latence_disque ont la forme du
     debit (valeur, ou None si perime/jamais mesure) ;
  2. la fenetre lit la serie vitale et ignore les echantillons hors fenetre ;
  3. la decision est une MEDIANE : un pic isole n'est pas un regime, un regime l'est ;
  4. fenetre illisible -> jamais un refus ;
  5. mode OBSERVER : journalise le refus qu'il aurait fait, n'en fait rien ;
     mode BLOQUANT : refuse sur regime soutenu.
Hermetique : serie en tmp, sante et fenetre monkeypatchees, aucun psutil/PDH reel exige.
"""
from __future__ import annotations

import json
import sys
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_lane_admission as A  # noqa: E402
import forge_resource_manager as RM  # noqa: E402

SAIN = {"cpu_pct": 10.0, "ram_pct": 40.0, "ram_dispo_gb": 10.0, "source": "test"}


# -- 1. emetteurs : meme forme que dernier_debit_disque ------------------------

def test_emetteurs_valeur_ou_none(monkeypatch):
    monkeypatch.setattr(RM, "_PAGINATION_DISQUE", {"ts": time.time(), "v": 1234.0})
    monkeypatch.setattr(RM, "_LATENCE_DISQUE", {"ts": time.time(), "v": 42.0})
    assert RM.dernier_pagination_disque() == pytest.approx(1234.0)
    assert RM.derniere_latence_disque() == pytest.approx(42.0)


def test_emetteurs_perimes_et_jamais_mesures_donnent_none(monkeypatch):
    monkeypatch.setattr(RM, "_PAGINATION_DISQUE", {"ts": time.time() - 9999, "v": 1234.0})
    monkeypatch.setattr(RM, "_LATENCE_DISQUE", {})
    assert RM.dernier_pagination_disque(90.0) is None
    assert RM.derniere_latence_disque(90.0) is None


# -- 2. fenetre glissante lue dans la serie ------------------------------------

def test_fenetre_lit_la_serie_et_ignore_le_hors_fenetre(monkeypatch, tmp_path):
    serie = tmp_path / "vitals_history.jsonl"
    now = time.time()
    rows = [
        {"ts": now - 120, "mpgs": 90000.0, "dlm": 5000.0},  # hors fenetre 60 s
        {"ts": now - 45, "mpgs": 100.0, "dlm": 10.0},
        {"ts": now - 30, "mpgs": 200.0, "dlm": 20.0},
        {"ts": now - 15, "mpgs": 300.0, "dlm": 30.0},
    ]
    serie.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(RM, "_VITALS_HISTORY_PATH", serie)

    f = RM.fenetre_pagination_latence(60.0)
    assert f["n"] == 3
    assert f["mpgs"] == [100.0, 200.0, 300.0]
    assert f["dlm"] == [10.0, 20.0, 30.0]
    assert f["age_s"] is not None and 0.0 <= f["age_s"] < 60.0


def test_fenetre_serie_absente_est_illisible(monkeypatch, tmp_path):
    monkeypatch.setattr(RM, "_VITALS_HISTORY_PATH", tmp_path / "absent.jsonl")
    f = RM.fenetre_pagination_latence(60.0)
    assert f["n"] == 0 and f["mpgs"] == [] and f["dlm"] == []


# -- 3. decision : mediane, donc fenetre et pas pic ----------------------------

def test_un_pic_isole_n_est_pas_un_regime():
    fenetre = {"n": 5,
               "mpgs": [74000.0, 80.0, 90.0, 100.0, 110.0],
               "dlm": [3308.0, 12.0, 13.0, 14.0, 15.0]}
    d = A.decision_pagination_latence(fenetre)
    assert d["ok"] is True
    assert d["mpgs_med"] == pytest.approx(100.0)


def test_un_regime_soutenu_refuse():
    fenetre = {"n": 5,
               "mpgs": [A.MAX_PAGINATION_SOUTENUE_S * 2] * 5,
               "dlm": [10.0] * 5}
    d = A.decision_pagination_latence(fenetre)
    assert d["ok"] is False and "pagination soutenue" in d["motif"]


def test_latence_soutenue_refuse():
    fenetre = {"n": 4, "mpgs": [10.0] * 4,
               "dlm": [A.MAX_LATENCE_SOUTENUE_MS * 2] * 4}
    d = A.decision_pagination_latence(fenetre)
    assert d["ok"] is False and "latence soutenue" in d["motif"]


def test_fenetre_trop_courte_est_illisible_pas_un_refus():
    assert A.decision_pagination_latence({"n": 0, "mpgs": [], "dlm": []})["ok"] is None
    assert A.decision_pagination_latence(
        {"n": 2, "mpgs": [1e9, 1e9], "dlm": [1e9, 1e9]})["ok"] is None


# -- 4. verdict d'admission : observer journalise, bloquant refuse -------------

@pytest.fixture
def sain(monkeypatch, tmp_path):
    monkeypatch.setattr(A, "_ram_saturee", lambda h: False)
    monkeypatch.setattr(A, "_ram_decision", lambda h: {"ok": True})
    monkeypatch.setattr(A, "_get_system_health", lambda: dict(SAIN))
    monkeypatch.setattr(A, "MODE_DISQUE", "observer")
    monkeypatch.setattr(A, "_FICHIER_OBSERVATION_DISQUE", str(tmp_path / "obs_disque.jsonl"))
    obs = tmp_path / "obs_pagination.jsonl"
    monkeypatch.setattr(A, "_FICHIER_OBSERVATION_PAGINATION", str(obs))
    return obs


def _poser_fenetre(monkeypatch, mpgs, dlm):
    monkeypatch.setattr(A, "_fenetre_pagination_latence",
                        lambda fenetre_s=None: {"n": len(mpgs), "mpgs": list(mpgs),
                                                "dlm": list(dlm), "age_s": 5.0,
                                                "fenetre_s": 60.0})


def test_observer_journalise_le_refus_sans_refuser(sain, monkeypatch):
    monkeypatch.setattr(A, "MODE_PAGINATION", "observer")
    _poser_fenetre(monkeypatch, [A.MAX_PAGINATION_SOUTENUE_S * 2] * 4, [10.0] * 4)
    r = A._check_ressources_brut(True)
    assert r["ok"] is True
    assert r["pagination_observee"]["ok"] is False
    ligne = json.loads(sain.read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["decision_pagination"] is False
    assert ligne["mode"] == "observer"


def test_bloquant_refuse_sur_regime_soutenu(sain, monkeypatch):
    monkeypatch.setattr(A, "MODE_PAGINATION", "bloquant")
    _poser_fenetre(monkeypatch, [10.0] * 4, [A.MAX_LATENCE_SOUTENUE_MS * 2] * 4)
    r = A._check_ressources_brut(True)
    assert r["ok"] is False and "PAGINATION/LATENCE" in r["reason"]


def test_bloquant_fenetre_illisible_ne_refuse_pas(sain, monkeypatch):
    monkeypatch.setattr(A, "MODE_PAGINATION", "bloquant")
    _poser_fenetre(monkeypatch, [], [])
    assert A._check_ressources_brut(True)["ok"] is True


# -- 5. les emetteurs alimentent la sante (consommateur REEL) -------------------

def test_les_emetteurs_alimentent_la_sante(monkeypatch):
    snap = {"ts": time.time(), "cpu_pct": 12.0}
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_resource_manager",
                        types.SimpleNamespace(
                            get_snapshot=lambda: snap,
                            dernier_debit_disque=lambda max_age_s=90.0: 57.5,
                            dernier_pagination_disque=lambda max_age_s=90.0: 2222.0,
                            derniere_latence_disque=lambda max_age_s=90.0: 123.0))
    h = A._get_system_health()
    assert h["source"] == "sampler"
    assert h["pages_disque_s"] == pytest.approx(2222.0)
    assert h["latence_disque_ms"] == pytest.approx(123.0)

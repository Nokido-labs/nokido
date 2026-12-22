"""NR E-003 (matrice bus ; etude docs/gouvernance/ETUDE_E003_LECTEUR_UNIQUE_POULS_2026-12-16.md) -- lecteur UNIQUE des
pouls `sandbox/*.heartbeat` : `forge_heartbeat.lire_pouls(nom)` / `lire_tous()`.

Ecart assume a l'etude (constitution, STALE != DEAD) : l'AGE seul ne rend jamais DEAD ; DEAD exige un pid PROUVE mort.
Absent ou illisible = UNKNOWN (jamais NO ni DEAD). Seuils FRESH < 300 s, OK < 3600 s, puis STALE.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE.parent), str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_heartbeat as hb  # noqa: E402


@pytest.fixture()
def bac(tmp_path, monkeypatch):
    d = tmp_path / "sandbox"
    d.mkdir()
    monkeypatch.setattr(hb, "_ROOT", tmp_path)
    return d


def _pouls(bac, nom, age_s, pid=None, brut=None):
    f = bac / f"{nom}.heartbeat"
    f.write_text(brut if brut is not None else json.dumps({"ts": time.time() - age_s, "pid": pid}), encoding="utf-8")
    return f


@pytest.mark.parametrize("age,statut", [(10, "FRESH"), (400, "OK"), (5000, "STALE"), (10 * 86400, "STALE")])
def test_statut_par_age_jamais_dead_par_l_age(bac, age, statut):
    _pouls(bac, "x", age, pid=os.getpid())
    p = hb.lire_pouls("x")
    assert p["statut"] == statut and p["lisible"] is True and abs(p["age_s"] - age) < 5


def test_dead_seulement_si_pid_prouve_mort(bac, monkeypatch):
    _pouls(bac, "mort", 10, pid=999_999)
    monkeypatch.setattr(hb, "_pid_vivant", lambda pid: False)
    assert hb.lire_pouls("mort")["statut"] == "DEAD"
    monkeypatch.setattr(hb, "_pid_vivant", lambda pid: None)  # pid illisible : pas de preuve de mort
    assert hb.lire_pouls("mort")["statut"] == "FRESH"


@pytest.mark.parametrize("brut", ["pas du json", "", "[1, 2]", '{"ts": "hier"}'])
def test_illisible_unknown_jamais_avale(bac, brut):
    _pouls(bac, "flou", 0, brut=brut)
    p = hb.lire_pouls("flou")
    assert p["statut"] == "UNKNOWN" and p["lisible"] is False


def test_absent_unknown(bac):
    p = hb.lire_pouls("jamais_vu")
    assert p["statut"] == "UNKNOWN" and p["present"] is False


def test_lire_tous_couvre_le_bac(bac):
    _pouls(bac, "a", 10)
    _pouls(bac, "b", 400)
    assert {p["nom"]: p["statut"] for p in hb.lire_tous()} == {"a": "FRESH", "b": "OK"}

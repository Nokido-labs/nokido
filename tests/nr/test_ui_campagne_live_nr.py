# -*- coding: utf-8 -*-
"""NR N6 : etats live / temps reel constates a l'ecran."""
from __future__ import annotations

import pytest

from tools.forge_ui_campaign import (
    LIVE,
    est_live_sain,
    juger_element_live,
    verifier_coherence_live,
)


def test_live_table_non_vide():
    assert "/vitals" in LIVE
    assert "/forge/feed" in LIVE
    for route, cfg in LIVE.items():
        assert cfg.get("selector"), f"selector manquant pour {route}"
        assert "tolerance" in cfg


def test_juger_element_live_vivant_par_ui():
    v = juger_element_live("10", "11", "10", "11")
    assert v == "VIVANT"
    assert est_live_sain(v) is True


def test_juger_element_live_vivant_par_sse():
    v = juger_element_live("ok", "ok", "ok", "ok", sse_events=2)
    assert v == "VIVANT"
    assert est_live_sain(v) is True


def test_juger_element_live_fige():
    v = juger_element_live("10", "10", "10", "11")
    assert v == "FIGÉ"
    assert est_live_sain(v) is False


def test_juger_element_live_calme():
    v = juger_element_live("10", "10", "10", "10")
    assert v == "CALME"
    assert est_live_sain(v) is True


def test_juger_element_live_illisible():
    assert juger_element_live(None, None, "10", "10") == "ILLISIBLE"
    assert juger_element_live("10", "10", None, None, present=False) == "ILLISIBLE"
    assert juger_element_live("10", "10", None, None) == "ILLISIBLE"
    assert est_live_sain("ILLISIBLE") is False


def test_verifier_coherence_live_numerique_et_ecart():
    assert verifier_coherence_live(10.02, 10.0, tolerance=0.05) is True
    assert verifier_coherence_live(10.5, 10.0, tolerance=0.05) is False
    assert verifier_coherence_live("2 241 501", 2241501) is True
    assert verifier_coherence_live(None, 10) is False

# -*- coding: utf-8 -*-
"""NR : lissage Beta(1,1) des priors de l'inference active (gain 10).

Chemin reel : observe puis predict/compute_surprise sur une base SQLite temporaire
(DEFAULT_DB redirige), jamais la vraie base.
"""
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_active_inference as A


def _db(tmp_path):
    return tmp_path / "ai.db"


def test_n_zero_donne_demi(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "DEFAULT_DB", _db(tmp_path))
    p = A.get_prior("meth", "target")
    assert p["n"] == 0
    assert p["p_success"] == 0.5
    assert p["p_success_brut"] == 0.5


def test_deux_succes_p_lisse_0_75_et_echec_pas_high_surprise(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "DEFAULT_DB", _db(tmp_path))
    m, t = "meth", "target"
    A.observe(m, t, True, 1.0, 1.0)
    A.observe(m, t, True, 1.0, 1.0)

    p = A.get_prior(m, t)
    assert p["n"] == 2
    assert abs(p["p_success"] - 0.75) < 1e-9
    assert abs(p["p_success_brut"] - 1.0) < 1e-9

    pr = A.predict(m, t)
    assert abs(pr["predicted_p_success"] - 0.75) < 1e-9

    # colonne stockee = frequence brute
    conn = sqlite3.connect(str(_db(tmp_path)))
    row = conn.execute(
        "SELECT n_observations, p_success FROM active_inference_priors WHERE method=? AND target_class=?",
        (m, A._target_class(t)),
    ).fetchone()
    conn.close()
    assert row[0] == 2
    assert abs(row[1] - 1.0) < 1e-9

    r = A.observe(m, t, False, 1.0, 1.0)
    assert r["ok"] is True
    assert r["high_surprise"] is False


def test_841_succes_echec_reste_high_surprise(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "DEFAULT_DB", _db(tmp_path))
    m, t = "meth", "target"
    for _ in range(841):
        A.observe(m, t, True, 1.0, 1.0)
    p = A.get_prior(m, t)
    assert p["n"] == 841
    assert abs(p["p_success_brut"] - 1.0) < 1e-9
    r = A.observe(m, t, False, 1.0, 1.0)
    assert r["ok"] is True
    assert r["high_surprise"] is True


def test_alpha_env_lu_a_chaque_appel(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "DEFAULT_DB", _db(tmp_path))
    m, t = "meth", "target"
    A.observe(m, t, True, 1.0, 1.0)
    A.observe(m, t, True, 1.0, 1.0)
    monkeypatch.setenv("LAFORGE_AI_PRIOR_ALPHA", "2.0")
    p = A.get_prior(m, t)
    # (1.0*2 + 2)/(2+4) = 4/6
    assert abs(p["p_success"] - (4.0 / 6.0)) < 1e-9
    monkeypatch.delenv("LAFORGE_AI_PRIOR_ALPHA", raising=False)
    p2 = A.get_prior(m, t)
    assert abs(p2["p_success"] - 0.75) < 1e-9
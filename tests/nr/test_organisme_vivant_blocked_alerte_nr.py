# -*- coding: utf-8 -*-
"""NR 18/12 (revue owner) : `blocked` (ressource absente, 13ec3ef7d) etait CONNU mais muet.

Un organe bloque ne remplit pas sa fonction : il doit porter une alerte, et un essentiel bloque est KO.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_organisme_vivant as ov  # noqa: E402


def _un(status, essential):
    r = ov.lire_organes({"ok": True, "data": {"services": {"S": {"status": status, "essential": essential}}}})
    return r["organes"][0]


def test_blocked_non_essentiel_porte_une_alerte():
    o = _un("blocked", False)
    assert o["etat"] == "blocked"
    assert o["alerte"] and "blocked" in o["alerte"]


def test_blocked_essentiel_est_ko():
    o = _un("blocked", True)
    assert "essentiel blocked" in (o["alerte"] or "")


def test_running_reste_sans_alerte():
    assert _un("running", True)["alerte"] is None

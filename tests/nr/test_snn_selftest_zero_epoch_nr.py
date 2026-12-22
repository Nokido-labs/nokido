# -*- coding: utf-8 -*-
"""NR B90-3 (audit z.ai v2, pyright strict) : forge_snn_core.selftest(epochs=0) levait UnboundLocalError sur
`loss` (aucune iteration d'entrainement). Le bilan doit rester un dict, perte finale absente (None), jamais une
exception. Mesure : pyright 1.1.390 `reportPossiblyUnboundVariable` forge_snn_core.py:192."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

forge_snn_core = pytest.importorskip("forge_snn_core")


def test_selftest_zero_epoque_rend_un_bilan():
    if not getattr(forge_snn_core, "_TORCH", False):
        pytest.skip("torch absent : selftest rend ok=False avant toute boucle")
    r = forge_snn_core.selftest(epochs=0)
    assert r["ok"] is True
    assert r["final_loss"] is None
    assert r["learned"] is False


def test_selftest_une_epoque_porte_une_perte():
    if not getattr(forge_snn_core, "_TORCH", False):
        pytest.skip("torch absent : selftest rend ok=False avant toute boucle")
    r = forge_snn_core.selftest(epochs=1)
    assert isinstance(r["final_loss"], float)

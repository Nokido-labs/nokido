"""NR boucle 3 : _action_rag_warmer doit moduler batch_size selon INSULIN_VECTORIZATION.

Verifie que :
- insuline haute (> 0.4) -> batch_size freine selon la courbe de warmup_rag, borne [16, 32]
- insuline basse (<= 0.4) -> batch_size = 32
- insuline illisible (exception du lecteur endocrine) -> batch_size = 32 (pas de freinage invente)
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nokido_agent.app import forge_pluripotent_workers as workers


def _install_fake_backfill(monkeypatch: pytest.MonkeyPatch, captured: list[int]) -> None:
    fake_mod = types.ModuleType("nokido_agent.tools.forge_embed_backfill_cool")

    def _fake_backfill(*, limit=300, batch_size=32, sleep_between=0.0, cpu_max=92, ram_max=90):
        captured.append(batch_size)
        return {"success": 0, "processed": 0}

    fake_mod.backfill = _fake_backfill
    monkeypatch.setitem(sys.modules, "nokido_agent.tools.forge_embed_backfill_cool", fake_mod)


def _install_fake_endocrine(monkeypatch: pytest.MonkeyPatch, reader) -> None:
    fake_endo = types.ModuleType("nokido_agent.app.forge_endocrine")
    fake_endo.read = reader
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_endocrine", fake_endo)


def test_action_rag_warmer_module_batch_size_selon_insuline(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[int] = []
    _install_fake_backfill(monkeypatch, captured)

    niveaux = iter([0.95, 0.1])
    _install_fake_endocrine(monkeypatch, lambda name: next(niveaux))

    res_haut = workers._action_rag_warmer()
    res_bas = workers._action_rag_warmer()

    assert res_haut["ok"] is True
    assert res_bas["ok"] is True
    assert len(captured) == 2
    lot_haut, lot_bas = captured
    assert 16 <= lot_haut < lot_bas <= 32
    assert lot_bas == 32


def test_action_rag_warmer_insuline_illisible_garde_32(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[int] = []
    _install_fake_backfill(monkeypatch, captured)

    def _boom(name: str) -> float:
        raise RuntimeError("endocrine indisponible")

    _install_fake_endocrine(monkeypatch, _boom)

    res = workers._action_rag_warmer()

    assert res["ok"] is True
    assert captured == [32]

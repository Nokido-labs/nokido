"""NR 24/11 : seuils d'admission pagination/latence CALIBRES sur mesure (ordre owner « calibre les seuils »).

Mesure job_7863c261b036 (OpenObserve, 245 points, 5 series) : nokido_vitaux_mem_pages_disque_s p50 2 593, p99 des
medianes glissantes (3 pts) 41 645 ; l'ancien 18 500 aurait refuse 17,7 % du regime NORMAL. Latence
nokido_vitaux_disque_latence_max_ms : p99 des medianes 27,5 ms, 0 % au-dessus de 330 -> 330 garde (aucune detresse
mesuree pour le resserrer). Les variables d'environnement restent prioritaires.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytestmark = pytest.mark.timeout(30)


def _module(monkeypatch):
    monkeypatch.delenv("LAFORGE_ADMISSION_PAGINATION_MAX_S", raising=False)
    monkeypatch.delenv("LAFORGE_ADMISSION_LATENCE_MAX_MS", raising=False)
    from nokido_agent.app import forge_lane_admission as A
    return importlib.reload(A)


def test_seuil_pagination_calibre(monkeypatch):
    assert _module(monkeypatch).MAX_PAGINATION_SOUTENUE_S == 42000.0


def test_seuil_latence_garde(monkeypatch):
    assert _module(monkeypatch).MAX_LATENCE_SOUTENUE_MS == 330.0


def test_regime_normal_mesure_admis(monkeypatch):
    A = _module(monkeypatch)
    # p95 des medianes glissantes mesurees (38 757 pages/s, 22,4 ms) : regime normal -> admis
    d = A.decision_pagination_latence({"n": 3, "mpgs": [38757.0] * 3, "dlm": [22.4] * 3})
    assert d["ok"] is True


def test_regime_soutenu_au_dessus_refuse(monkeypatch):
    A = _module(monkeypatch)
    d = A.decision_pagination_latence({"n": 3, "mpgs": [54708.0] * 3, "dlm": [1.0] * 3})
    assert d["ok"] is False

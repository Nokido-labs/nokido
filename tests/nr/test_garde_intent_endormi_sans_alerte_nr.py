# -*- coding: utf-8 -*-
"""NR -- embedder endormi par politique : repli lexical SANS alerte error ; reveil sans effet -> alerte error."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_embed_router as rt  # noqa: E402
import nokido_agent.app.forge_intent_risk as fir  # noqa: E402

DEMANDE = {"tools": [{"name": "delete_directory", "arguments": {}}]}


@pytest.fixture
def monde(monkeypatch):
    fir.stats_reset()
    fir.reset_alerte_degrade()
    horloge = {"t": 1000.0}
    alertes: list = []
    voeux: list = []
    monkeypatch.setattr(fir, "_horloge", lambda: horloge["t"])
    monkeypatch.setattr(fir, "get_static_embedder", lambda: (None, "absent", "modele non depose"))
    monkeypatch.setattr(fir, "_embed_local", lambda textes: None)
    monkeypatch.setattr(fir, "_emettre_alerte", lambda *a: alertes.append(a) or "ok")
    monkeypatch.setattr(rt, "declare_embed_wanted", lambda *a, **k: voeux.append(1) or True)
    return horloge, alertes, voeux


def test_endormi_repli_sans_alerte(monde, monkeypatch):
    _, alertes, voeux = monde
    monkeypatch.setattr(fir, "_sonder_embedder", lambda: False)
    r = fir.evaluate_intent(DEMANDE)
    assert r.get("status") != "safe"
    assert voeux == [1]
    assert not [a for a in alertes if a[1] == "error"]
    assert fir.stats()["degrade_endormi"] == 1


def test_reveil_sans_effet_alerte_error(monde, monkeypatch):
    horloge, alertes, _ = monde
    monkeypatch.setattr(fir, "_sonder_embedder", lambda: False)
    fir.evaluate_intent(DEMANDE)
    horloge["t"] += fir.REPLI_ALERTE_APRES_S + 1
    fir.evaluate_intent(DEMANDE)
    assert [a for a in alertes if a[1] == "error"]


def test_eveille_longtemps_alerte_error(monde, monkeypatch):
    horloge, alertes, _ = monde
    monkeypatch.setattr(fir, "_sonder_embedder", lambda: True)
    fir.evaluate_intent(DEMANDE)
    assert not alertes
    horloge["t"] += fir.REPLI_ALERTE_APRES_S + 1
    fir.evaluate_intent(DEMANDE)
    assert [a for a in alertes if a[1] == "error"]

# -*- coding: utf-8 -*-
"""NR -- compteurs de DEMANDE de forge_intent_risk.evaluate_intent (mesure avant deport NPU).

Piste « Immunite » de npu_charge_reelle_etude_20261121. Meme patron que IntentRouter._embed :
appels, latence cumulee, backend effectif (npu / autre / none). Le cache des vecteurs d'exemples
est le seul cache du module : hit + miss == appels. Le verdict de risque reste inchange.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_embed_router as rt  # noqa: E402
import nokido_agent.app.forge_npu_embedder as emb  # noqa: E402
import nokido_agent.app.forge_intent_risk as fir  # noqa: E402

DEMANDE = {"tools": [{"name": "delete_directory", "arguments": {}}]}


def _faux_embed(textes):
    autres = {e for c, ex in fir.RISK_CATEGORIES.items() if c != "DESTRUCTIVE" for e in ex}
    autres -= set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
    return [[0.0, 1.0] if t in autres else [1.0, 0.0] for t in textes]


def _brancher(monkeypatch, fn):
    """22/11 : le garde passe par :8099 (bge-m3). fn(textes) rend des vecteurs 2D, projetes en EMBED_DIM."""
    def _call(textes, timeout=60.0):
        v = fn(textes)
        return None if not v else [list(x) + [0.0] * (fir.EMBED_DIM - len(x)) for x in v]

    monkeypatch.setattr(rt, "_llama8099_call", _call)


_GET_EMBED_REEL = emb.get_embed


@pytest.fixture(autouse=True)
def _isolation(monkeypatch):
    monkeypatch.setattr(fir, "get_static_embedder", lambda: (None, "absent", "test"))
    _brancher(monkeypatch, _faux_embed)
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()
    yield
    fir.EXAMPLE_VECS.clear()
    fir.stats_reset()


def test_stats_initiales_nulles():
    s = fir.stats()
    assert s["calls_total"] == 0 and s["hit"] == 0 and s["miss"] == 0
    assert s["backend_last"] is None
    # 22/11 : plus d'« env_npu » (le garde n'appelle plus la voie NPU) ; backend effectif = llama8099.
    assert s["backend_counts"] == {"llama8099": 0, "none": 0}


def test_hit_plus_miss_egale_appels():
    fir.evaluate_intent(DEMANDE)
    fir.evaluate_intent(DEMANDE)
    s = fir.stats()
    assert s["calls_total"] == 2
    assert (s["miss"], s["hit"]) == (1, 1)
    assert s["hit"] + s["miss"] == s["calls_total"]
    assert s["backend_counts"]["llama8099"] == 2
    assert s["backend_last"] == "llama8099"
    assert s["latency_ms_total"] >= 0.0


def test_backend_none_si_embed_echoue(monkeypatch):
    _brancher(monkeypatch, lambda t: None)
    r = fir.evaluate_intent(DEMANDE)
    # 22/11 : plus de « error » (les appelants le laissaient passer) -> repli lexical, delete_directory bloque.
    assert r["status"] == "requires_negotiation" and r["mode"] == "LEXICAL_DEGRADE", r
    s = fir.stats()
    assert s["degrade"] == 1
    assert s["calls_total"] == 1
    assert s["backend_counts"]["none"] == 1 and s["backend_last"] == "none"


def test_verdict_inchange():
    r = fir.evaluate_intent(DEMANDE)
    assert r["status"] == "requires_negotiation"


def test_stats_renvoie_une_copie():
    fir.stats()["backend_counts"]["llama8099"] = 99
    assert fir.stats()["backend_counts"]["llama8099"] == 0


def test_libelle_inattendu_ne_casse_pas_le_garde(monkeypatch):
    # Rouge du 22/11 (d905e82d8) : un libelle de backend hors table levait KeyError DANS evaluate_intent --
    # le compteur faisait tomber le garde immunite. Un instrument de mesure ne casse jamais ce qu'il mesure.
    monkeypatch.setattr(fir, "EMBED_BACKEND", "inattendu")
    assert fir.evaluate_intent(DEMANDE)["status"] == "requires_negotiation"
    assert fir.stats()["backend_counts"]["inattendu"] == 1


def test_get_embed_reel_dit_env_npu_pas_npu(monkeypatch):
    monkeypatch.setattr(emb, "embed_via_probe", lambda t: [[1.0, 0.0]])
    assert _GET_EMBED_REEL(["x"]) == [[1.0, 0.0]]
    assert emb.LAST_EMBED_BACKEND == "env_npu"

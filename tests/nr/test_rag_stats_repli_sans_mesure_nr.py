# -*- coding: utf-8 -*-
"""NR - /api/rag/stats ne pretend jamais une mesure qu'il n'a pas faite (revue du 13/11).

Le repli sans instantane health annoncait « comptage direct », age_s 0, alors que _rag_db_stats ne mesure plus rien
en ligne (balayage interdit). Et une erreur rendait total=0, no_embedding=0 : une base VIDE, au lieu d'INCONNU.
"""
import asyncio
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

WR = pytest.importorskip("app.web_hub.wired_routes", reason="webhub non importable")

_STUB = {"total": None, "no_embedding": None, "tiktoken_ok": True, "domains": [],
         "motif": "non mesure en ligne (balayage interdit)"}


def _corps(monkeypatch, instantane, direct):
    monkeypatch.setattr(WR, "_rag_stats_instantane", instantane)
    monkeypatch.setattr(WR, "_rag_db_stats", direct)
    return json.loads(asyncio.run(WR.rag_stats()).body)


def test_le_repli_dit_qu_il_n_a_rien_mesure(monkeypatch):
    c = _corps(monkeypatch, lambda: None, lambda: dict(_STUB))
    assert c["age_s"] is None
    assert "comptage" not in c["source"] and "aucune mesure" in c["source"]
    assert c["total"] is None and c["motif"]


def test_une_erreur_n_est_pas_une_base_vide(monkeypatch):
    def casse():
        raise OSError("disque")

    c = _corps(monkeypatch, casse, lambda: dict(_STUB))
    assert c["total"] is None and c["no_embedding"] is None, "une erreur ne vaut pas zero chunk"
    assert c.get("motif") == "non mesure (erreur de lecture)", "la page doit afficher « non mesure », pas 0"
    assert "OSError" in c["error"]

from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch

from app import forge_health


def test_get_vitals_exposes_npu_counters_blocks():
    forge_health._vitals_cache = {}
    forge_health._vitals_ts = 0.0

    # Faux modules DEJA charges, sous des noms quelconques : le bilan les trouve par sys.modules (b93198034).
    fake_ir = MagicMock()
    fake_ir._router.stats.return_value = {"embed": {"hit": 3, "miss": 1, "calls_total": 4}}

    fake_risk = MagicMock()
    fake_risk.stats.return_value = {"calls": 5, "backend_counts": {"env_npu": 5}}

    fake_rag = MagicMock()
    fake_rag.RAGEngine.rerank_stats.return_value = {"calls": 2, "backend_counts": {"cpu": 2}}

    propres = {n: m for n, m in sys.modules.items()
               if n.rsplit(".", 1)[-1] not in ("intent_router", "forge_intent_risk", "forge_rag_engine")}
    propres.update({"nokido_agent.app.services.intent_router": fake_ir, "forge_intent_risk": fake_risk,
                    "app.forge_rag_engine": fake_rag})
    with patch.dict(sys.modules, propres, clear=True):
        vitals = forge_health.get_vitals()

    assert "npu_counters" in vitals
    nc = vitals["npu_counters"]
    assert "process_started_at" in nc and nc["process_started_at"]
    assert "zéro" in nc["note"].lower() or "restart" in nc["note"].lower() or "redémarrage" in nc["note"].lower()
    assert nc["embed"] == {"hit": 3, "miss": 1, "calls_total": 4}
    assert nc["risk"] == {"calls": 5, "backend_counts": {"env_npu": 5}}
    assert nc["rag"] == {"calls": 2, "backend_counts": {"cpu": 2}}


def test_npu_counters_missing_module_is_illisible_not_zero():
    # Aucun module du trio charge, sous AUCUN nom (un None dans sys.modules ne suffisait pas : la copie
    # `nokido_agent.app.*` restait visible et rendait des zeros).
    propres = {n: m for n, m in sys.modules.items()
               if n.rsplit(".", 1)[-1] not in ("intent_router", "forge_intent_risk", "forge_rag_engine")}
    with patch.dict(sys.modules, propres, clear=True):
        nc = forge_health._npu_counters()

    for key in ("embed", "risk", "rag"):
        assert isinstance(nc[key], dict)
        assert "ILLISIBLE" in nc[key]
        assert nc[key]["ILLISIBLE"]
        assert nc[key] != 0

from __future__ import annotations

import time
from types import SimpleNamespace
from unittest.mock import patch

from nokido_agent.app import forge_resource_manager as rm
from nokido_agent.app import forge_sandbox_exec as sbx


def test_ollama_load_without_intent_is_flagged_and_counted():
    rm._OLLAMA_INTENTS.clear()
    rm._OLLAMA_UNINTENDED_LOADS = 0
    fake_models = [{"name": "laforge-qwen:latest", "size_gb": 1.17, "until": "2026-11-23T22:42:00Z"}]
    with patch.object(rm, "ollama_loaded_models", return_value=fake_models):
        view = rm.list_loaded_models_with_intent()
    assert view["unintended_loads"] == 1
    assert len(view["models"]) == 1
    assert view["models"][0]["intent_declared"] is False
    assert view["models"][0]["caller"] is None


def test_ollama_load_with_declared_intent_exposes_caller_reason_expiry():
    rm._OLLAMA_INTENTS.clear()
    rm.declare_ollama_intent("laforge-qwen", caller_id="test_runner.py", reason="nr_check", keep_alive_s=120.0)
    fake_models = [{"name": "laforge-qwen:latest", "size_gb": 1.17, "until": "2026-11-23T22:42:00Z"}]
    with patch.object(rm, "ollama_loaded_models", return_value=fake_models):
        view = rm.list_loaded_models_with_intent()
    m = view["models"][0]
    assert m["intent_declared"] is True
    assert m["caller"] == "test_runner.py"
    assert m["reason"] == "nr_check"
    assert m["expiry"] is not None


def test_stale_ram_92_vs_fresh_psutil_66_does_not_throttle():
    stale_snap = {
        "ts": time.time() - 120.0,
        "ram_pct": 92.8,
        "cpu_pct": 10.0,
        "disk_pct": 50.0,
        "gpu_pct": 5.0,
        "tdr_recent": 0,
    }
    with patch.object(rm, "get_snapshot", return_value=stale_snap), \
         patch("psutil.virtual_memory", return_value=SimpleNamespace(percent=66.0)):
        val, src, desaccord = rm.fresh_ram_pct(stale_snap)
        assert val == 66.0
        assert src == "direct_psutil_fresh"
        assert desaccord is True
        assert rm.should_throttle() is False


def test_read_only_perception_probes_are_exempt():
    assert sbx._is_light_probe("tasklist") is True
    assert sbx._is_light_probe("netstat -ano") is True

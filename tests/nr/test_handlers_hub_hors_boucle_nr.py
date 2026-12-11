"""NR : _handle_run_brut execute admettre_lancement hors de la boucle asyncio."""
from __future__ import annotations

import asyncio
import json
import threading

import pytest

from nokido_agent.app import forge_job_runner, forge_lane_admission
from nokido_agent.app.forge_mcp_registry import ToolRegistry


@pytest.mark.asyncio
async def test_handle_run_brut_hors_boucle(monkeypatch):
    """admettre_lancement doit tourner dans un thread (via asyncio.to_thread), pas sur la boucle."""
    loop_thread_id = threading.get_ident()
    appel_thread_ids: list[int] = []

    # 10/12 : signature de admettre_lancement (rss_cap_mb transmis par les deux voies, ca2ec3fcf CI-RAM-ADMISSION-004)
    def _fake_admettre(script, online=False, lane="", rss_cap_mb=None):
        appel_thread_ids.append(threading.get_ident())
        return {"ok": True, "lane": ""}

    def _fake_launch_job(*args, **kwargs):
        return {"ok": True, "job_id": "job_nr_test", "lane": ""}

    def _fake_acquire(lane, job_id):
        return None

    try:
        monkeypatch.setattr(forge_job_runner, "admettre_lancement", _fake_admettre)
        monkeypatch.setattr(forge_job_runner, "launch_job", _fake_launch_job)
        monkeypatch.setattr(forge_lane_admission, "acquire", _fake_acquire)

        reg = ToolRegistry()
        raw = await reg._handle_run_brut(
            {"action": "run_job", "script": "tools/dummy.py"},
            agent="TEST",
            ring=1,
        )
        res = json.loads(raw)
        assert res.get("ok") is True
        assert appel_thread_ids, "admettre_lancement n'a pas ete appele"
        assert appel_thread_ids[0] != loop_thread_id, (
            "admettre_lancement a tourne sur le thread de la boucle asyncio"
        )
    finally:
        monkeypatch.undo()

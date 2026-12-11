"""NR — Émission d'événements postal_* sur le swarm bus pour les trames M2M."""
from __future__ import annotations

import asyncio
import json
import queue
from unittest.mock import patch

from nokido_agent.app.forge_message_frame import (
    InboxRegistry,
    make_reply_frame,
    make_task_frame,
)
from nokido_agent.app import forge_swarm_bus


def test_trame_m2m_emet_postal_queued_delivered_acked():
    # 23/11 (revue Claude) : subscribe() rend une FILE de lignes JSON (pas de callback ni de topic=) ;
    # on la vide et on filtre topic=postal.
    events: list[dict] = []
    q = forge_swarm_bus.subscribe()

    def _vider():
        while True:
            try:
                ev = json.loads(q.get_nowait())
            except queue.Empty:
                return
            if ev.get("topic") == "postal" and ev not in events:
                events.append(ev)

    try:
        reg = InboxRegistry()
        frame = make_task_frame(
            to_agent="agt_claude",
            action="task",
            parameters={"x": 1},
            from_agent="agt_laforge",
            text="Test trame M2M",
        )
        assert reg.push(frame) is True
        _vider()

        queued = [e for e in events if e.get("kind") == "postal_queued" and e["data"]["id"] == frame.frame_id]
        assert len(queued) == 1
        data_q = queued[0]["data"]
        assert data_q["id"] == frame.frame_id
        assert data_q["de"] == "agt_laforge"
        assert data_q["a"] == "agt_claude"
        assert data_q["status"] == "queued"
        assert len(data_q["sujet"]) <= 200
        assert "Test trame M2M" not in json.dumps(data_q), "le texte libre d'une trame ne sort pas sur la page"

        popped = asyncio.run(reg.pop("agt_claude", timeout=1.0))
        assert popped is not None
        _vider()

        delivered = [e for e in events if e.get("kind") == "postal_delivered" and e["data"]["id"] == frame.frame_id]
        assert len(delivered) == 1
        assert delivered[0]["data"]["id"] == frame.frame_id
        assert delivered[0]["data"]["status"] == "delivered"

        make_reply_frame(frame, result={"ok": True})
        _vider()
        acked = [e for e in events if e.get("kind") == "postal_acked" and e["data"]["id"] == frame.frame_id]
        assert len(acked) == 1
        assert acked[0]["data"]["id"] == frame.frame_id
        assert acked[0]["data"]["status"] == "acked"
    finally:
        forge_swarm_bus.unsubscribe(q)


def test_trame_m2m_emission_best_effort_sans_exception():
    reg = InboxRegistry()
    frame = make_task_frame(
        to_agent="agt_gemini",
        action="task",
        parameters={},
        from_agent="agt_laforge",
        text="Test best effort",
    )
    with patch("nokido_agent.app.forge_postal._emit", side_effect=RuntimeError("bus down")):
        assert reg.push(frame) is True
        popped = asyncio.run(reg.pop("agt_gemini", timeout=1.0))
        assert popped is not None
        reply = make_reply_frame(frame, result={})
        assert reply.action == "reply"

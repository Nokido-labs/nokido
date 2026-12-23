"""NR BUS-C01 branchement : l'outil hub `event` admet au bus central quand `channel` est donne.

Identite = (agent, ring) fournis par le dispatch du hub (prouves par le transport), jamais un champ du message ;
surface MCP = HYPOTHESIS. Sans `channel`, l'EventBus legacy reste inchange (appelants existants, ex. forge_dispatchers).
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE.parent), str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_critical_events as fce  # noqa: E402  meme module que le handler
from nokido_agent.app.forge_mcp_registry import ToolRegistry  # noqa: E402


@pytest.fixture(autouse=True)
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical_events.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False)


def _publier(args, agent="ANTIGRAVITY", ring=3, soi=None):
    soi = soi or SimpleNamespace()
    return asyncio.run(ToolRegistry.handle_event_publish(soi, args, agent, ring))


def test_channel_admet_au_journal_identite_du_dispatch():
    r = json.loads(_publier({"action": "publish", "channel": "EVENTS", "kind": "CLAIM", "payload": {"x": 1}}))
    assert r["ack"] is True and r["seq"] > 0
    (ev,) = fce.lire_journal(apres_seq=r["seq"] - 1, limit=1)
    assert ev["producer"] == "ANTIGRAVITY" and ev["epistemic"] == "HYPOTHESIS" and ev["payload"] == {"x": 1}


def test_producer_dans_le_message_refuse():
    r = json.loads(_publier({"action": "publish", "channel": "EVENTS", "kind": "CLAIM", "producer": "owner"}))
    assert r["ack"] is False and r["code"] == "BUS_ERR_CHAMP_INTERDIT"


def test_ring_du_dispatch_fait_foi():
    r = json.loads(_publier({"action": "publish", "channel": "EVENTS", "kind": "CLAIM"}, ring=4))
    assert r["code"] == "BUS_ERR_RING"


def test_sans_channel_legacy_inchange():
    appels = []
    bus = SimpleNamespace(publish=lambda **k: appels.append(k) or "evt-1")
    r = _publier({"action": "publish", "topic": "t", "kind": "info", "data": {}}, soi=SimpleNamespace(_event_bus=bus))
    assert r == "OK published evt-1" and appels[0]["agent"] == "ANTIGRAVITY"
    assert fce.lire_journal() == []


def test_history_channel_relit_le_journal_par_seq():
    a = json.loads(_publier({"action": "publish", "channel": "EVENTS", "kind": "CLAIM"}))
    _publier({"action": "publish", "channel": "EVENTS", "kind": "NEED_GROUND"})
    r = json.loads(asyncio.run(ToolRegistry.handle_event(
        SimpleNamespace(handle_event_publish=None), {"action": "history", "channel": "EVENTS", "apres_seq": a["seq"]},
        "ANTIGRAVITY", 3)))
    assert [e["kind"] for e in r["evenements"]] == ["NEED_GROUND"]


def test_schema_expose_channel():
    outils = {t["name"]: t for t in ToolRegistry._raw_tool_catalog(SimpleNamespace())}
    props = outils["event"]["inputSchema"]["properties"]
    assert props["channel"] == {"type": "string", "enum": ["EVENTS", "STATE", "CONTROL", "TELEMETRY"]}

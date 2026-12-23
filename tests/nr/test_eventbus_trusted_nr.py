# -*- coding: utf-8 -*-
"""NR — EventBus.publish porte trusted et signature_ok (constat N1, audit 18/12).

Tests hermetiques : REPLAY_LOG, STATE_FILE, LOCK_FILE rediriges vers tmp_path,
coffre jamais lu (cle_integrite_hmac monkeypatchee).
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime

import pytest

from nokido_agent.app import forge_secrets, forge_state_manager


@pytest.fixture
def isolated_bus(tmp_path, monkeypatch):
    """Cree un EventBus totalement isole (tmp_path, sans lecture du coffre)."""
    state_file = tmp_path / "bridge_state.json"
    lock_file = tmp_path / "bridge_state.json.lock"
    replay_log = tmp_path / "event_bus_replay.jsonl"

    monkeypatch.setattr(forge_state_manager, "STATE_FILE", state_file)
    monkeypatch.setattr(forge_state_manager, "LOCK_FILE", lock_file)
    monkeypatch.setattr(forge_state_manager, "REPLAY_LOG", replay_log)
    monkeypatch.delenv("LAFORGE_ENV", raising=False)
    monkeypatch.setattr(
        forge_secrets,
        "cle_integrite_hmac",
        lambda _get_secret=None: b"cle-test-nr-eventbus-trusted",
    )

    state_mgr = forge_state_manager.StateManager(state_path=state_file, lock_path=lock_file)
    bus = forge_state_manager.EventBus(state_mgr)
    return bus, state_mgr, replay_log


def test_eventbus_publish_trusted_true_sets_flag(isolated_bus):
    """Positif : trusted=True -> event['trusted'] is True (subscriber, history, replay)."""
    bus, _state_mgr, replay_log = isolated_bus
    received = []
    bus.subscribe("system.test", lambda evt: received.append(evt))

    evt_id = bus.publish(
        topic="system.test",
        kind="info",
        data={"ok": True},
        agent="HUB",
        trusted=True,
    )

    assert isinstance(evt_id, str) and evt_id.startswith("evt_")
    assert len(received) == 1
    assert received[0]["trusted"] is True
    assert received[0]["signature_ok"] is False

    hist = bus.history(["system.test"])
    assert len(hist) == 1
    assert hist[0]["id"] == evt_id
    assert hist[0]["trusted"] is True
    assert hist[0]["signature_ok"] is False

    lines = [json.loads(line) for line in replay_log.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1
    assert lines[0]["trusted"] is True
    assert lines[0]["signature_ok"] is False


def test_eventbus_publish_untrusted_no_sig_published_hors_prod(isolated_bus):
    """Negatif : trusted=False, sig absente -> trusted=False, signature_ok=False, publie hors prod."""
    bus, _state_mgr, replay_log = isolated_bus
    received = []
    bus.subscribe("system.deno", lambda evt: received.append(evt))

    evt_id = bus.publish(
        topic="system.deno",
        kind="info",
        data={"msg": "anonyme"},
        agent="LOOPBACK_ANONYME",
        trusted=False,
    )

    assert isinstance(evt_id, str) and evt_id.startswith("evt_")
    assert len(received) == 1
    assert received[0]["trusted"] is False
    assert received[0]["signature_ok"] is False

    hist = bus.history(["system.deno"])
    assert len(hist) == 1
    assert hist[0]["trusted"] is False
    assert hist[0]["signature_ok"] is False

    lines = [json.loads(line) for line in replay_log.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1
    assert lines[0]["trusted"] is False
    assert lines[0]["signature_ok"] is False


def test_eventbus_publish_valid_signature_sets_signature_ok_true(isolated_bus, monkeypatch):
    """Signature HMAC valide -> signature_ok is True."""
    bus, _state_mgr, _replay_log = isolated_bus
    fixed_id = "evt_20261218T120000_abcd"
    fixed_dt = datetime(2026, 12, 18, 12, 0, 0)

    class _FixedDatetime:
        @staticmethod
        def utcnow():
            return fixed_dt

    monkeypatch.setattr(bus, "_generate_id", lambda: fixed_id)
    monkeypatch.setattr(forge_state_manager, "datetime", _FixedDatetime)

    msg = f"{fixed_id}|{fixed_dt.isoformat()}|system.signed|AGENT_X|info".encode()
    valid_sig = hmac.new(bus.hmac_key, msg, hashlib.sha256).hexdigest()

    evt_id = bus.publish(
        topic="system.signed",
        kind="info",
        data={"signed": True},
        agent="AGENT_X",
        sig=valid_sig,
        trusted=False,
    )

    assert evt_id == fixed_id
    hist = bus.history(["system.signed"])
    assert len(hist) == 1
    assert hist[0]["trusted"] is False
    assert hist[0]["signature_ok"] is True


def test_eventbus_replay_log_legacy_line_without_trusted_key(isolated_bus):
    """Compatibilite historique : ligne ancienne sans trusted/signature_ok relue sans erreur."""
    _bus, state_mgr, replay_log = isolated_bus
    legacy_event = {
        "id": "evt_20260101T000000_0001",
        "topic": "legacy.topic",
        "ts": "2026-01-01T00:00:00",
        "agent": "LEGACY_AGENT",
        "kind": "info",
        "data": {"v": 1},
        "corr_id": None,
        "parent_id": None,
    }
    replay_log.write_text(json.dumps(legacy_event) + "\n", encoding="utf-8")

    reloaded_bus = forge_state_manager.EventBus(state_mgr)
    hist = reloaded_bus.history(["legacy.topic"])

    assert len(hist) == 1
    assert hist[0]["id"] == legacy_event["id"]
    assert "trusted" not in hist[0]
    assert "signature_ok" not in hist[0]

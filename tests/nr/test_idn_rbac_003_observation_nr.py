"""Tests NR pour IDN-RBAC-003 : observation puis armement sur nokido_mcp_server et mcp_bridge."""

from __future__ import annotations

import importlib
import json
import logging
from pathlib import Path

import pytest


def _load_nokido_mcp_server():
    return importlib.import_module("tools.nokido_mcp_server")


def _load_mcp_bridge():
    return importlib.import_module("app.mcp_bridge")


def test_nokido_mcp_server_observation_sans_laforge_ring(caplog):
    """(a) LAFORGE_RING absent -> ring effectif 0 en observation + log WARNING."""
    mod = _load_nokido_mcp_server()
    with caplog.at_level(logging.WARNING, logger=mod.logger.name):
        ring_app, ring_cible, motif = mod._calc_ring({})
        ring = mod._resolve_ring({})
    assert (ring_app, ring_cible, motif) == (0, 4, "sans_LAFORGE_RING")
    assert ring == 0
    assert any(
        "[IDN-RBAC-003 observation] aurait plafonne au ring 4 : lanceur=" in rec.message
        for rec in caplog.records
    )


def test_nokido_mcp_server_laforge_ring_pose_sans_log(caplog):
    """(b) LAFORGE_RING pose -> ring respecte et aucun enregistrement WARNING."""
    mod = _load_nokido_mcp_server()
    with caplog.at_level(logging.WARNING, logger=mod.logger.name):
        ring_app, ring_cible, motif = mod._calc_ring({"LAFORGE_RING": "2"})
        ring = mod._resolve_ring({"LAFORGE_RING": "2"})
    assert (ring_app, ring_cible, motif) == (2, 2, "LAFORGE_RING")
    assert ring == 2
    assert not any("[IDN-RBAC-003 observation]" in rec.message for rec in caplog.records)


def test_nokido_mcp_server_arme_sans_laforge_ring(caplog):
    """(c) NOKIDO_IDN_RBAC_003_ARME=1 et LAFORGE_RING absent -> ring 4."""
    mod = _load_nokido_mcp_server()
    env = {"NOKIDO_IDN_RBAC_003_ARME": "1"}
    with caplog.at_level(logging.WARNING, logger=mod.logger.name):
        ring_app, ring_cible, motif = mod._calc_ring(env)
        ring = mod._resolve_ring(env)
    assert (ring_app, ring_cible, motif) == (4, 4, "sans_LAFORGE_RING")
    assert ring == 4


def test_mcp_bridge_agent_absent_observation_et_arme(tmp_path: Path, caplog):
    """(d) mcp_bridge : agent sans entree -> log observation + ring 2 ; arme -> ring 4."""
    mod = _load_mcp_bridge()
    identities = tmp_path / "agent_identities.json"
    identities.write_text(json.dumps({"version": 1, "agents": {"CLAUDE_CLI": {"ring": 1}}}), encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger=mod.logger.name):
        ring_app, ring_cible, motif = mod._calc_ring({}, agent="UNKNOWN", identities_path=identities)
        ring_obs = mod._resolve_ring({}, agent="UNKNOWN", identities_path=identities)
    assert (ring_app, ring_cible, motif) == (2, 4, "identite_absente")
    assert ring_obs == 2
    assert any(
        "[IDN-RBAC-003 observation] aurait derive ring 4 au lieu de 2" in rec.message
        for rec in caplog.records
    )

    caplog.clear()
    ring_arme = mod._resolve_ring({"NOKIDO_IDN_RBAC_003_ARME": "1"}, agent="UNKNOWN", identities_path=identities)
    assert ring_arme == 4

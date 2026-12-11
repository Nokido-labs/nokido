"""NR : /anatomy trafic reel par organe, sans faux trafic de sondes."""

import time
from unittest.mock import patch

from nokido_agent.app import forge_anatomy_state as fas


def test_sonde_sante_exclue_du_trafic_netcfg():
    now = time.time()
    fake_spans = [
        {"ts": now, "action": "netcfg", "target": "/"},
        {"ts": now, "action": "GET /health", "target": "/health"},
        {"ts": now, "action": "get_mode", "target": "tray"},
    ]
    with (
        patch("nokido_agent.app.forge_audit_log.query_recent", return_value=fake_spans),
        patch("nokido_agent.app.forge_network_logger.net_history", return_value=[]),
    ):
        compte = fas._trafic_par_organe(120, fas._ORGAN_LAYOUT)

    assert compte.get("netcfg", 0) == 0
    assert compte.get("_sondes") == 3


def test_net_history_outil_vers_organe_et_non_mappes():
    now = time.time()
    fake_net = [
        {"ts": now, "tool": "rag"},
        {"ts": now, "tool": "ask"},
        {"ts": now, "tool": "outil_inconnu_xyz"},
    ]
    with (
        patch("nokido_agent.app.forge_audit_log.query_recent", return_value=[]),
        patch("nokido_agent.app.forge_network_logger.net_history", return_value=fake_net),
    ):
        compte = fas._trafic_par_organe(120, fas._ORGAN_LAYOUT)

    assert compte.get("rag_cortex") == 1
    assert compte.get("llm_router") == 1
    assert compte.get("_non_mappes") == 1

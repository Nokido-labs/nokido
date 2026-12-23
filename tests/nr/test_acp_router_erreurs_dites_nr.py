"""NR : les deux chemins except KeyError de forge_acp_router (ouvrir, purger) tracent en debug."""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import forge_acp_router  # noqa: E402


def _make_router(tmp_path):
    return forge_acp_router.ACPRouter(
        log_dir=tmp_path,
        route=lambda _agent: str(tmp_path),
        cmd_factory=lambda _agent, _cwd: ["echo"],
        permission_policy=lambda _params: {"outcome": {"outcome": "cancelled"}},
        horloge=lambda: 1000.0,
    )


def test_ouvrir_except_keyerror_trace_debug(tmp_path, caplog):
    router = _make_router(tmp_path)
    cli = MagicMock()
    cli.initialize.return_value = {}
    cli.request.return_value = {"sessionId": "acp-1"}
    router._creer_client = lambda _sid, _agent, _cwd: cli

    def _envoyer_echoue(*_args, **_kwargs):
        raise RuntimeError("boom")

    router.envoyer = _envoyer_echoue
    router._fermer_reel = MagicMock(side_effect=KeyError("deja fermee"))

    with caplog.at_level(logging.DEBUG, logger="tools.forge_acp_router"):
        with pytest.raises(RuntimeError, match="boom"):
            router.ouvrir("claude", cwd=str(tmp_path), prompt_initial="ping", isolee=True)

    assert any("deja fermee (echec d'ouverture)" in rec.message for rec in caplog.records)


def test_purger_except_keyerror_trace_debug(tmp_path, caplog):
    router = _make_router(tmp_path)
    router._sessions["s1"] = {
        "libre": True,
        "dernier": 0.0,
    }
    router._fermer_reel = MagicMock(side_effect=KeyError("deja fermee"))

    with caplog.at_level(logging.DEBUG, logger="tools.forge_acp_router"):
        fermes = router.purger(maintenant=10000.0)

    assert fermes == []
    assert any("deja fermee (purge)" in rec.message for rec in caplog.records)

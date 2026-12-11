"""NR: normalisation canonique AGY -> ANTIGRAVITY dans forge_git_gate._agent()."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_git_gate  # noqa: E402


_AGENT_ENV_VARS = (
    "LAFORGE_AGENT",
    "FORGE_AGENT_NAME",
    "LAFORGE_AGENT_NAME",
    "ANTIGRAVITY_AGENT",
    "GEMINI_CLI",
)


def _clear_agent_env(monkeypatch) -> None:
    for var in _AGENT_ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def test_agy_normalise_en_antigravity(monkeypatch) -> None:
    _clear_agent_env(monkeypatch)
    monkeypatch.setenv("LAFORGE_AGENT", "AGY")
    agent = forge_git_gate._agent()
    assert agent == "ANTIGRAVITY"
    channel = forge_git_gate._CHANNEL.get(agent, "UNKNOWN")
    assert f"{agent}|{channel}" == "ANTIGRAVITY|GEMINI_OAUTH"


def test_antigravity_inchange(monkeypatch) -> None:
    _clear_agent_env(monkeypatch)
    monkeypatch.setenv("LAFORGE_AGENT", "ANTIGRAVITY")
    agent = forge_git_gate._agent()
    assert agent == "ANTIGRAVITY"
    channel = forge_git_gate._CHANNEL.get(agent, "UNKNOWN")
    assert f"{agent}|{channel}" == "ANTIGRAVITY|GEMINI_OAUTH"


def test_autre_identite_inchangee(monkeypatch) -> None:
    _clear_agent_env(monkeypatch)
    monkeypatch.setenv("LAFORGE_AGENT", "OPENCODE_GPTOSS")
    assert forge_git_gate._agent() == "OPENCODE_GPTOSS"


def test_agent_absent_rend_unknown(monkeypatch, tmp_path) -> None:
    _clear_agent_env(monkeypatch)
    monkeypatch.setattr(forge_git_gate, "ROOT", tmp_path)
    empty_cp = subprocess.CompletedProcess(args=["git"], returncode=0, stdout="", stderr="")
    with patch.object(forge_git_gate.subprocess, "run", return_value=empty_cp):
        assert forge_git_gate._agent() == "UNKNOWN"


def test_agy_reste_accepte_dans_channel() -> None:
    assert forge_git_gate._CHANNEL.get("AGY") == "GEMINI_OAUTH"
    assert forge_git_gate.AGY_ALIAS.get("AGY") == "ANTIGRAVITY"

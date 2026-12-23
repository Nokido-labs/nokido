"""NR : Interrupteur global api_claude_interdite (DISABLED_BY_POLICY)."""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import pytest

from nokido_agent.app import forge_cli_harness as fch
from nokido_agent.app import forge_secrets as fs
from nokido_agent.app import forge_tokenizer as ft
from nokido_agent.app.forge_agent_proxy import ClaudeAgentSDK, ClaudeCLI
from nokido_agent.tools import evolutionary_engine as ee
from nokido_agent.tools import nokido_claude as nc
from nokido_agent.tools import start_litellm_proxy as slp


# Lent par nature : depasser les 30 s de la CI tue le bloc entier (22/12, job_565e3d862ae7).
pytestmark = pytest.mark.timeout(120)


def _set_cfg(monkeypatch, tmp_path, payload):
    cfg_path = tmp_path / "claude_headless.json"
    if payload is not None:
        cfg_path.write_text(
            payload if isinstance(payload, str) else json.dumps(payload),
            encoding="utf-8",
        )
    monkeypatch.setattr(fch, "_CONFIG_CLAUDE_HEADLESS", cfg_path)
    return cfg_path


def test_api_claude_interdite_fail_closed(monkeypatch, tmp_path):
    # Fichier absent -> interdit (True)
    _set_cfg(monkeypatch, tmp_path, None)
    assert fch.api_claude_interdite() is True

    # Fichier illisible / JSON invalide -> interdit (True)
    _set_cfg(monkeypatch, tmp_path, "{invalid json")
    assert fch.api_claude_interdite() is True

    # Cle absente -> interdit (True)
    _set_cfg(monkeypatch, tmp_path, {"repli_connexion_max": False})
    assert fch.api_claude_interdite() is True

    # Cle explicitement True -> interdit (True)
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": True})
    assert fch.api_claude_interdite() is True

    # Seul False explicite autorise
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": False})
    assert fch.api_claude_interdite() is False


def test_get_secret_refuse_cles_anthropic(monkeypatch, tmp_path):
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": True})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake-000")
    monkeypatch.setenv("ANTHROPIC_API_KEY_ORG", "sk-ant-fake-org-000")

    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_ORG"):
        with pytest.raises(fs.PolicyDisabledError, match="DISABLED_BY_POLICY"):
            fs.get_secret(key)


def test_evolutionary_engine_refuse(monkeypatch, tmp_path):
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": True})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake-000")
    with pytest.raises(fs.PolicyDisabledError, match="DISABLED_BY_POLICY"):
        ee.MultiLLMBridge._call_claude("hello", 0.0, False, "")


def test_forge_tokenizer_repli_local_sans_api(monkeypatch, tmp_path):
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": True})

    def _boom(_key):
        raise AssertionError("get_secret ne doit pas etre appele quand api_claude_interdite=True")

    monkeypatch.setattr(ft, "get_secret", _boom)
    n = ft._count_anthropic("hello world", model="claude-3-5-sonnet-latest", online=True)
    assert isinstance(n, int) and n > 0


def test_nokido_claude_environnement_refuse(monkeypatch, tmp_path):
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": True})
    with pytest.raises(fs.PolicyDisabledError, match="DISABLED_BY_POLICY"):
        nc.environnement({})


def test_harness_claude_api_refuse(monkeypatch, tmp_path):
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": True})
    with pytest.raises(fch.SecretObligatoireAbsent, match="DISABLED_BY_POLICY"):
        fch._verifier_cle_api_obligatoire("claude_api", {"ANTHROPIC_API_KEY": "sk-ant-fake-000"})


def test_litellm_proxy_skip_anthropic_key(monkeypatch, tmp_path):
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": True})
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    fake_win32cred = SimpleNamespace(
        CRED_TYPE_GENERIC=1,
        CredRead=lambda variant, _t: {"CredentialBlob": "sk-ant-fake-000".encode("utf-16-le")},
    )
    monkeypatch.setitem(sys.modules, "win32cred", fake_win32cred)

    loaded = slp.load_keys()
    assert "ANTHROPIC_API_KEY" not in loaded


def test_oauth_surfaces_non_bloquees(monkeypatch, tmp_path):
    _set_cfg(monkeypatch, tmp_path, {"api_claude_interdite": True})
    # claude_abo n'est pas bloque par _verifier_cle_api_obligatoire
    fch._verifier_cle_api_obligatoire("claude_abo", {})
    # ClaudeAgentSDK et ClaudeCLI n'utilisent pas de cle API
    assert ClaudeAgentSDK.api_key_env is None
    assert ClaudeCLI.api_key_env is None

# -*- coding: utf-8 -*-
"""NR pour la surface CLAUDE_HEADLESS_OAUTH (harness claude_abo + executeur --agent CLAUDE_HEADLESS_OAUTH)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT / "app"), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_cli_harness as harness  # noqa: E402
import forge_palier_effort as palier  # noqa: E402
import forge_task_executor as executor  # noqa: E402


def test_claude_abo_env_sans_anthropic_meme_si_lanceur_en_porte(monkeypatch, tmp_path):
    """(a) L'env de l'enfant claude_abo ne contient aucune variable ANTHROPIC_* ni CLAUDE_API_KEY."""
    profil_dir = tmp_path / "claude_exec"
    profil_dir.mkdir()
    cfg = tmp_path / "claude_headless.json"
    cfg.write_text(json.dumps({"profil_connexion_max": str(profil_dir)}), encoding="utf-8")

    monkeypatch.setattr(harness, "_CONFIG_CLAUDE_HEADLESS", cfg)
    monkeypatch.setattr(harness, "jeton_mcp", lambda _agent: {"FORGE_TOKEN_CLAUDE_HEADLESS": "tok-mcp"})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret-lanceur")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "oauth-lanceur")
    monkeypatch.setenv("CLAUDE_API_KEY", "sk-claude-lanceur")

    h = harness.harness_for("claude_abo", args=["-p", "ping"], binaire="claude")
    assert h._b.env.get("CLAUDE_CONFIG_DIR") == str(profil_dir)
    assert not any(k.startswith("ANTHROPIC_") for k in h._b.env)
    assert "CLAUDE_API_KEY" not in h._b.env


def test_claude_abo_profil_absent_refus(monkeypatch, tmp_path):
    """(d) Profil absent ou illisible -> SecretObligatoireAbsent, jamais de repli silencieux."""
    cfg_absente = tmp_path / "inexistant.json"
    monkeypatch.setattr(harness, "_CONFIG_CLAUDE_HEADLESS", cfg_absente)
    monkeypatch.setattr(harness, "jeton_mcp", lambda _agent: {})

    with pytest.raises(harness.SecretObligatoireAbsent):
        harness.harness_for("claude_abo", args=["-p", "ping"], binaire="claude")


def test_args_claude_oauth_setting_sources_user_sans_bare(tmp_path):
    """(b) _args_claude(oauth=True) utilise --setting-sources user et jamais --bare."""
    args = executor._args_claude(tmp_path, taille="M", oauth=True)
    assert "--setting-sources" in args
    idx = args.index("--setting-sources")
    assert args[idx + 1] == "user"
    assert "--bare" not in args
    assert "--strict-mcp-config" in args
    assert "--output-format" in args


def test_effort_claude_palier_par_taille(tmp_path):
    """(c) L'effort de _args_claude(oauth=True) suit la table forge_palier_effort pour S, M, L."""
    for taille in ("S", "M", "L"):
        attendu = palier.resoudre("claude", taille)["effort"]
        args = executor._args_claude(tmp_path, taille=taille, oauth=True)
        assert args[args.index("--effort") + 1] == attendu


def test_claude_headless_api_inchange(monkeypatch, tmp_path):
    """(e) CLAUDE_HEADLESS (claude_api) reste inchange : cle API et --bare."""
    cfg = tmp_path / "claude_headless.json"
    cfg.write_text(json.dumps({"api_claude_interdite": False, "repli_connexion_max": False, "forcer_connexion_max": False}), encoding="utf-8")
    monkeypatch.setattr(harness, "_CONFIG_CLAUDE_HEADLESS", cfg)
    monkeypatch.setattr(harness, "jeton_mcp", lambda _agent: {"ANTHROPIC_API_KEY": "sk-ant-org"})

    h = harness.harness_for("claude_api", args=["-p", "ping"], binaire="claude")
    assert h._b.env.get("ANTHROPIC_API_KEY") == "sk-ant-org"

    args = executor._args_claude(tmp_path, taille="M", oauth=False)
    assert "--bare" in args
    assert "--setting-sources" not in args


def test_aiguillage_claude_headless_oauth():
    """F2 : CLAUDE_HEADLESS_OAUTH aiguille vers oauth=True, CLAUDE_HEADLESS vers oauth=False."""
    assert executor._est_claude_oauth("CLAUDE_HEADLESS_OAUTH") is True
    assert executor._est_claude_oauth("CLAUDE_HEADLESS") is False
    assert executor._delegation_pour("CLAUDE_HEADLESS_OAUTH") is not None
    assert executor._capacite_pour("CLAUDE_HEADLESS_OAUTH") is not None


def test_workdir_et_identite_claude_oauth_distincts():
    """F3 : worktree propre claude_headless_oauth et identite MCP distincte."""
    assert executor._workdir_claude(oauth=True).name == "claude_headless_oauth"
    assert executor._workdir_claude(oauth=False).name == "claude_headless"
    assert "FORGE_TOKEN_CLAUDE_HEADLESS_OAUTH" in harness._SECRETS_PAR_AGENT["claude_abo"]
    assert "FORGE_TOKEN_CLAUDE_HEADLESS" not in harness._SECRETS_PAR_AGENT["claude_abo"]


def test_ordre_repli_hors_opencode_sans_claude_api():
    """F6 : CLAUDE_HEADLESS_OAUTH remplace CLAUDE_HEADLESS dans l'ordre de repli."""
    assert "CLAUDE_HEADLESS_OAUTH" in executor._ORDRE_HORS_OPENCODE
    assert "CLAUDE_HEADLESS" not in executor._ORDRE_HORS_OPENCODE

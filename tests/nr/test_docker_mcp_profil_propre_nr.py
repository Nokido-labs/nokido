# -*- coding: utf-8 -*-
"""NR : profil MCP Docker propre au compte du hub (sandbox/docker_mcp_profil)
et parsing de la cible d'ecriture (`--name`, jamais `--server`)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from app import forge_docker_agent as fda

def test_mcp_env_isole_sous_sandbox(monkeypatch, tmp_path):
    """`docker mcp catalog ls` recoit HOME, USERPROFILE et DOCKER_CONFIG sous sandbox/docker_mcp_profil."""
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["env"] = kwargs.get("env")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(fda.subprocess, "run", fake_run)
    monkeypatch.setattr(fda, "AUDIT", tmp_path / "audit.jsonl")

    res = fda.run_docker(["mcp", "catalog", "ls"])
    assert res["ok"] is True
    assert res["decision"] == "ALLOW"

    expected = str(Path(fda.ROOT) / "sandbox" / "docker_mcp_profil")
    env = captured["env"]
    assert env is not None
    assert env["DOCKER_CONFIG"] == expected
    assert env["HOME"] == expected
    assert env["USERPROFILE"] == expected
    assert Path(expected).is_dir()

def test_mcp_profile_server_add_cible_name_pas_server():
    """`--name` est la cible d'ecriture ; `--server laforge` ne doit pas contourner le garde."""
    dec_autre, _ = fda.decide(["mcp", "profile", "server", "add", "--name", "autre", "--server", "laforge"])
    assert dec_autre == "PARK"

    dec_inverse, _ = fda.decide(["mcp", "profile", "server", "add", "--server", "laforge", "--name", "autre"])
    assert dec_inverse == "PARK"

    dec_ok, _ = fda.decide(["mcp", "profile", "server", "add", "--name", "laforge", "--server", "x"])
    assert dec_ok == "ALLOW"


def test_mcp_profile_create_cible_name():
    """Cas repris du lot delegue 79241b094e18 (tranche 16/11, remplace par _mcp_name_flag)."""
    assert fda.decide(["mcp", "profile", "create", "--server", "laforge", "--name", "autre"])[0] == "PARK"
    assert fda.decide(["mcp", "profile", "create", "--name", "laforge", "--server", "docker://x"])[0] == "ALLOW"
    assert fda.decide(["mcp", "profile", "create", "--name=laforge"])[0] == "ALLOW"


def test_mcp_profile_config_seulement_sur_laforge():
    """16/11 : le Gateway refusait le profil laforge (3 serveurs sans config) et le broker
    rendait PARK « mcp profile config non instruit » : la config s'ecrit, sur laforge SEUL."""
    ok = ["mcp", "profile", "config", "laforge", "--set", "ast-grep.path=C:/x"]
    assert fda.decide(ok)[0] == "ALLOW"
    assert fda.decide(["mcp", "profile", "config", "autre", "--set", "ast-grep.path=C:/x"])[0] == "PARK"
    assert fda.decide(["mcp", "catalog", "config", "nokido-x", "--set", "a.b=c"])[0] == "PARK"

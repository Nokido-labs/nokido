"""NR 2026-11-15 -- `claude -p` (agent claude_api) tourne sur l'abonnement Max dans un PROFIL CONNECTE DEDIE.

Mesure : l'agent harness `claude_api` recevait ANTHROPIC_API_KEY (_SECRETS_PAR_AGENT) -> 41 $ factures le 7/11,
executeur coupe. AGY, lui, tourne sur son profil connecte (`LAFORGE_AGY_HOME`, cles API retirees). Owner 15/11 :
« profil connecte dedie ». Contrat : interrupteur `forcer_connexion_max` vrai -> cle retiree ; `profil_connexion_max`
renseigne -> CLAUDE_CONFIG_DIR de l'enfant = ce profil ; interrupteur faux -> rien ne change (la cle reste).
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@pytest.fixture
def harness(monkeypatch, tmp_path):
    h = importlib.import_module("forge_cli_harness")
    vus = {}
    monkeypatch.setattr(h, "CliHarness", lambda cmd, **kw: vus.setdefault("env", kw.get("env")) or kw)
    monkeypatch.setattr(h, "_agent_env", lambda agent: {"ANTHROPIC_API_KEY": "factice", "PATH": "x"})
    monkeypatch.setattr(h, "agent_bin", lambda agent: "claude")
    # 15/11 : sans cette ligne, le NR ecrivait ses lancements factices dans le VRAI sandbox/harness_auth.jsonl
    monkeypatch.setattr(h, "_JOURNAL_AUTH", tmp_path / "harness_auth.jsonl", raising=False)

    def poser(cfg):
        f = tmp_path / "claude_headless.json"
        f.write_text(json.dumps({"api_claude_interdite": False, **cfg}), encoding="utf-8")
        monkeypatch.setattr(h, "_CONFIG_CLAUDE_HEADLESS", f)
    return h, vus, poser


def test_profil_dedie_et_cle_retiree(harness, tmp_path):
    h, vus, poser = harness
    profil = str(tmp_path / "claude_exec")
    poser({"forcer_connexion_max": True, "profil_connexion_max": profil})
    h.harness_for("claude_api", args=["-p", "x"])
    assert "ANTHROPIC_API_KEY" not in vus["env"], "la cle API part encore : facturation API"
    assert vus["env"].get("CLAUDE_CONFIG_DIR") == profil, vus["env"]


def test_sans_profil_dedie_pas_de_config_dir_inventee(harness):
    h, vus, poser = harness
    poser({"forcer_connexion_max": True})
    h.harness_for("claude_api", args=["-p", "x"])
    assert "ANTHROPIC_API_KEY" not in vus["env"] and "CLAUDE_CONFIG_DIR" not in vus["env"], vus["env"]


def test_interrupteur_faux_rien_ne_change(harness, tmp_path):
    h, vus, poser = harness
    poser({"forcer_connexion_max": False, "profil_connexion_max": str(tmp_path / "p")})
    h.harness_for("claude_api", args=["-p", "x"])
    assert vus["env"].get("ANTHROPIC_API_KEY") == "factice" and "CLAUDE_CONFIG_DIR" not in vus["env"], vus["env"]


def _executeur():
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    return importlib.import_module("forge_task_executor")


def test_connexion_max_retire_bare_qui_interdit_l_oauth(harness, tmp_path):
    """Doc Claude Code : --bare restreint l'authentification a ANTHROPIC_API_KEY / apiKeyHelper (jamais l'OAuth) --
    l'essai du 30/10 a rendu « Not logged in ». A la place : --setting-sources user (le profil dedie, vide)."""
    h, vus, poser = harness
    poser({"forcer_connexion_max": True, "profil_connexion_max": str(tmp_path / "claude_exec")})
    args = _executeur()._args_claude(tmp_path, "M")
    assert "--bare" not in args, args
    i = args.index("--setting-sources")
    assert args[i + 1] == "user", args


def test_sans_connexion_max_bare_reste(harness, tmp_path):
    h, vus, poser = harness
    poser({"forcer_connexion_max": False})
    args = _executeur()._args_claude(tmp_path, "M")
    assert "--bare" in args and "--setting-sources" not in args, args


def test_autre_agent_jamais_touche(harness, tmp_path):
    h, vus, poser = harness
    poser({"forcer_connexion_max": True, "profil_connexion_max": str(tmp_path / "p")})
    h.harness_for("vibe", args=["x"])
    assert "CLAUDE_CONFIG_DIR" not in vus["env"], vus["env"]

"""NR 21/11 -- un profil headless se PREPARE avant l'autorisation owner, par une voie unique du corps.

Mesure : les commandes d'autorisation deposees au tray (Mammouth, Codex) ont echoue chez l'owner -- `NotFound ...
mammouth_1\\config\\.gitignore`, `CODEX_HOME ... does not exist` : les profils (dossier + config du serveur MCP) n'etaient
crees qu'a la DELEGATION (_env_mammouth, _env_codex, _env_agy), donc jamais avant le premier consentement.
`preparer_slot_et_commande(cli, slot)` prepare le profil puis rend la commande, sans aucun jeton.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402


@pytest.fixture
def bac(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_PROFILS_HEADLESS", tmp_path)
    monkeypatch.setattr(T, "PROFILS_HEADLESS", tmp_path)   # lot P Mammouth : constante jumelle du meme dossier
    monkeypatch.setattr(T, "_config_mammouth", lambda: {}, raising=False)
    return tmp_path


def test_codex_prepare_dossier_et_config_puis_commande(bac):
    cmd = T.preparer_slot_et_commande("codex", "1")
    p = bac / "codex_1"
    assert (p / "config.toml").read_text(encoding="utf-8") == T._config_profil_codex()
    assert 'CODEX_HOME="%s"' % p in cmd and "codex mcp login nokido-oauth" in cmd


def test_agy_prepare_config_mcp_puis_commande(bac):
    cmd = T.preparer_slot_et_commande("agy", "1")
    p = bac / "agy_1"
    assert (p / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8") == T._config_profil_agy()
    assert 'USERPROFILE="%s"' % p in cmd and cmd.rstrip().endswith("agy")


def test_mammouth_prepare_profil_puis_commande(bac):
    cmd = T.preparer_slot_et_commande("mammouth", "1")
    assert (bac / "mammouth_1" / "config").is_dir()
    assert "MAMMOUTH_CONFIG_DIR" in cmd and cmd.rstrip().endswith("mammouth mcp auth nokido-oauth")


def test_cli_inconnu_ou_slot_invalide_refuse(bac):
    with pytest.raises(ValueError):
        T.preparer_slot_et_commande("inconnu", "1")
    with pytest.raises(ValueError):
        T.preparer_slot_et_commande("codex", "../evasion")

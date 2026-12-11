"""NR 21/11 -- le slot headless AGY est autorise par le magasin du CLI (`.gemini/antigravity-cli/`), pas celui du desktop.

Mesure sur le profil owner (CLI deja authentifie au hub) : `~/.gemini/antigravity-cli/mcp_oauth_tokens.json` = CLI ;
`~/.gemini/antigravity/mcp_oauth_tokens.json` = app de bureau (incident du 21/11 : le desktop avait COPIE le jeton du CLI).
Le lot P (`_env_agy`) testait le chemin du DESKTOP : un slot CLI autorise aurait ete dit « non autorise ».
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
    return tmp_path


def test_magasin_du_cli_autorise_le_slot(bac):
    m = bac / "agy_1" / ".gemini" / "antigravity-cli" / "mcp_oauth_tokens.json"
    m.parent.mkdir(parents=True)
    m.write_text("factice", encoding="utf-8")
    env = T._env_agy("1")
    assert env["USERPROFILE"] == str(bac / "agy_1")


def test_magasin_du_desktop_seul_n_autorise_pas(bac):
    m = bac / "agy_1" / ".gemini" / "antigravity" / "mcp_oauth_tokens.json"
    m.parent.mkdir(parents=True)
    m.write_text("factice", encoding="utf-8")
    with pytest.raises(T.SlotHeadlessNonAutorise):
        T._env_agy("1")

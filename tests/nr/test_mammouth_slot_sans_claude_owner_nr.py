"""NR 21/11 -- le slot headless Mammouth ne lit pas le ~/.claude de l'owner (skills, CLAUDE.md global).

Mesure : session ACP du slot (run bd834712, 18:23Z) -- « duplicate skill name ... existing=%USERPROFILE%\\.claude\\skills\\... » :
la compatibilite Claude Code d'opencode lit ~/.claude/skills et ~/.claude/CLAUDE.md via le HOME de l'owner, malgre les
XDG_* du profil. Source du fork (mammouth_ai_code, runtime-flags.test.ts) : `disableClaudeCodeSkills` lit
OPENCODE_DISABLE_CLAUDE_CODE_SKILLS ; `disableClaudeCodePrompt` existe (nom de variable deduit par symetrie, a constater
par le journal d'une session : plus de « duplicate skill name » vers le ~/.claude de l'owner).
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402


def test_env_du_slot_coupe_la_compat_claude_de_l_owner(tmp_path):
    env = T._env_profil_mammouth(tmp_path / "mammouth_1")
    assert env.get("OPENCODE_DISABLE_CLAUDE_CODE_SKILLS") == "true", env
    assert env.get("OPENCODE_DISABLE_CLAUDE_CODE_PROMPT") == "true", env

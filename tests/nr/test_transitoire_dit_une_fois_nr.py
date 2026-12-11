"""NR -- un transitoire de worktree ecarte se DIT une fois (INFO), puis se tait (DEBUG).

Mesure 28/11 13 h 36-38 : task_executor_antigravity_gcp.log noye sous « transitoire écarté :
.claude_headless_mcp.json » ~4 lignes/s -- la boucle des orphelins repasse sur le meme worktree a chaque tick
et forge_worktree journalisait CHAQUE chemin a CHAQUE passage en INFO. Le signal utile (journal de l'executeur)
devenait illisible.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_worktree as fw  # noqa: E402


def test_meme_transitoire_dit_une_seule_fois_en_info(caplog):
    fw._TRANSITOIRES_DITS.clear()
    with caplog.at_level(logging.DEBUG, logger=fw.__name__):
        for _ in range(5):
            fw._dire_transitoires([".claude_headless_mcp.json"])
    infos = [r for r in caplog.records if r.levelno == logging.INFO and "transitoire" in r.getMessage()]
    assert len(infos) == 1, [r.getMessage() for r in caplog.records]


def test_nouveau_transitoire_reste_dit(caplog):
    fw._TRANSITOIRES_DITS.clear()
    with caplog.at_level(logging.INFO, logger=fw.__name__):
        fw._dire_transitoires(["a.json"])
        fw._dire_transitoires(["a.json", "b.lock"])
    infos = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert len(infos) == 2 and "b.lock" in infos[1], infos

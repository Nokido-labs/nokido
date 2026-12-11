# -*- coding: utf-8 -*-
"""NR: indexation des sessions OpenCode (SQLite lecture seule)."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import pytest

from app import forge_conv_indexer as fci


def test_iter_opencode_chunks_nominal(tmp_path: Path):
    db_path = tmp_path / "opencode.db"
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE session (id TEXT PRIMARY KEY, directory TEXT)")
    con.execute(
        "CREATE TABLE message (id INTEGER PRIMARY KEY, session_id TEXT, idx INTEGER, role TEXT, content TEXT, ts INTEGER)"
    )
    con.execute("INSERT INTO session (id, directory) VALUES ('sess1', '%USERPROFILE%/Nokido')")
    con.execute(
        "INSERT INTO session (id, directory) VALUES ('sess2', '%USERPROFILE%/nokido_worktrees/taches/antigravity_123')"
    )
    con.execute(
        "INSERT INTO message (session_id, idx, role, content, ts) VALUES ('sess1', 0, 'user', 'Bonjour', 1700000000)"
    )
    con.execute(
        "INSERT INTO message (session_id, idx, role, content, ts) VALUES ('sess1', 1, 'assistant', 'Salut', 1700000010)"
    )
    con.execute(
        "INSERT INTO message (session_id, idx, role, content, ts) VALUES ('sess2', 0, 'user', 'Tache', 1700000020)"
    )
    con.commit()
    con.close()

    chunks = list(fci.iter_opencode_chunks(db_path))
    assert chunks == [
        ("conv_opencode/sess1/0", "Bonjour", 1700000000),
        ("conv_opencode/sess1/1", "Salut", 1700000010),
        ("conv_opencode_slot/sess2/0", "Tache", 1700000020),
    ]


def test_iter_opencode_chunks_missing_tables_logs_illisible(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    db_path = tmp_path / "bad_opencode.db"
    con = sqlite3.connect(str(db_path))
    con.execute("CREATE TABLE other_table (id INTEGER)")
    con.commit()
    con.close()

    with caplog.at_level(logging.WARNING):
        chunks = list(fci.iter_opencode_chunks(db_path))

    assert chunks == []
    assert any("ILLISIBLE" in rec.message and "other_table" in rec.message for rec in caplog.records)


def test_iter_opencode_chunks_missing_file_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="ILLISIBLE"):
        list(fci.iter_opencode_chunks(tmp_path / "absent.db"))

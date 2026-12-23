"""NR (16/12, audit AGY docs/audits/AUDIT_SQL_DYNAMIQUE_2026-12-16.md, cas critiques joignables par MCP) :
1. `app/mcp_server_tools.py::adr_list` interpolait `status` (parametre d'outil MCP) dans `WHERE status='...'` :
   `x' OR '1'='1` rendait toutes les ADR. La valeur est desormais liee (`?`).
2. `app/forge_llm_router.py` (vectorisation locale de `route_taches`) interpolait `payload["limit"]` (outil MCP
   `route_task`, ring 3) dans `LIMIT {limit}`. La borne est desormais liee et coercee en entier."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import sqlite3
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]


@pytest.fixture()
def mcp_tools(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("mcp_server_tools_nr", RACINE / "app" / "mcp_server_tools.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    (tmp_path / "RAG").mkdir()
    con = sqlite3.connect(tmp_path / "RAG" / "embeddings.db")
    con.execute("CREATE TABLE adr_records (id INTEGER PRIMARY KEY, adr_id TEXT, title TEXT, status TEXT, ring INT)")
    con.executemany("INSERT INTO adr_records (adr_id, title, status, ring) VALUES (?,?,?,?)",
                    [("ADR-1", "a", "Accepté", 1), ("ADR-2", "b", "Proposé", 2), ("ADR-3", "c", "Obsolète", 3)])
    con.commit()
    con.close()
    monkeypatch.setattr(m, "ROOT", tmp_path)
    return m


def _appel(m, status):
    fn = m.adr_list
    fn = getattr(fn, "fn", fn)  # decorateur d'outil MCP eventuel
    return json.loads(asyncio.run(fn(status)))


def test_adr_list_injection_ne_rend_rien(mcp_tools):
    r = _appel(mcp_tools, "x' OR '1'='1")
    assert r.get("count") == 0, r


def test_adr_list_filtre_legitime(mcp_tools):
    r = _appel(mcp_tools, "Proposé")
    assert r.get("count") == 1 and r["adrs"][0]["id"] == "ADR-2", r


def test_adr_list_tous(mcp_tools):
    assert _appel(mcp_tools, "tous").get("count") == 3


def test_route_taches_limit_lie_et_entier():
    src = (RACINE / "app" / "forge_llm_router.py").read_text(encoding="utf-8")
    assert not re.search(r"LIMIT \{\s*limit\s*\}", src), "LIMIT {limit} interpole encore une valeur de payload"
    assert re.search(r'" LIMIT \?"', src) and re.search(r"int\(\s*limit\s*\)|int\(payload\.get\(\"limit\"", src), \
        "borne LIMIT non liee ou non coercee en entier"

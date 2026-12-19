"""NR R10 (audit externe z.ai 12/12, bilan docs/audits/BILAN_ZAI_V0220_2026-12-15.md) -- `forge_rbac.list_entities`
interpolait `ring_max` par f-string : `ring_max="9 OR 1=1"` rendait toutes les entites. Valeur liee (`?`) + entier."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

_RACINE = Path(__file__).resolve().parents[2]
for _p in (str(_RACINE), str(_RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_rbac as R  # noqa: E402


def _rbac():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE forge_entities (entity_id TEXT, entity_type TEXT, display_name TEXT, "
                 "ring_level INTEGER, capabilities TEXT, is_active INTEGER)")
    conn.executemany("INSERT INTO forge_entities VALUES (?,?,?,?,?,?)",
                     [("maitre", "agent", "M", 0, "[]", 1), ("lecteur", "agent", "L", 4, "[]", 1)])
    m = object.__new__(R.RBACMiddleware)

    class _Conn:  # close() de list_entities ne doit pas detruire la base de test
        def execute(self, *a):
            return conn.execute(*a)

        def close(self):
            pass
    m._conn = lambda: _Conn()
    return m


def test_ring_max_entier_filtre():
    assert [e["entity_id"] for e in _rbac().list_entities(ring_max=2)] == ["maitre"]


def test_ring_max_injection_refusee():
    """Negatif : une chaine SQL n'elargit jamais le filtre."""
    try:
        res = _rbac().list_entities(ring_max="-1 OR 1=1")
    except (ValueError, TypeError):
        return
    assert res == [], "injection SQL par ring_max : %r" % res


def test_source_sans_fstring_sql():
    m = _rbac()
    orig_conn = m._conn
    executes = []

    class _SpyConn:
        def __init__(self, inner):
            self._inner = inner

        def execute(self, sql, params=()):
            executes.append((sql, list(params)))
            return self._inner.execute(sql, params)

        def close(self):
            self._inner.close()

    m._conn = lambda: _SpyConn(orig_conn())
    res = m.list_entities(ring_max=2)
    assert [e["entity_id"] for e in res] == ["maitre"]
    assert len(executes) == 1
    sql, params = executes[0]
    assert "ring_level <= ?" in sql
    assert "ring_level <= 2" not in sql
    assert params == [2]

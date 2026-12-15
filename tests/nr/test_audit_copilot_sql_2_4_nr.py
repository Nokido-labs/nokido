"""NR — audit Copilot 12/12, SQL n°2 (forge_renal_clearance.filter_table : table/colonne/predicat interpoles dans un
DELETE) et n°4 (forge_events.poll_tui_notifications : ids concatenes dans une clause IN)."""
import sqlite3
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))
import forge_renal_clearance as rc  # noqa: E402


def _base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE journal(id INTEGER PRIMARY KEY, ts TEXT, garde INTEGER)")
    c.execute("INSERT INTO journal VALUES (1, '2000-01-01', 0), (2, '2000-01-01', 1), (3, '2999-01-01', 0)")
    return c


@pytest.mark.parametrize("champ,valeur", [
    ("table", "journal; DROP TABLE journal"), ("table", "journal--"), ("age_column", "ts OR 1=1"),
    ("protect_where", "garde=1); DROP TABLE journal; --"), ("protect_where", "garde=1 /* x */"),
])
def test_regle_hostile_refusee_avant_tout_sql(champ, valeur):
    c = _base()
    regle = dict(table="journal", age_column="ts", max_age_days=1, protect_where="")
    regle[champ] = valeur
    with pytest.raises(ValueError):
        rc.filter_table(c, rc.FiltrationRule(**regle), dry_run=False)
    assert c.execute("SELECT count(*) FROM journal").fetchone()[0] == 3, "rien ne doit avoir ete touche"


def test_regle_interne_fonctionne_toujours():
    c = _base()
    r = rc.filter_table(c, rc.FiltrationRule(table="journal", age_column="ts", max_age_days=1,
                                             protect_where="garde=1"), dry_run=False)
    assert r.deleted == 1 and [x[0] for x in c.execute("SELECT id FROM journal ORDER BY id")] == [2, 3]


def test_ids_de_notifications_lies_en_parametres(monkeypatch):
    import asyncio
    import sqlite3
    import types
    from rich.markup import escape as rich_escape
    from app.forge_events import poll_tui_notifications

    real_conn = sqlite3.connect(":memory:")
    real_conn.execute(
        "CREATE TABLE tui_notifications (id INTEGER PRIMARY KEY, type TEXT, message TEXT, status TEXT, read_at TEXT)"
    )
    payload = "[bold red]injection[/bold red]"
    real_conn.execute(
        "INSERT INTO tui_notifications (id, type, message, status) VALUES (1, 'info', ?, 'unread')",
        (payload,),
    )
    real_conn.commit()

    executed = []

    class _SpyConn:
        def execute(self, sql, params=()):
            executed.append((sql, params))
            return real_conn.execute(sql, params)

        def commit(self):
            return real_conn.commit()

        def close(self):
            pass

    monkeypatch.setattr(sqlite3, "connect", lambda *_a, **_kw: _SpyConn())

    written = []
    fake_app = types.SimpleNamespace(_safe_write=written.append)
    asyncio.run(poll_tui_notifications(fake_app))

    updates = [(sql, params) for sql, params in executed if "UPDATE tui_notifications" in sql]
    assert len(updates) == 1
    sql_upd, params_upd = updates[0]
    assert "WHERE id IN (?)" in sql_upd
    assert list(params_upd) == [1]
    assert real_conn.execute("SELECT status FROM tui_notifications WHERE id=1").fetchone()[0] == "read"
    assert len(written) == 1
    assert rich_escape(payload) in written[0]
    real_conn.close()

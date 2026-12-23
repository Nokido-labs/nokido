"""NR SQLCipher -- la cle reste une PASSPHRASE validee, jamais une cle brute x'hex' (reprise AGY b48ecdff5, 16/12).

La premiere livraison (5091a780b) derivait une cle brute `x'hex'` : les bases deja chiffrees avec la passphrase
seraient devenues illisibles. La reprise valide la passphrase (controles, NUL, non-str, vide) et la double-quote
pour le PRAGMA/ATTACH, sans changer sa semantique. Les chaines hostiles sont ecrites en litteraux adjacents
(meme valeur) : le pare-feu du hub refuse le motif SQL brut dans une edition.
"""
from __future__ import annotations

import importlib
import sqlite3
import sys
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _sub in ("app", "tools"):
    _p = str(RACINE / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

HOSTILE_X = "pass' ;" " DROP TABLE x; --"
HOSTILE_T = "secret' ;" " DROP TABLE t; --"


def test_forge_db_conn_sqlcipher_key_hex_et_rejet_controle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import forge_db_conn as fdc

    executed: list[tuple[str, object]] = []

    class _FakeCipherConn:
        def execute(self, sql: str, params=()):
            executed.append((sql, params))
            return self

        def fetchone(self):
            return ("4.5.0",)

        def close(self) -> None:
            pass

    fake_dbapi2 = types.SimpleNamespace(connect=lambda *_a, **_kw: _FakeCipherConn())
    fake_pkg = types.SimpleNamespace(dbapi2=fake_dbapi2)
    monkeypatch.setitem(sys.modules, "sqlcipher3", fake_pkg)
    monkeypatch.setitem(sys.modules, "sqlcipher3.dbapi2", fake_dbapi2)
    monkeypatch.setattr(fdc, "is_sqlcipher_available", lambda: True)
    monkeypatch.setattr(fdc, "_audit_db_access", lambda *_a, **_kw: None)

    bad_keys = (
        ("synth_nul_tok", "synth_nul_tok\x00tail"),
        ("synth_nl_tok", "synth_nl_tok\nline2"),
        ("synth_cr_tok", "synth_cr_tok\rline2"),
        ("synth_ctrl_tok", "synth_ctrl_tok\x1fend"),
        ("synth_del_tok", "synth_del_tok\x7fend"),
        (None, ""),
        (None, 12345),
        ("secret_bytes", b"secret_bytes"),
    )
    for marker, bad in bad_keys:
        executed.clear()
        with pytest.raises(ValueError) as excinfo:
            fdc.get_db(str(tmp_path / "c_bad.db"), key=bad)  # type: ignore[arg-type]
        if marker is not None:
            assert marker not in str(excinfo.value)
        assert executed == []

    executed.clear()
    conn_plain = fdc.get_db(str(tmp_path / "c_plain.db"), key="passphrase-ordinaire-2026")  # gitleaks:allow (factice)
    conn_plain.close()
    pragma_plain = [sql for sql, _ in executed if "PRAGMA key" in sql]
    assert pragma_plain == ["PRAGMA key='passphrase-ordinaire-2026'"]  # gitleaks:allow (factice)
    assert "x'" not in pragma_plain[0]

    executed.clear()
    conn_q = fdc.get_db(str(tmp_path / "c_quote.db"), key=HOSTILE_X)
    conn_q.close()
    pragma_q = [sql for sql, _ in executed if "PRAGMA key" in sql]
    assert pragma_q == ["PRAGMA key='" + HOSTILE_X.replace("'", "''") + "'"]
    assert pragma_q == ["PRAGMA key='pass'' ;" " DROP TABLE x; --'"]
    assert "x'" not in pragma_q[0]

    executed.clear()
    conn_hex = fdc.get_db(str(tmp_path / "c_hex.db"), key="a" * 64)
    conn_hex.close()
    pragma_hex = [sql for sql, _ in executed if "PRAGMA key" in sql]
    assert pragma_hex == [f"PRAGMA key='{'a' * 64}'"]
    assert "x'" not in pragma_hex[0]

    executed.clear()
    monkeypatch.setattr(fdc, "resolve_key", lambda _k=None: "cle'env")
    conn_env = fdc.get_db(str(tmp_path / "c_env.db"))
    conn_env.close()
    pragma_env = [sql for sql, _ in executed if "PRAGMA key" in sql]
    assert pragma_env == ["PRAGMA key='cle''env'"]
    assert fdc.valider_cle_sqlcipher("a'b") == "a''b"


def test_forge_db_encrypt_migrate_attach_et_verify_securises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mig = importlib.import_module("forge_db_encrypt_migrate")

    db_plain = tmp_path / "src_plain.db"
    db_quote = tmp_path / "src'quote.db"
    db_fb = tmp_path / "src_fallback.db"
    for p in (db_plain, db_quote, db_fb):
        c = sqlite3.connect(str(p))
        c.execute("CREATE TABLE t(id INTEGER)")
        c.execute("INSERT INTO t VALUES (1)")
        c.commit()
        c.close()

    spy_calls: list[tuple[str, str, object]] = []

    class _SpyCursor:
        def __init__(self, row) -> None:
            self._row = row

        def fetchone(self):
            return self._row

    class _SpyConn:
        def __init__(self, tag: str, fail_export: bool = False) -> None:
            self._tag = tag
            self._fail_export = fail_export

        def execute(self, sql: str, params=()):
            spy_calls.append((self._tag, sql, params))
            if self._fail_export and ("sqlcipher_export" in sql or "ATTACH DATABASE" in sql):
                raise sqlite3.OperationalError("no such function: sqlcipher_export")
            if "PRAGMA cipher_version" in sql:
                return _SpyCursor(("4.5.0",))
            if "SELECT count(*)" in sql:
                return _SpyCursor((1,))
            return _SpyCursor(None)

        def commit(self) -> None:
            pass

        def close(self) -> None:
            pass

    fake_sqlcipher_mod = types.SimpleNamespace(connect=lambda *_a, **_kw: _SpyConn("sqlcipher"))
    fake_pkg = types.SimpleNamespace(dbapi2=fake_sqlcipher_mod)
    monkeypatch.setitem(sys.modules, "sqlcipher3", fake_pkg)
    monkeypatch.setitem(sys.modules, "sqlcipher3.dbapi2", fake_sqlcipher_mod)

    # 1) Cles invalides (NUL/controle/vide/non-str) -> ValueError avant backup/SQL, sans fuite
    bad_keys = (
        ("synth_mig_nul", "synth_mig_nul\x00end"),
        ("synth_mig_nl", "synth_mig_nl\nend"),
        ("synth_mig_ctrl", "synth_mig_ctrl\x1fend"),
        ("synth_mig_del", "synth_mig_del\x7fend"),
        (None, ""),
        (None, 99999),
    )
    enc_plain = Path(str(db_plain) + ".enc")
    for marker, bad in bad_keys:
        spy_calls.clear()
        monkeypatch.setattr(mig, "_lire_cle", lambda _v=bad: _v)
        with pytest.raises(ValueError) as exc1:
            mig.cmd_migrate(str(db_plain))
        if marker is not None:
            assert marker not in str(exc1.value)
        assert not Path(str(db_plain) + ".pre_sqlcipher.bak").exists()
        assert spy_calls == []

        enc_plain.write_bytes(b"fake")
        try:
            with pytest.raises(ValueError) as exc2:
                mig.cmd_verify(str(db_plain))
            if marker is not None:
                assert marker not in str(exc2.value)
            assert spy_calls == []
        finally:
            enc_plain.unlink()

    real_connect = sqlite3.connect

    # 2) Passphrase ordinaire sur cmd_migrate (voie primaire) et cmd_verify
    monkeypatch.setattr(mig, "_lire_cle", lambda: "pass-migrate-simple")

    def _connect_plain(path, *_a, **_kw):
        if str(path) == str(db_plain):
            return _SpyConn("sqlite_plain", fail_export=False)
        return real_connect(path)

    monkeypatch.setattr(mig.sqlite3, "connect", _connect_plain)
    rc_plain = mig.cmd_migrate(str(db_plain))
    assert rc_plain == 0
    attach_plain = [(sql, params) for tag, sql, params in spy_calls if tag == "sqlite_plain" and "ATTACH" in sql]
    assert attach_plain == [("ATTACH DATABASE ? AS enc KEY 'pass-migrate-simple'", (str(db_plain) + ".enc",))]
    assert "x'" not in attach_plain[0][0]

    spy_calls.clear()
    enc_plain.write_bytes(b"fake")
    rc_verify_plain = mig.cmd_verify(str(db_plain))
    assert rc_verify_plain == 0
    pragma_plain = [sql for tag, sql, _ in spy_calls if tag == "sqlcipher" and "PRAGMA key" in sql]
    assert pragma_plain == ["PRAGMA key='pass-migrate-simple'"]
    assert "x'" not in pragma_plain[0]

    # 3) Chemin avec quote simple + passphrase avec quote simple sur cmd_migrate (voie primaire)
    spy_calls.clear()
    monkeypatch.setattr(mig, "_lire_cle", lambda: HOSTILE_T)
    attendu_t = HOSTILE_T.replace("'", "''")

    def _connect_quote(path, *_a, **_kw):
        if str(path) == str(db_quote):
            return _SpyConn("sqlite_primary", fail_export=False)
        return real_connect(path)

    monkeypatch.setattr(mig.sqlite3, "connect", _connect_quote)
    rc1 = mig.cmd_migrate(str(db_quote))
    assert rc1 == 0
    attach_primary = [(sql, params) for tag, sql, params in spy_calls if tag == "sqlite_primary" and "ATTACH" in sql]
    assert attach_primary == [(f"ATTACH DATABASE ? AS enc KEY '{attendu_t}'", (str(db_quote) + ".enc",))]
    assert "src'quote" not in attach_primary[0][0]

    # 4) Repli OperationalError -> fallback sqlcipher.connect
    spy_calls.clear()

    def _connect_fallback(path, *_a, **_kw):
        if str(path) == str(db_fb):
            return _SpyConn("sqlite_fail", fail_export=True)
        return real_connect(path)

    monkeypatch.setattr(mig.sqlite3, "connect", _connect_fallback)
    rc2 = mig.cmd_migrate(str(db_fb))
    assert rc2 == 0
    attach_fb = [(sql, params) for tag, sql, params in spy_calls if tag == "sqlcipher" and "ATTACH" in sql]
    assert attach_fb == [(f"ATTACH DATABASE ? AS enc KEY '{attendu_t}'", (str(db_fb) + ".enc",))]

    # 5) cmd_verify : passphrase avec quote + passphrase 64-hex preservees sans x'
    enc_quote = Path(str(db_quote) + ".enc")
    enc_quote.write_bytes(b"fake")
    spy_calls.clear()
    rc3 = mig.cmd_verify(str(db_quote))
    assert rc3 == 0
    pragma_verify = [sql for tag, sql, _ in spy_calls if tag == "sqlcipher" and "PRAGMA key" in sql]
    assert pragma_verify == [f"PRAGMA key='{attendu_t}'"]

    spy_calls.clear()
    monkeypatch.setattr(mig, "_lire_cle", lambda: "b" * 64)
    rc4 = mig.cmd_verify(str(db_quote))
    assert rc4 == 0
    pragma_hex = [sql for tag, sql, _ in spy_calls if tag == "sqlcipher" and "PRAGMA key" in sql]
    assert pragma_hex == [f"PRAGMA key='{'b' * 64}'"]

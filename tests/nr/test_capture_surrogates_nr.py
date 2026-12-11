"""NR 01/12 : un tour owner a surrogates isoles etait PERDU sans trace.

Mesure : sandbox/cli_capture_errors.log 2026-12-01T15:33:01Z « 'utf-8' codec can't encode characters ... surrogates
not allowed » ; sqlite3 refuse le str, le spool (open utf-8) leve la meme erreur, avalee -> ni base ni spool.
Attendu : le tour entre en base ; paire valide recollee, surrogate isole remplace par U+FFFD.
"""
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE.parent) not in sys.path:
    sys.path.insert(0, str(RACINE.parent))
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

_spec = importlib.util.spec_from_file_location("cli_capture_lib_nr", RACINE / "tools" / "cli_capture_lib.py")
ccl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ccl)


def _base(tmp_path):
    db = tmp_path / "m2m.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
                "correlation_id TEXT, method TEXT, payload TEXT, result TEXT, status TEXT, created_at TEXT, "
                "read_at TEXT)")
    con.commit()
    con.close()
    return db


def test_tour_a_surrogates_entre_en_base(tmp_path):
    db = _base(tmp_path)
    texte = "isole \ud83d ici, paire 😀 la"
    mid = ccl.record_turn("claude", "user", texte, "sess-nr", ts="2026-12-01T15:33:01Z", db_path=db)
    assert mid, "tour a surrogates perdu (record_turn a echoue)"
    con = sqlite3.connect(db)
    payload = con.execute("SELECT payload FROM agent_messages WHERE id=?", (mid,)).fetchone()[0]
    con.close()
    contenu = json.loads(payload)["content"]
    assert "\U0001F600" in contenu, "paire de surrogates valide non recollee"
    assert "�" in contenu, "surrogate isole non remplace par U+FFFD"
    assert not any(0xD800 <= ord(c) <= 0xDFFF for c in contenu)


def test_tour_ordinaire_inchange(tmp_path):
    db = _base(tmp_path)
    mid = ccl.record_turn("claude", "user", "é à ç — ok", "sess-nr", ts="2026-12-01T15:34:00Z", db_path=db)
    con = sqlite3.connect(db)
    payload = con.execute("SELECT payload FROM agent_messages WHERE id=?", (mid,)).fetchone()[0]
    con.close()
    assert json.loads(payload)["content"] == "é à ç — ok"

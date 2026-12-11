"""NR 03/12 : une base RAG au FTS corrompu (`database disk image is malformed` = sqlite3.DatabaseError, PAS
OperationalError) faisait lever `introspect` tout entier. Payé : `_contexte_du_vivant` de l'organe de veille le
rendait vide, 4 veilles notées INCOMPLET « aucune confrontation au vivant » alors que le vivant était ILLISIBLE.
Une base illisible se NOMME dans `non_consulte` ; elle ne tue pas la consultation."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_introspect as fi  # noqa: E402


def _base_corrompue(tmp_path) -> Path:
    p = tmp_path / "rag.db"
    c = sqlite3.connect(p)
    c.execute("PRAGMA page_size=1024")
    c.execute("CREATE TABLE t (source TEXT)")
    c.executemany("INSERT INTO t VALUES (?)", [("veille:x%05d" % i + "y" * 200,) for i in range(400)])
    c.commit()
    c.close()
    data = bytearray(p.read_bytes())
    for page in range(2, min(40, len(data) // 1024)):  # pages b-tree ecrasees, en-tete de base intact
        data[page * 1024: page * 1024 + 64] = b"\xff" * 64
    p.write_bytes(bytes(data))
    return p


def test_base_malformee_nommee_sans_lever(tmp_path, monkeypatch):
    base = _base_corrompue(tmp_path)
    monkeypatch.setattr(fi, "_SQL_POINTEURS", "SELECT source FROM t WHERE ? <> '' ORDER BY source")
    with sqlite3.connect(base) as c:  # garde du test : la base est bien MALFORMEE (DatabaseError)
        try:
            c.execute("SELECT source FROM t ORDER BY source").fetchall()
            raise AssertionError("base de test non corrompue")
        except sqlite3.OperationalError:
            raise
        except sqlite3.DatabaseError:
            pass
    non_consulte: list = []
    rendu = fi._veille("organic computing transfer", non_consulte, base=base)
    assert rendu == []
    assert any("illisible" in str(n.get("raison")) and "malformed" in str(n.get("raison"))
               for n in non_consulte), non_consulte

"""NR : une base token_usage SANS measurement_kind ne remet pas le decompte des quotas a ZERO.

Revue du 22/11 (gain 6, 7d847e0e3) : `usage_this_month` ajoutait une requete sur `measurement_kind` DANS le bloc
dont `sqlite3.OperationalError` est attrapee en rendant des zeros. Une base non migree (colonne ajoutee par
ALTER dans forge_token_monitor) aurait donc rendu calls=0, tokens_total=0 : quotas desarmes en silence.
Contrat : compteurs historiques justes ; parts mesuree/estimee = None (illisible), jamais 0.
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_provider_quota as q  # noqa: E402


def _base(tmp_path, avec_kind):
    db = tmp_path / "usage.db"
    c = sqlite3.connect(str(db))
    cols = "provider TEXT, ts TEXT, prompt_tokens INT, completion_tokens INT, cost_usd REAL"
    if avec_kind:
        cols += ", measurement_kind TEXT"
    c.execute("CREATE TABLE token_usage (%s)" % cols)
    ts = q._month_start_iso().replace("00:00:00", "12:00:00")
    if avec_kind:
        c.execute("INSERT INTO token_usage VALUES ('p', ?, 100, 50, 0.0, 'MEASURED')", (ts,))
        c.execute("INSERT INTO token_usage VALUES ('p', ?, 10, 5, 0.0, 'ESTIMATED')", (ts,))
    else:
        c.execute("INSERT INTO token_usage VALUES ('p', ?, 100, 50, 0.0)", (ts,))
        c.execute("INSERT INTO token_usage VALUES ('p', ?, 10, 5, 0.0)", (ts,))
    c.commit()
    c.close()
    return db


def test_colonne_absente_compteurs_historiques_justes(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "DB", _base(tmp_path, avec_kind=False))
    u = q.usage_this_month("p")
    assert u["calls"] == 2 and u["tokens_total"] == 165
    assert u["tokens_measured"] is None and u["tokens_estimated"] is None


def test_colonne_presente_parts_separees(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "DB", _base(tmp_path, avec_kind=True))
    u = q.usage_this_month("p")
    assert u["calls"] == 2 and u["tokens_total"] == 165
    assert u["tokens_measured"] == 150 and u["tokens_estimated"] == 15

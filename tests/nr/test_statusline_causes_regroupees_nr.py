"""NR 26/11 : la barre regroupe les causes d'echec par CODE.

Mesure owner : « ✗ INCONNU×5 DEPENDANCE_ECHOUEE:job_b2455a1c_… DEPENDANCE_ECHOUEE:job_… » -- chaque id de
dependance comptait comme une cause distincte et la ligne se tronquait.
"""
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (str(RACINE), str(RACINE / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import nokido_statusline as sl  # noqa: E402


def test_dependance_echouee_regroupee_sous_son_code(tmp_path, monkeypatch):
    monkeypatch.setattr(sl, "_ACQUIT", tmp_path / "absent.txt")
    db = tmp_path / "tasks.db"
    now = datetime(2026, 11, 26, 19, 30)
    cx = sqlite3.connect(db)
    cx.execute("CREATE TABLE tasks (cause_echec TEXT, updated_at TEXT, from_agent TEXT)")
    quand = (now - timedelta(minutes=5)).isoformat()
    for cause in ("DEPENDANCE_ECHOUEE:job_aaa", "DEPENDANCE_ECHOUEE:job_bbb", "INCONNU"):
        cx.execute("INSERT INTO tasks VALUES (?, ?, ?)", (cause, quand, "agt_claude"))
    cx.commit()
    cx.close()
    seg = sl._causes_recentes(db, [], now)
    assert "DEPENDANCE_ECHOUEE×2" in seg
    assert "job_aaa" not in seg and "job_bbb" not in seg
    assert "INCONNU" in seg

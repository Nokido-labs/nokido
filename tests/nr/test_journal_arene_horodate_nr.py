# -*- coding: utf-8 -*-
"""NR 16/11 (score a 100) : sandbox/arene_promotion_observe.jsonl compte parmi les journaux SANS date
(audit_journal_timestamps) : chaque observation porte desormais "ts" ISO."""
import json
import re

from tools import forge_merge_gate as mg


def test_observation_arene_porte_ts(tmp_path, monkeypatch):
    j = tmp_path / "arene.jsonl"
    monkeypatch.setattr(mg, "JOURNAL_ARENE", j)
    mg._avis_arene([("app/x.py", "def f():\n    return 1\n")], {"branch": "tache/x"})
    ligne = json.loads(j.read_text(encoding="utf-8").splitlines()[-1])
    assert re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", str(ligne.get("ts", ""))), ligne

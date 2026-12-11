"""NR proprioception lot 5 -- faux echecs : taches `failed` par garde avec decision INTEGREE ulterieure (hermetique)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.forge_proprioception_mesure import ILLISIBLE, formater_bilan, mesurer_taches


def _base(chemin: Path, taches: list[tuple]) -> None:
    c = sqlite3.connect(str(chemin))
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, reaffectations TEXT, "
              "result TEXT, job_id TEXT, created_at REAL)")
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,?,?)", taches)
    c.commit()
    c.close()


def _registre(chemin: Path, lignes: list[dict]) -> None:
    chemin.write_text("".join(json.dumps(x) + "\n" for x in lignes), encoding="utf-8")


def test_comptage_par_motif_sur_base_factice(tmp_path):
    import time
    now = time.time()
    db, reg = tmp_path / "tasks.db", tmp_path / "reg.jsonl"
    _base(db, [
        ("t1", "CODEX", "failed", None, "CONTEXTE_NON_SERVI : consigne vide", "job_11111111", now),
        ("t2", "CODEX", "failed", None, "CONTEXTE_NON_SERVI : autre", "job_22222222", now),
        ("t3", "CODEX", "failed", None, "[artefact ABSENT] rien", "job_33333333", now),
        ("t4", "CODEX", "failed", None, "CONTEXTE_NON_SERVI", "job_44444444", now),   # jamais integree
        ("t5", "CODEX", "done", None, "ok", "job_55555555", now),                      # pas failed
    ])
    _registre(reg, [{"ts": now, "repondeur": "CODEX", "verdict": "INTEGREE", "source": "integrateur", "job_id": j}
                    for j in ("job_11111111", "job_22222222", "job_33333333", "job_55555555")])
    r = mesurer_taches(db_path=db, pouls_dir=tmp_path, registre_path=reg, maintenant=now)
    fe = r["criteres"]["faux_echecs"]
    assert fe["statut"] == "OK" and fe["compte"] == 3
    assert fe["par_motif"] == {"CONTEXTE_NON_SERVI": 2, "ARTEFACT_ABSENT": 1}
    assert "faux_echecs=3" in formater_bilan(r)


def test_registre_absent_rend_illisible(tmp_path):
    import time
    now = time.time()
    db = tmp_path / "tasks.db"
    _base(db, [("t1", "CODEX", "failed", None, "CONTEXTE_NON_SERVI", "job_11111111", now)])
    r = mesurer_taches(db_path=db, pouls_dir=tmp_path, registre_path=tmp_path / "nope.jsonl", maintenant=now)
    assert r["criteres"]["faux_echecs"]["statut"] == ILLISIBLE
    assert "faux_echecs=" + ILLISIBLE in formater_bilan(r)

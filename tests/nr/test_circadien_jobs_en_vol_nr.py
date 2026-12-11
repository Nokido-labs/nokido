"""NR 06/12 (owner : « arrête d'user mon disque C pour rien ! »).

Mesure : forge_circadian_runner --auto (pythonw 17908, tache planifiee) a tire NREM1 a 18:21:49 sur « inactif : 0 tache
en 30 min » (logs/circadian_auto.jsonl) pendant que deux run_job tournaient (classement job_d94eaa8afe0b, canari
job_18923c91a998) : 40 Go lus sur C: en 20 min, disque a 113 %. inactivite_mesuree ne lisait que tasks.db ; les jobs
detaches (sandbox/jobs/<id>.json, pid vivant, sans .rc) lui etaient invisibles. Un job en vol empeche le sommeil ; un
registre illisible aussi (UNKNOWN n'est pas calme) ; un job fini ou au pid mort, non.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time

from nokido_agent.app import forge_circadian as C


def _base(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE IF NOT EXISTS tasks (id TEXT, status TEXT, created_at TEXT, updated_at TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t', 'done', '2026-01-01T00:00:00', '2026-01-01T00:00:00')")
    c.commit()
    c.close()
    return db


def _homeo(tmp_path):
    p = tmp_path / "homeostasis_state.json"
    p.write_text(json.dumps({"last_tick_ts": time.time() - 30, "health_urgent": False}), encoding="utf-8")
    return p


def _fiche(d, job_id, pid, rc=None, statut="running"):
    d.mkdir(exist_ok=True)
    rc_f = d / f"{job_id}.rc"
    if rc is not None:
        rc_f.write_text(str(rc), encoding="utf-8")
    (d / f"{job_id}.json").write_text(json.dumps({"job_id": job_id, "pid": pid, "status": statut,
                                                  "rc_file": str(rc_f), "started": time.time()}), encoding="utf-8")
    return d


def _pid_mort():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def _appel(tmp_path, jobs):
    return C.inactivite_mesuree(tasks_db=_base(tmp_path), ram=55.0, cpu=8.0,
                                homeo=_homeo(tmp_path), jobs_dir=jobs)


def test_un_run_job_vivant_empeche_le_sommeil(tmp_path):
    ok, motif = _appel(tmp_path, _fiche(tmp_path / "jobs", "job_vivant", os.getpid()))
    assert ok is False and "job" in motif, motif


def test_job_fini_ou_pid_mort_n_empeche_pas(tmp_path):
    d = _fiche(tmp_path / "jobs", "job_fini", os.getpid(), rc=0)
    _fiche(d, "job_mort", _pid_mort())
    _fiche(d, "job_tue", os.getpid(), statut="killed")
    ok, motif = _appel(tmp_path, d)
    assert ok is True, motif


def test_registre_des_jobs_illisible_on_s_abstient(tmp_path):
    ok, motif = _appel(tmp_path, tmp_path / "pas_de_jobs")
    assert ok is False and "illisible" in motif.lower(), motif

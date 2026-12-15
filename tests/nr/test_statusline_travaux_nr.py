"""NR 13/12 (owner « DÉL 0 ✗ TESTS_TOUCHES INCONNU QUOTA, ce ne sont pas des informations tres pertinentes ... il faut
que ce soit repare et affiche ce qui travail, a combien ») : la ligne d'etat montre les jobs detaches vivants avec leur
age et le dernier pourcentage pytest ; un job mort ou termine n'apparait pas ; « DÉL 0 » n'existe plus."""
import json
import sqlite3
from datetime import datetime, timedelta

from tools import nokido_statusline as S

NOW = datetime(2026, 12, 13, 10, 0, 0)


def _job(d, jid, pid, started, script="C:/x/tools/forge_ci_reference.py", status="running", log="", rc=False):
    (d / ("%s.log" % jid)).write_text(log, encoding="utf-8")
    (d / ("%s.json" % jid)).write_text(json.dumps({
        "job_id": jid, "script": script, "pid": pid, "status": status, "started": started.isoformat(),
        "log": str(d / ("%s.log" % jid))}), encoding="utf-8")
    if rc:
        (d / ("%s.rc" % jid)).write_text("0", encoding="utf-8")


def test_job_vivant_affiche_age_et_pourcentage(tmp_path):
    _job(tmp_path, "job_a", 11, NOW - timedelta(minutes=12), log="tests/x.py .... [ 17%]\ntests/y.py .. [ 42%]\n")
    out = S._travaux(tmp_path, maintenant=NOW, pid_vivant=lambda p: True)
    assert out == "TRAV CI▶12m 42%"


def test_job_mort_ou_termine_absent(tmp_path):
    _job(tmp_path, "job_mort", 12, NOW - timedelta(minutes=5))
    _job(tmp_path, "job_fini", 13, NOW - timedelta(minutes=5), rc=True)
    _job(tmp_path, "job_done", 14, NOW - timedelta(minutes=5), status="done")
    assert S._travaux(tmp_path, maintenant=NOW, pid_vivant=lambda p: p != 12) == ""


def test_pid_illisible_marque_pas_cache(tmp_path):
    _job(tmp_path, "job_b", None, NOW - timedelta(minutes=3), script="C:/tmp/mesure.py")
    assert S._travaux(tmp_path, maintenant=NOW, pid_vivant=lambda p: True) == "TRAV mesure▶3m?"


def test_plus_de_del_zero(tmp_path, monkeypatch):
    db = tmp_path / "tasks.db"
    cx = sqlite3.connect(db)
    cx.execute("CREATE TABLE tasks (agent TEXT, status TEXT, updated_at TEXT, from_agent TEXT, cause_echec TEXT)")
    cx.execute("INSERT INTO tasks VALUES ('ANTIGRAVITY','failed',?, 'claude', 'TESTS_TOUCHES')",
               ((NOW - timedelta(minutes=30)).isoformat(),))
    cx.commit()
    cx.close()
    monkeypatch.setattr(S, "_ACQUIT", tmp_path / "absent.txt")
    out = S._delegations(db, maintenant=NOW, registre=tmp_path / "absent.json")
    assert "DÉL 0" not in out and out == "✗1 échec(s)/2h : TESTS_TOUCHES"

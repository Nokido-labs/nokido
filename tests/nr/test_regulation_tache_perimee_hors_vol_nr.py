"""NR 21/11 -- le regulateur RAM n'epargne plus un executeur sur une tache PERIMEE (STALE n'est pas en vol).

Mesure : job_0cee27c1 reste `running` dans tasks.db apres le KO d'AGY (15:58:03) et le recyclage de l'executeur
(« drain : aucune delegation en vol ») ; liberer_ram « epargne » NokidoTaskExecutorAntigravity (1,5 Go) 30 min, la
verif harness reste refusee. Regle : hors vol SEULEMENT si bail expire ET pid prouve mort ; tout doute = en vol.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_resource_manager as RM  # noqa: E402

SVC = "NokidoTaskExecutorAntigravity"
PID_MORT = 4_000_000  # au-dela des pid Windows/Linux usuels


def _base(tmp_path, monkeypatch, lignes):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, status TEXT, lease_until TEXT, exec_pid INTEGER, "
              "exec_cree REAL)")
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,?)", lignes)
    c.commit()
    c.close()
    monkeypatch.setattr(RM, "_TASKS_DB_REGUL", str(db))
    monkeypatch.setattr(RM, "_agent_du_service", lambda svc: "ANTIGRAVITY")


def test_bail_expire_et_pid_mort_hors_vol(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, [("t1", "ANTIGRAVITY", "running", str(time.time() - 3600), PID_MORT, None)])
    assert RM._travail_en_vol(SVC) == []
    assert RM._taches_de_l_agent("ANTIGRAVITY") == 0


def test_bail_valide_reste_en_vol(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, [("t2", "ANTIGRAVITY", "running", str(time.time() + 3600), PID_MORT, None)])
    assert RM._travail_en_vol(SVC) == ["t2"]
    assert RM._taches_de_l_agent("ANTIGRAVITY") == 1


def test_pid_vivant_reste_en_vol_meme_bail_expire(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, [("t3", "ANTIGRAVITY", "running", str(time.time() - 3600), os.getpid(), None)])
    assert RM._travail_en_vol(SVC) == ["t3"]


def test_bail_ou_pid_absent_reste_en_vol(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, [("t4", "ANTIGRAVITY", "running", None, PID_MORT, None),
                                  ("t5", "ANTIGRAVITY", "claimed", str(time.time() - 3600), None, None),
                                  ("t6", "ANTIGRAVITY", "running", "illisible", PID_MORT, None)])
    assert sorted(RM._travail_en_vol(SVC)) == ["t4", "t5", "t6"]


def test_pending_compte_toujours_comme_demande(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, [("t7", "ANTIGRAVITY", "pending", None, None, None)])
    assert RM._taches_de_l_agent("ANTIGRAVITY") == 1

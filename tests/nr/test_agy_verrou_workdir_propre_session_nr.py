"""NR — le verrou du workdir agy est TRANCHÉ selon le holder, pas subi en bloc.

Mesures 15/11 : l'executeur ANTIGRAVITY est refusé par SON PROPRE verrou
(« holder VIVANT pid 15644 ») -> failed NEED_HUMAN_APPROVAL ; ou une attente de
verrou tenu par sa propre lignée est traitée comme échec puis réaffectée (MISTRAL).

Règles (verrou et processus FACTICES, registre SQLite de bac à sable) :
  (a) auto-verrou : jamais reporté ; sous plafond on ATTEND, hors plafond la ligne est RENDUE ;
  (b) lignée : sous plafond ATTENDRE (remise en file, ni report compté, ni réaffectation) ;
      hors plafond COUPER l'arbre, reprendre, journaliser ;
  (c) étranger vivant : BLOQUER (pending, jamais failed/NEED_HUMAN_APPROVAL, jamais réaffecté) ;
  (d) mort / pid recyclé : REPRENDRE.
"""
from __future__ import annotations

import ast
import importlib
import os
import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as E  # noqa: E402

lm = importlib.import_module("nokido_agent.app.forge_lock_manager")

MON_PID = os.getpid()


def _mgr(tmp_path: Path) -> "lm.LockManager":
    return lm.LockManager(db_path=tmp_path / "locks.db")


def _pid_mort() -> int:
    import psutil

    for cand in range(999_999, 900_000, -7):
        if not psutil.pid_exists(cand):
            return cand
    pytest.skip("aucun pid libre trouvé — mesure impossible, on ne conclut pas")
    raise AssertionError  # pragma: no cover


def _pid_vivant_etranger() -> tuple[int, float]:
    import psutil

    for pid in psutil.pids():
        if pid in (MON_PID, 0, 4):
            continue
        try:
            boot = psutil.Process(pid).create_time()
        except Exception:  # noqa: BLE001
            continue
        return pid, boot
    pytest.skip("aucun pid étranger lisible — mesure impossible")
    raise AssertionError  # pragma: no cover


# --------------------------------------------------------------------------- #
# 1. verdict PUR                                                               #
# --------------------------------------------------------------------------- #
def test_a_auto_verrou_sous_plafond_attend_ne_reporte_pas():
    verdict, motif = E._trancher_refus_verrou_agy(
        owner="AGY_M2M", holder_pid=MON_PID, etat="VIVANT", age_s=60.0,
        mon_pid=MON_PID, plafond_s=1500.0, descendant=False)
    assert verdict == "ATTENDRE", f"{verdict} ({motif})"
    verdict, _ = E._trancher_refus_verrou_agy(
        owner="AGY_M2M", holder_pid=MON_PID, etat="VIVANT", age_s=None,
        mon_pid=MON_PID, plafond_s=1500.0, descendant=False)
    assert verdict == "ATTENDRE"


def test_a_auto_verrou_hors_plafond_ligne_rendue():
    verdict, motif = E._trancher_refus_verrou_agy(
        owner="AGY_M2M", holder_pid=MON_PID, etat="VIVANT", age_s=2700.0,
        mon_pid=MON_PID, plafond_s=1500.0, descendant=False)
    assert verdict == "RENDRE", f"{verdict} ({motif})"
    assert "plafond" in motif


def test_b_lignee_hors_plafond_est_coupee():
    verdict, motif = E._trancher_refus_verrou_agy(
        owner="AGY_M2M", holder_pid=123456, etat="VIVANT", age_s=2700.0,
        mon_pid=MON_PID, plafond_s=1500.0, descendant=True)
    assert verdict == "COUPER", f"{verdict} ({motif})"


def test_b_lignee_sous_plafond_attend():
    verdict, _ = E._trancher_refus_verrou_agy(
        owner="AGY_M2M", holder_pid=123456, etat="VIVANT", age_s=60.0,
        mon_pid=MON_PID, plafond_s=1500.0, descendant=True)
    assert verdict == "ATTENDRE", "lignée sous plafond : attente, pas de report"


def test_c_etranger_vivant_sous_plafond_est_bloque():
    verdict, _ = E._trancher_refus_verrou_agy(
        owner="AGY_CLI", holder_pid=123456, etat="VIVANT", age_s=60.0,
        mon_pid=MON_PID, plafond_s=1500.0, descendant=False)
    assert verdict == "BLOQUER"
    verdict, _ = E._trancher_refus_verrou_agy(
        owner="AGY_CLI", holder_pid=123456, etat="VIVANT", age_s=99999.0,
        mon_pid=MON_PID, plafond_s=1500.0, descendant=False)
    assert verdict == "BLOQUER", "un étranger n'est jamais coupé, même vieux"


def test_d_holder_mort_est_repris():
    verdict, motif = E._trancher_refus_verrou_agy(
        owner="AGY_M2M", holder_pid=123456, etat="MORT", age_s=9999.0,
        mon_pid=MON_PID, plafond_s=1500.0, descendant=False)
    assert verdict == "REPRENDRE", f"{verdict} ({motif})"


# --------------------------------------------------------------------------- #
# 2. chemin à effet                                                            #
# --------------------------------------------------------------------------- #
def test_d_wrapper_holder_mort_verrou_repris(tmp_path):
    m = _mgr(tmp_path)
    cle = lm.cle_workdir_agy(tmp_path / "arbre")
    assert m.acquerir(cle, "AGY_M2M", timeout=2)
    m._forcer_holder(cle, pid=_pid_mort(), boot=1.0)
    jeton, motif = E._acquerir_verrou_workdir_agy(m, cle, "t_d_mort", timeout_s=2, plafond_s=1500.0)
    assert jeton, motif
    assert motif == ""


def test_d_wrapper_pid_recycle_create_time_different_verrou_repris(tmp_path):
    m = _mgr(tmp_path)
    cle = lm.cle_workdir_agy(tmp_path / "arbre")
    assert m.acquerir(cle, "AGY_M2M", timeout=2)
    m._forcer_holder(cle, pid=MON_PID, boot=1.0)
    jeton, motif = E._acquerir_verrou_workdir_agy(m, cle, "t_d_recycle", timeout_s=2, plafond_s=1500.0)
    assert jeton, motif
    assert motif == ""


def test_c_wrapper_etranger_vivant_bloque_et_garde(tmp_path, monkeypatch):
    m = _mgr(tmp_path)
    cle = lm.cle_workdir_agy(tmp_path / "arbre")
    assert m.acquerir(cle, "AGY_M2M", timeout=2)
    pid_etr, boot_etr = _pid_vivant_etranger()
    m._forcer_holder(cle, pid=pid_etr, boot=boot_etr)
    monkeypatch.setattr(E, "_etat_holder_agy", lambda pid, boot: ("VIVANT", "processus factice vivant"))
    monkeypatch.setattr(E, "_est_de_la_lignee", lambda pid, mon: False)
    coupes: list[int] = []
    monkeypatch.setattr(E, "_couper_arbre", lambda pid: coupes.append(pid) or "coupe factice")
    jeton, motif = E._acquerir_verrou_workdir_agy(m, cle, "t_c_etranger", timeout_s=0.5, plafond_s=1500.0)
    assert jeton is None
    assert "workdir agy deja tenu" in motif and "VIVANT" in motif, motif
    assert not coupes


def test_b_wrapper_lignee_hors_plafond_coupee_verrou_repris_ligne_dite(tmp_path, monkeypatch, caplog):
    m = _mgr(tmp_path)
    cle = lm.cle_workdir_agy(tmp_path / "arbre")
    assert m.acquerir(cle, "AGY_M2M", timeout=2)
    pid_etr, boot_etr = _pid_vivant_etranger()
    m._forcer_holder(cle, pid=pid_etr, boot=boot_etr)
    monkeypatch.setattr(E, "_etat_holder_agy", lambda pid, boot: ("VIVANT", "processus factice vivant"))
    monkeypatch.setattr(E, "_est_de_la_lignee", lambda pid, mon: True)
    coupes: list[int] = []

    def _coupe_factice(pid):
        coupes.append(pid)
        m._forcer_holder(cle, pid=_pid_mort(), boot=1.0)
        return "arbre coupe (factice)"

    monkeypatch.setattr(E, "_couper_arbre", _coupe_factice)
    jeton, motif = E._acquerir_verrou_workdir_agy(m, cle, "t_b_coupe", timeout_s=1, plafond_s=0.0)
    assert jeton, motif
    assert motif == ""
    assert coupes == [pid_etr]
    assert "COUPEE" in caplog.text


def test_a_wrapper_auto_verrou_hors_plafond_rendu_pas_reporte(tmp_path, monkeypatch):
    m = _mgr(tmp_path)
    cle = lm.cle_workdir_agy(tmp_path / "arbre")
    vieux = m.acquerir(cle, "AGY_M2M", timeout=2)
    assert vieux
    monkeypatch.setattr(E, "_est_de_la_lignee", lambda pid, mon: pid == mon)
    time.sleep(0.05)
    jeton, motif = E._acquerir_verrou_workdir_agy(m, cle, "t_a_rendu", timeout_s=1, plafond_s=0.0)
    assert jeton, motif
    assert motif == ""
    st = m.get_state(cle)
    assert st.state == "LOCKED" and st.holder_pid == MON_PID
    assert st.owner_token != vieux


def test_a_wrapper_auto_verrou_sous_plafond_attend_sa_fin(tmp_path, monkeypatch):
    m = _mgr(tmp_path)
    cle = lm.cle_workdir_agy(tmp_path / "arbre")
    assert m.acquerir(cle, "AGY_M2M", timeout=2)
    monkeypatch.setattr(E, "_est_de_la_lignee", lambda pid, mon: pid == mon)
    time.sleep(0.05)
    jeton, motif = E._acquerir_verrou_workdir_agy(m, cle, "t_a_attendu", timeout_s=0.5, plafond_s=0.4)
    assert jeton, motif
    assert motif == ""


# --------------------------------------------------------------------------- #
# 3. NOUVEAU : lignée sous plafond -> la tâche reste pending, sans report      #
# --------------------------------------------------------------------------- #
def _base_taches(tmp_path, monkeypatch, status="running"):
    chemin = tmp_path / "tasks.db"
    c = sqlite3.connect(str(chemin))
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, reports INTEGER DEFAULT 0, result TEXT)")
    c.execute("INSERT INTO tasks (id, agent, status, reports) VALUES ('t1', 'ANTIGRAVITY', ?, 3)", (status,))
    c.commit()
    c.close()

    def _db_factice():
        conn = sqlite3.connect(str(chemin))
        conn.row_factory = sqlite3.Row
        return conn

    monkeypatch.setattr(E, "_db", _db_factice)
    return chemin


def test_lignee_sous_plafond_tache_reste_pending_sans_report_ni_reaffectation(tmp_path, monkeypatch):
    chemin = _base_taches(tmp_path, monkeypatch)
    m = _mgr(tmp_path)
    cle = lm.cle_workdir_agy(tmp_path / "arbre")
    pid_l, boot_l = _pid_vivant_etranger()
    assert m.acquerir(cle, "AGY_M2M", timeout=2)
    m._forcer_holder(cle, pid=pid_l, boot=boot_l)
    monkeypatch.setattr(E, "_est_de_la_lignee", lambda pid, mon: True)
    coupes: list[int] = []
    monkeypatch.setattr(E, "_couper_arbre", lambda pid: coupes.append(pid) or "x")
    reaff: list = []
    monkeypatch.setattr(E, "_reaffecter", lambda *a, **k: reaff.append(a) or "REAFFECTEE")

    jeton, motif = E._acquerir_verrou_workdir_agy(m, cle, "t1", timeout_s=0.3, plafond_s=1500.0)
    assert jeton is None and motif
    assert E._remettre_en_file({"id": "t1"}, motif) == "EN_ATTENTE"

    st, rep = sqlite3.connect(str(chemin)).execute("SELECT status, reports FROM tasks WHERE id='t1'").fetchone()
    assert st == "pending", "la tâche reste en file"
    assert rep == 3, "aucun report compté"
    assert not reaff, "aucune réaffectation"
    assert not coupes, "lignée sous plafond : rien n'est coupé"


def test_remise_en_file_ne_reaffecte_jamais_meme_au_dela_du_plafond_de_reports(tmp_path, monkeypatch):
    chemin = _base_taches(tmp_path, monkeypatch)
    monkeypatch.setattr(E, "_MAX_REPORTS", 0)
    reaff: list = []
    monkeypatch.setattr(E, "_reaffecter", lambda *a, **k: reaff.append(a) or "REAFFECTEE")
    assert E._remettre_en_file({"id": "t1"}, "etranger vivant") == "EN_ATTENTE"
    assert not reaff
    assert sqlite3.connect(str(chemin)).execute("SELECT status FROM tasks WHERE id='t1'").fetchone()[0] == "pending"


# --------------------------------------------------------------------------- #
# 4. câblage                                                                   #
# --------------------------------------------------------------------------- #
def test_le_refus_de_verrou_est_tranche_dans_la_delegation():
    src = (ROOT / "tools" / "forge_task_executor.py").read_text(encoding="utf-8", errors="replace")
    fn = next(n for n in ast.walk(ast.parse(src))
              if isinstance(n, ast.FunctionDef) and n.name == "_delegate_to_agy")
    corps = ast.get_source_segment(src, fn)
    assert "_acquerir_verrou_workdir_agy(" in corps
    assert "_remettre_en_file(" in corps
    assert "_reporter(task, f\"workdir agy" not in corps, "plus de report compté pour ce motif"

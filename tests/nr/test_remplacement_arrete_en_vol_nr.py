# -*- coding: utf-8 -*-
"""NR : une tache remplacee EN VOL est arretee (ou son rendu ignore) ; son statut reste `superseded`."""
import importlib
import json
import sqlite3
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

E = importlib.import_module("forge_task_executor")


def _base(tmp_path, monkeypatch, statut):
    f = tmp_path / "tasks.db"
    c = sqlite3.connect(str(f))
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, status TEXT, remplacee_par TEXT, description TEXT,"
              " result TEXT, attempt INTEGER, updated_at TEXT, next_retry_at TEXT)")
    c.execute("INSERT INTO tasks (id, agent, status, remplacee_par, description) VALUES"
              " ('t1', 'CLAUDE_HEADLESS', ?, 't2', '')", (statut,))
    c.commit()
    c.close()

    def _db():
        co = sqlite3.connect(str(f))
        co.row_factory = sqlite3.Row
        return co
    monkeypatch.setattr(E, "_db", _db)
    return f


def _statut(f):
    c = sqlite3.connect(str(f))
    try:
        return c.execute("SELECT status FROM tasks WHERE id='t1'").fetchone()[0]
    finally:
        c.close()


def _espions(monkeypatch):
    appels = []
    for nom in ("_hub_call", "_reaffecter_apres_surface", "_tenter_relance_apres_red"):
        monkeypatch.setattr(E, nom, lambda *a, _n=nom, **k: appels.append(_n))
    return appels


def test_rendu_tardif_ni_applique_ni_emis(tmp_path, monkeypatch):
    f = _base(tmp_path, monkeypatch, "superseded")
    appels = _espions(monkeypatch)
    E._clore_delegation("t1", "jeton", False, "ERR_INTERNAL 429 quota", intent="ERR_INTERNAL")
    assert _statut(f) == "superseded"
    assert appels == []


def test_tache_non_remplacee_close_normalement(tmp_path, monkeypatch):
    f = _base(tmp_path, monkeypatch, "running")
    appels = _espions(monkeypatch)
    E._clore_delegation("t1", "jeton", False, "ERR_INTERNAL tests rouges", intent="ERR_INTERNAL")
    assert _statut(f) == "failed"
    assert "_hub_call" in appels


def test_refus_de_reaffectation_n_ecrase_pas_superseded(tmp_path, monkeypatch):
    f = _base(tmp_path, monkeypatch, "superseded")
    E._refuser_reaffectation_reservee({"id": "t1"}, "CLAUDE_HEADLESS", "motif")
    assert _statut(f) == "superseded"


def test_sonde_d_identite_n_ecrase_pas_superseded(tmp_path, monkeypatch):
    f = _base(tmp_path, monkeypatch, "superseded")
    E._conclure_sonde_identite({"id": "t1", "agent": "X"}, "Y", "motif")
    assert _statut(f) == "superseded"


def _jobs(tmp_path):
    a, b = tmp_path / "claude_t1.json", tmp_path / "claude_autre.json"
    for j in (a, b):
        j.write_text("{}", encoding="utf-8")
        j.with_suffix(".started").write_text("1", encoding="utf-8")
    return a, b


def test_seul_le_job_de_la_tache_remplacee_est_annule(tmp_path, monkeypatch):
    f = _base(tmp_path, monkeypatch, "running")
    monkeypatch.setattr(E, "_POLL_HARNESS_S", 0.05)
    monkeypatch.setattr(E, "touch_progress", lambda *_: None)
    a, b = _jobs(tmp_path)

    def _remplacer():       # remplacement PENDANT l'attente
        c = sqlite3.connect(str(f))
        c.execute("UPDATE tasks SET status='superseded' WHERE id='t1'")
        c.commit()
        c.close()
    threading.Timer(0.2, _remplacer).start()
    E._attendre_harness(a, 1.0, attente_file_s=1, task_id="t1")
    assert a.with_suffix(".cancel").exists()
    assert not b.with_suffix(".cancel").exists()


def test_tache_non_remplacee_jamais_annulee(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, "running")
    monkeypatch.setattr(E, "_POLL_HARNESS_S", 0.05)
    monkeypatch.setattr(E, "touch_progress", lambda *_: None)
    a, _b = _jobs(tmp_path)
    assert E._attendre_harness(a, 0.2, attente_file_s=1, task_id="t1") is None
    assert not a.with_suffix(".cancel").exists()


def test_job_encore_en_file_sort_de_la_file(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, "superseded")
    monkeypatch.setattr(E, "_POLL_HARNESS_S", 0.05)
    job = tmp_path / "claude_t1.json"
    job.write_text("{}", encoding="utf-8")
    res = E._attendre_harness(job, 5, attente_file_s=5, task_id="t1")
    assert res["annule"] is True and job.with_suffix(".done").exists()


def test_relance_purge_le_marqueur_d_annulation(tmp_path):
    job = tmp_path / "claude_t1.json"
    job.with_suffix(".cancel").write_text("1", encoding="utf-8")
    E._purger_marqueurs_harness(job)
    assert not job.with_suffix(".cancel").exists()


class _Faux:
    """Harnais factice : tourne jusqu'a ce que SON pid soit coupe."""
    backend = "faux"

    def __init__(self, pid, coupes):
        self.pid, self.coupes = pid, coupes
        self._b = type("B", (), {"proc": type("P", (), {"pid": pid})()})()

    def start(self):
        pass

    def read(self, _t):
        time.sleep(0.02)
        return ""

    def alive(self):
        return self.pid not in self.coupes

    def stop(self):
        pass


def test_worker_coupe_le_pid_du_job_annule_seulement(tmp_path, monkeypatch):
    W = importlib.import_module("forge_harness_worker")
    H = importlib.import_module("nokido_agent.app.forge_cli_harness")
    coupes = []
    monkeypatch.setattr(H, "harness_for", lambda *a, **k: _Faux(4242, coupes))
    monkeypatch.setattr(H, "kill_tree", coupes.append)
    marqueur = tmp_path / "claude_t1.cancel"
    minuteur = threading.Timer(0.3, lambda: marqueur.write_text("1", encoding="utf-8"))
    minuteur.start()
    t0 = time.time()
    res = W.process_job({"agent": "claude", "timeout": 20, "_annulation": str(marqueur)})
    assert time.time() - t0 < 10
    assert coupes == [4242]
    assert res["ok"] is False and res["annule"] is True


def test_worker_ne_lance_pas_un_job_deja_annule(tmp_path, monkeypatch):
    W = importlib.import_module("forge_harness_worker")
    monkeypatch.setattr(W, "JOBS", tmp_path)
    # Hermetique : ni veto de sommeil reel ni journal du poste ; le journal de piles est REFUSE, comme sous un compte
    # sans droit sur logs/. L'annulation doit survivre a ce refus.
    monkeypatch.setattr(W, "_poser_veto", lambda *a, **k: None)
    monkeypatch.setattr(W, "_lever_veto", lambda *a, **k: None)
    monkeypatch.setattr(W, "_battre_tant_que", lambda *a, **k: None)

    def _refuse():
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(W, "_fichier_chien", _refuse)
    monkeypatch.setattr(W, "process_job", lambda *a, **k: (_ for _ in ()).throw(AssertionError("lance")))
    job = tmp_path / "claude_t1.json"
    job.write_text(json.dumps({"agent": "claude"}), encoding="utf-8")
    job.with_suffix(".cancel").write_text("1", encoding="utf-8")
    W._run_pending()
    assert json.loads(job.with_suffix(".result.json").read_text(encoding="utf-8"))["annule"] is True

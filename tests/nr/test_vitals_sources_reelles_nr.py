# -*- coding: utf-8 -*-
"""NR des SOURCES REELLES des canaux C (owner 24/11).

Constat des jobs job_1d235c20586b / job_af8baf0abdc8 : 34 canaux exportes sur 42,
et grp_embedding / grp_jobs lisaient des fichiers INVENTES
(`sandbox/embedding_drain_state.json`, `sandbox/task_queue.db`, `sandbox/jobs.db`)
qui n'existent nulle part dans le corps. Un canal toujours absent n'est pas une
panne visible : il sort silencieusement de la serie, donc de la regulation.

Ces tests appellent les VRAIES fonctions sur des FIXTURES (tmp_path). Ils ne
prouvent pas que la machine produit ces fichiers ; ils prouvent que le module lit
les BONS et qu'il distingue ABSENT (illisible) de 0 (mesure a zero) -- la regle
des trois etats du module.
"""
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import forge_vitals_channels as v  # noqa: E402


def _racine(tmp_path, monkeypatch):
    """Pose _ROOT sur une fausse racine Nokido et rend son dossier sandbox."""
    monkeypatch.setattr(v, "_ROOT", tmp_path, raising=True)
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    return sandbox


# ---------------------------------------------------------------------------
# grp_jobs : taches en attente -> sandbox/tasks.db (table tasks, idx_tasks_status)
# ---------------------------------------------------------------------------


def _tasks_db(path, statuts):
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("CREATE TABLE tasks (id INTEGER PRIMARY KEY, status TEXT)")
        conn.execute("CREATE INDEX idx_tasks_status ON tasks(status)")
        conn.executemany("INSERT INTO tasks(status) VALUES (?)", [(s,) for s in statuts])
        conn.commit()
    finally:
        conn.close()


def test_taches_en_attente_lit_tasks_db(tmp_path, monkeypatch):
    sandbox = _racine(tmp_path, monkeypatch)
    _tasks_db(sandbox / "tasks.db", ["pending", "pending", "running", "done"])
    vals, _note = v.grp_jobs({})
    assert vals["tqenq"] == 2.0, "tqenq doit compter les seules taches 'pending' de tasks.db"


def test_tasks_db_illisible_laisse_le_canal_absent(tmp_path, monkeypatch):
    sandbox = _racine(tmp_path, monkeypatch)
    (sandbox / "tasks.db").write_bytes(b"ceci n'est pas une base sqlite")
    vals, note = v.grp_jobs({})
    assert "tqenq" not in vals, "une base illisible ne se lit pas comme '0 tache en attente'"
    assert "tasks.db illisible" in note


# ---------------------------------------------------------------------------
# grp_jobs : jobs recents -> sandbox/jobs/job_*.json (mtime < 2 h)
# ---------------------------------------------------------------------------


def _job(dossier, nom, statut, age_s=0.0):
    p = dossier / nom
    p.write_text(json.dumps({"status": statut, "id": nom}), encoding="utf-8")
    if age_s:
        t = time.time() - age_s
        os.utime(p, (t, t))
    return p


def test_jobs_recents_comptes_par_statut(tmp_path, monkeypatch):
    sandbox = _racine(tmp_path, monkeypatch)
    d = sandbox / "jobs"
    d.mkdir()
    _job(d, "job_a.json", "running")
    _job(d, "job_b.json", "queued")
    _job(d, "job_c.json", "pending")
    _job(d, "job_vieux.json", "running", age_s=3 * 3600)
    vals, _note = v.grp_jobs({})
    assert vals["jbact"] == 1.0, "seul le job 'running' de moins de 2 h est actif"
    assert vals["jbenq"] == 2.0, "'queued' et 'pending' de moins de 2 h attendent"


def test_dossier_jobs_lu_sans_job_recent_rend_zero(tmp_path, monkeypatch):
    sandbox = _racine(tmp_path, monkeypatch)
    d = sandbox / "jobs"
    d.mkdir()
    _job(d, "job_vieux.json", "running", age_s=3 * 3600)
    vals, note = v.grp_jobs({})
    assert vals["jbact"] == 0.0 and vals["jbenq"] == 0.0, (
        "dossier LU sans job recent = mesure a zero, pas une absence")
    assert note == ""


def test_dossier_jobs_absent_laisse_les_canaux_absents(tmp_path, monkeypatch):
    _racine(tmp_path, monkeypatch)
    vals, note = v.grp_jobs({})
    assert "jbact" not in vals and "jbenq" not in vals
    assert "jobs" in note


# ---------------------------------------------------------------------------
# grp_embedding : sandbox/embed_auto_trigger.heartbeat (une ligne JSON)
# ---------------------------------------------------------------------------


def _heartbeat(sandbox, passes, *, abstention=None, sondage=None):
    last = {"embedded": 1, "errors": 0}
    if abstention:
        last["abstention"] = abstention
    if sondage:
        last["sondage"] = sondage
    ligne = {
        "passes": passes,
        "session_embedded": 10,
        "session_errors": 0,
        "last_pass": last,
        "ram_pct": 55.0,
    }
    p = sandbox / "embed_auto_trigger.heartbeat"
    p.write_text(json.dumps(ligne) + "\n", encoding="utf-8")
    return p


def test_embedding_sondages_sautes_entre_deux_mesures(tmp_path, monkeypatch):
    sandbox = _racine(tmp_path, monkeypatch)
    prev = {}
    _heartbeat(sandbox, 10)
    vals, _note = v.grp_embedding(prev)
    assert "emskp" not in vals, "au premier passage il n'y a pas de delta : None, jamais 0"
    _heartbeat(sandbox, 14, abstention="RAM 91.2 % >= 85 %")
    vals, _note = v.grp_embedding(prev)
    assert vals["emskp"] == 20.0, "1 passe sautee pour 4 passes executees = 20 %"
    _heartbeat(sandbox, 18)
    vals, _note = v.grp_embedding(prev)
    assert vals["emskp"] == 0.0, "aucune abstention sur le delta : zero MESURE, present"


def test_embedding_sondage_ecarte_compte_comme_saute(tmp_path, monkeypatch):
    sandbox = _racine(tmp_path, monkeypatch)
    prev = {}
    _heartbeat(sandbox, 5)
    v.grp_embedding(prev)
    _heartbeat(sandbox, 6, sondage="saute:rowid_inchange")
    vals, _note = v.grp_embedding(prev)
    assert vals["emskp"] == 50.0, "le sondage ecarte (sondage='saute:...') est une passe sautee"


def test_embedding_reliquat_reste_absent_sans_balayage(tmp_path, monkeypatch):
    sandbox = _racine(tmp_path, monkeypatch)
    p = _heartbeat(sandbox, 3)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["reliquat"] = 12345
    p.write_text(json.dumps(data) + "\n", encoding="utf-8")
    vals, _note = v.grp_embedding({})
    assert "emrel" not in vals, (
        "le reliquat exige %NOKIDO_DATA%\embeddings.db, interdit au balayage : le canal reste ABSENT")


def test_heartbeat_absent_laisse_le_groupe_absent(tmp_path, monkeypatch):
    _racine(tmp_path, monkeypatch)
    vals, note = v.grp_embedding({})
    assert vals == {}
    assert "embed_auto_trigger.heartbeat" in note


# ---------------------------------------------------------------------------
# grp_modeles : mdtrt depuis /slots (is_processing)
# ---------------------------------------------------------------------------


def test_modeles_en_traitement_compte_les_slots(tmp_path, monkeypatch):
    monkeypatch.setattr(v, "_ENTETES_LLAMA", {}, raising=True)
    f = tmp_path / "slots.json"
    f.write_text(json.dumps([{"is_processing": True}, {"is_processing": False},
                             {"is_processing": True}]), encoding="utf-8")
    monkeypatch.setattr(v, "_URL_SLOTS", f.as_uri(), raising=True)
    vals, _note = v.grp_modeles({})
    assert vals["mdtrt"] == 2.0


def test_modeles_en_traitement_zero_quand_aucun_slot_travaille(tmp_path, monkeypatch):
    monkeypatch.setattr(v, "_ENTETES_LLAMA", {}, raising=True)
    f = tmp_path / "slots.json"
    f.write_text(json.dumps([{"is_processing": False}, {"is_processing": False}]),
                 encoding="utf-8")
    monkeypatch.setattr(v, "_URL_SLOTS", f.as_uri(), raising=True)
    vals, _note = v.grp_modeles({})
    assert vals["mdtrt"] == 0.0, "des /slots lus sans travail = mesure a zero, pas une absence"


def test_modeles_en_traitement_absent_si_slots_illisibles(tmp_path, monkeypatch):
    monkeypatch.setattr(v, "_ENTETES_LLAMA", {}, raising=True)
    monkeypatch.setattr(v, "_URL_SLOTS", (tmp_path / "inexistant.json").as_uri(), raising=True)
    vals, _note = v.grp_modeles({})
    assert "mdtrt" not in vals, "aucun /slots lisible : canal ABSENT, jamais 0"
    assert "mdchg" in vals, "les autres canaux modeles restent mesures : l'absence est LOCALE"


# ---------------------------------------------------------------------------
# garde anti-reinvention : les chemins sans source reelle ne reviennent pas
# ---------------------------------------------------------------------------


def test_les_chemins_inventes_ne_reviennent_pas():
    src = Path(v.__file__).read_text(encoding="utf-8", errors="ignore")
    for fantome in ("task_queue.db", "jobs.db", "embedding_drain_state.json"):
        assert fantome not in src, "chemin sans source reelle revenu dans le module : %s" % fantome

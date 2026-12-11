# -*- coding: utf-8 -*-
"""NR N13 : admission des delegations par lourdeur estimee x capacite machine (owner 23/11).

Verifie (avec faux tasks.db et faux capteurs, 100 % hermetique) :
1. `estimer_lourdeur` est deterministe et rend {lourdeur, raisons} depuis taille S/M/L,
   signaux de la consigne (Playwright/Chromium, RAG/Qdrant, pytest, nombre de fichiers),
   et historique MESURE de l'agent (duree_s / rss_mo dans tasks.db et journaux).
2. 4 taches lourdes, plafond 3 (reglable) -> 3 demarrent, la 4e reste `pending` avec
   motif « attente de capacité » visible (jamais refusee, jamais perdue), independant
   de l'agent ou du LLM delegant.
3. CPU (ou RAM) au-dessus du seuil -> une tache lourde attend (`pending` + motif),
   une tache legere passe quand meme.
4. Capacite revenue -> la tache lourde en attente demarre et son `motif_attente` s'efface.
5. Visibilite : `task status`, vue des delegations (`forge_job_watch_cli`), et `task assign`
   (lourdeur estimee + position dans la file).
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sqlite3
import sys
import threading
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import forge_lane_admission as LA  # noqa: E402
import forge_job_watch_cli as WCLI  # noqa: E402
from app.forge_mcp_registry import ToolRegistry  # noqa: E402


SCHEMA_TASKS = (
    "CREATE TABLE tasks ("
    "id TEXT PRIMARY KEY, description TEXT, agent TEXT, status TEXT DEFAULT 'pending', "
    "result TEXT, created_at TEXT, updated_at TEXT, job_id TEXT, from_agent TEXT, "
    "scorecard_json TEXT, lease_until TEXT, attempt INTEGER DEFAULT 0, "
    "checkpoint TEXT DEFAULT '{}', progress_at TEXT, from_ring INTEGER, "
    "reaffectations TEXT, reports INTEGER DEFAULT 0, taille TEXT, modele TEXT, "
    "effort TEXT, cout_usd REAL, cout_etat TEXT, verdict_effet TEXT, "
    "exec_pid INTEGER, exec_cree REAL, garde INTEGER DEFAULT 0)"
)

SANTE_CALME = {"cpu_pct": 20.0, "ram_pct": 45.0, "ram_dispo_gb": 12.0, "source": "test"}
SANTE_CPU_HAUT = {"cpu_pct": 96.0, "ram_pct": 45.0, "ram_dispo_gb": 12.0, "source": "test"}
SANTE_RAM_HAUTE = {"cpu_pct": 25.0, "ram_pct": 92.0, "ram_dispo_gb": 1.2, "source": "test"}


def _charger_executor():
    spec = importlib.util.spec_from_file_location("forge_task_executor_n13_nr", RACINE / "tools" / "forge_task_executor.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.signal = types.SimpleNamespace(signal=lambda *a, **k: None, SIGINT=None, SIGTERM=None)
    mod._wt_orphelins = lambda *a, **k: []
    return mod


def _creer_db(tmp_path: Path, name: str = "tasks.db") -> Path:
    db_path = tmp_path / name
    conn = sqlite3.connect(str(db_path))
    conn.execute(SCHEMA_TASKS)
    conn.commit()
    conn.close()
    return db_path


def _isoler_executor(TE, tmp_path: Path, db_path: Path, monkeypatch, parallel: int = 4):
    monkeypatch.setattr(TE, "ROOT", tmp_path)
    monkeypatch.setattr(TE, "TASKS_DB", db_path)
    monkeypatch.setattr(TE, "LAFORGE_TASK_PARALLEL", parallel)
    monkeypatch.setattr(TE, "_load_token", lambda: "fake_token")
    monkeypatch.setattr(TE, "_hb_file", lambda ag: tmp_path / "hb")
    monkeypatch.setattr(TE, "reclaim_expired", lambda: {"reprises": 0, "abandonnees": 0})
    monkeypatch.setattr(TE, "requalifier_orphelines", lambda ag: {"requalifiees": [], "abstenues": []})
    monkeypatch.setattr(TE, "_palier_pression", lambda: "CALME")
    monkeypatch.setattr(TE, "_reclamation_permise", lambda palier: True)
    monkeypatch.setattr(TE, "_peut_lancer_agy", lambda: (True, "disponible"))
    monkeypatch.setattr(TE, "_executeur_suspendu", lambda ag: None)
    monkeypatch.setattr(TE, "_etape_de_fond", lambda nom, fn, si_ko: True)
    monkeypatch.setattr(TE, "_estampiller_proprietaire", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_publier_tache", lambda *a, **k: None)
    faux_hb = types.ModuleType("nokido_agent.app.forge_heartbeat")
    faux_hb.beat_daemon = lambda *a, **k: True
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_heartbeat", faux_hb)


def test_lourdeur_deterministe_et_rend_ses_raisons(tmp_path):
    """Lourdeur : taille S/M/L, signaux consigne, historique mesure tasks.db & journaux, deterministe."""
    db_path = _creer_db(tmp_path, "hist.db")
    conn = sqlite3.connect(str(db_path))
    conn.execute("ALTER TABLE tasks ADD COLUMN duree_s REAL")
    conn.execute("ALTER TABLE tasks ADD COLUMN rss_mo REAL")
    for i in range(3):
        conn.execute(
            "INSERT INTO tasks (id, agent, description, status, duree_s, rss_mo) VALUES (?, ?, ?, 'completed', ?, ?)",
            (f"past_{i}", "AGY_LOURD", "ancienne tache", 420.0, 1500.0),
        )
    conn.commit()

    # 1. Legere
    e_legere = LA.estimer_lourdeur("taille: S\ncorriger faute de frappe")
    assert e_legere["lourdeur"] == "legere"
    assert e_legere["est_lourde"] is False
    assert any("taille declaree S" in r for r in e_legere["raisons"])
    assert e_legere == LA.estimer_lourdeur("taille: S\ncorriger faute de frappe")

    # 2. Taille L -> lourde avec raison explicite
    e_L = LA.estimer_lourdeur("taille: L\nrefactorisation")
    assert e_L["lourdeur"] == "lourde" and e_L["est_lourde"] is True
    assert any("taille declaree L" in r for r in e_L["raisons"])

    # 3. Signaux de consigne (Playwright + RAG + pytest + fichiers)
    e_sig = LA.estimer_lourdeur(
        "Lancer playwright chromium et reindexer qdrant avec pytest sur "
        "app/a.py app/b.py tools/c.py tools/d.py tests/e.py"
    )
    assert e_sig["lourdeur"] == "lourde" and e_sig["est_lourde"] is True
    texte_raisons = " | ".join(e_sig["raisons"])
    assert "Playwright/Chromium" in texte_raisons
    assert "RAG/Qdrant" in texte_raisons
    assert "pytest/sous-processus" in texte_raisons
    assert "fichiers cites" in texte_raisons

    # 4. Historique mesure dans tasks.db pousse une tache S sur AGY_LOURD vers lourde
    e_hist_db = LA.estimer_lourdeur("taille: S\npetite modif", agent="AGY_LOURD", conn=conn)
    assert e_hist_db["lourdeur"] == "lourde" and e_hist_db["est_lourde"] is True
    assert any("historique AGY_LOURD" in r and "duree" in r for r in e_hist_db["raisons"])
    assert any("historique AGY_LOURD" in r and "RSS" in r for r in e_hist_db["raisons"])
    conn.close()

    # 5. Historique mesure depuis journaux d'executeur
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    (logs_dir / "task_executor_codex_lourd.log").write_text(
        "2026-11-23 21:00:00 [TaskExec] INFO   [metrics] agent=CODEX_LOURD task=job_1 duree_s=650.0 rss_mo=1280.0\n",
        encoding="utf-8",
    )
    e_hist_log = LA.estimer_lourdeur("taille: S\npetite modif", agent="CODEX_LOURD", logs_dir=logs_dir)
    assert e_hist_log["lourdeur"] == "lourde" and e_hist_log["est_lourde"] is True
    assert any("historique CODEX_LOURD" in r for r in e_hist_log["raisons"])


def test_quatre_taches_lourdes_plafond_trois_la_quatrieme_attend(tmp_path, monkeypatch):
    """4 taches lourdes, plafond 3 (independant de l'agent) -> 3 demarrent, la 4e reste pending avec motif."""
    monkeypatch.setattr(LA, "_get_system_health", lambda: dict(SANTE_CALME))
    monkeypatch.setattr(LA, "_journaliser_refus", lambda *a, **k: None)
    monkeypatch.setenv("LAFORGE_MAX_HEAVY_IN_FLIGHT", "3")

    TE = _charger_executor()
    db_path = _creer_db(tmp_path, "plafond.db")
    conn = sqlite3.connect(str(db_path))
    agents = ["ANTIGRAVITY", "CODEX", "CLAUDE_HEADLESS", "OPENCODE_GLM"]
    for i, ag in enumerate(agents, 1):
        conn.execute(
            "INSERT INTO tasks (id, agent, description, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
            (f"heavy_{i}", ag, f"taille: L\nlot lourd {i} avec playwright", f"2026-11-23T22:00:0{i}"),
        )
    conn.commit()
    conn.row_factory = sqlite3.Row

    # Les 3 premieres (sur des agents differents !) passent
    for i, ag in enumerate(agents[:3], 1):
        assert TE._reclamer(conn, f"heavy_{i}", ag, {"sub": ag, "prouve": True}, enforce=True) is True

    # La 4e doit rester pending avec motif « attente de capacité »
    assert TE._reclamer(conn, "heavy_4", agents[3], {"sub": agents[3], "prouve": True}, enforce=True) is False
    row4 = conn.execute("SELECT status, lourdeur, motif_attente FROM tasks WHERE id='heavy_4'").fetchone()
    assert row4["status"] == "pending"
    assert row4["lourdeur"] == "lourde"
    assert row4["motif_attente"] and "attente de capacité" in row4["motif_attente"]
    assert "3/3" in row4["motif_attente"]

    # Une tache legere reste admise malgre les 3 lourdes en vol
    conn.execute(
        "INSERT INTO tasks (id, agent, description, status, created_at) VALUES ('light_1', 'CODEX', 'taille: S\nfix', 'pending', '2026-11-23T22:00:05')"
    )
    conn.commit()
    assert TE._reclamer(conn, "light_1", "CODEX", {"sub": "CODEX", "prouve": True}, enforce=True) is True
    conn.close()


def test_cpu_sature_lourde_attend_legere_passe_puis_capacite_revenue_lourde_demarre(tmp_path, monkeypatch):
    """CPU > seuil -> une lourde attend (pending + motif), une legere passe ; capacite revenue -> lourde demarre."""
    etat_sante = dict(SANTE_CPU_HAUT)
    monkeypatch.setattr(LA, "_get_system_health", lambda: dict(etat_sante))
    monkeypatch.setattr(LA, "_journaliser_refus", lambda *a, **k: None)
    monkeypatch.setenv("LAFORGE_MAX_HEAVY_IN_FLIGHT", "3")

    TE = _charger_executor()
    db_path = _creer_db(tmp_path, "cpu.db")
    _isoler_executor(TE, tmp_path, db_path, monkeypatch, parallel=4)

    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "INSERT INTO tasks (id, agent, description, status, created_at) VALUES "
        "('t_heavy', 'ANTIGRAVITY', 'taille: L\nplaywright + pytest', 'pending', '2026-11-23T22:01:00')"
    )
    conn.execute(
        "INSERT INTO tasks (id, agent, description, status, created_at) VALUES "
        "('t_light', 'ANTIGRAVITY', 'taille: S\npetit patch', 'pending', '2026-11-23T22:01:01')"
    )
    conn.commit()
    conn.close()

    demarrages = []
    lock = threading.Lock()
    ev_light = threading.Event()
    ev_heavy = threading.Event()

    def faux_preparer_worktree(agent, task_id):
        pass

    def faux_avec_worktree_tache(agent, task, token, action):
        action()

    def faux_delegate_to_agy(task, token):
        tid = task["id"]
        with lock:
            demarrages.append(tid)
        if tid == "t_light":
            ev_light.set()
        elif tid == "t_heavy":
            ev_heavy.set()

    monkeypatch.setattr(TE, "_preparer_worktree", faux_preparer_worktree)
    monkeypatch.setattr(TE, "_avec_worktree_tache", faux_avec_worktree_tache)
    monkeypatch.setattr(TE, "_delegate_to_agy", faux_delegate_to_agy)

    # 1. CPU a 96 % : la tache lourde attend, la legere passe dans le MEME tour
    TE.run_loop(agent_filter="ANTIGRAVITY", once=True)
    TE._pool_delegations.shutdown(wait=True)

    assert ev_light.is_set(), "la tache legere aurait du demarrer malgre le CPU haut"
    assert "t_light" in demarrages
    assert "t_heavy" not in demarrages

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    row_h = conn.execute("SELECT status, lourdeur, motif_attente FROM tasks WHERE id='t_heavy'").fetchone()
    conn.close()
    assert row_h["status"] == "pending"
    assert row_h["lourdeur"] == "lourde"
    assert row_h["motif_attente"] and "attente de capacité" in row_h["motif_attente"]
    assert "CPU" in row_h["motif_attente"]

    # 2. Capacite revenue (CPU retombe a 20 %) : la tache lourde demarre et motif_attente s'efface
    etat_sante.update(SANTE_CALME)
    # Re-creer le pool pour le second run_loop(once=True) apres shutdown du test precedent
    from concurrent.futures import ThreadPoolExecutor
    TE._pool_delegations = ThreadPoolExecutor(max_workers=4, thread_name_prefix="test_n13")
    TE.run_loop(agent_filter="ANTIGRAVITY", once=True)
    TE._pool_delegations.shutdown(wait=True)

    assert ev_heavy.is_set(), "la tache lourde aurait du demarrer une fois la capacite revenue"
    assert "t_heavy" in demarrages

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    row_h2 = conn.execute("SELECT status, motif_attente FROM tasks WHERE id='t_heavy'").fetchone()
    conn.close()
    assert row_h2["status"] == "running"
    assert row_h2["motif_attente"] is None


def test_ram_saturee_bloque_lourde_et_laisse_passer_legere(tmp_path, monkeypatch):
    """RAM > seuil -> lourde attend, legere passe (check unitaire direct via _reclamer)."""
    monkeypatch.setattr(LA, "_get_system_health", lambda: dict(SANTE_RAM_HAUTE))
    monkeypatch.setattr(LA, "_journaliser_refus", lambda *a, **k: None)

    TE = _charger_executor()
    db_path = _creer_db(tmp_path, "ram.db")
    monkeypatch.setattr(TE, "_estampiller_proprietaire", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_publier_tache", lambda *a, **k: None)

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("INSERT INTO tasks (id, agent, description, status) VALUES ('h', 'CODEX', 'taille: L\nbig', 'pending')")
    conn.execute("INSERT INTO tasks (id, agent, description, status) VALUES ('s', 'CODEX', 'taille: S\nsmall', 'pending')")
    conn.commit()

    assert TE._reclamer(conn, "h", "CODEX", {"sub": "CODEX", "prouve": True}, enforce=True) is False
    row_h = conn.execute("SELECT status, motif_attente FROM tasks WHERE id='h'").fetchone()
    assert row_h["status"] == "pending" and "RAM" in row_h["motif_attente"]

    assert TE._reclamer(conn, "s", "CODEX", {"sub": "CODEX", "prouve": True}, enforce=True) is True
    assert conn.execute("SELECT status FROM tasks WHERE id='s'").fetchone()[0] == "running"
    conn.close()


def test_visibilite_task_assign_task_status_et_vue_delegations(tmp_path, monkeypatch):
    """task assign rend lourdeur + position_file ; task status + vue delegations montrent motif_attente."""
    import nokido_agent.app.forge_jobid as J
    import nokido_agent.app.forge_db_path as DBPath
    import nokido_agent.app.forge_message_frame as MF

    (tmp_path / "sandbox").mkdir(parents=True, exist_ok=True)
    db_path = _creer_db(tmp_path / "sandbox", "tasks.db")
    m2m_db = tmp_path / "sandbox" / "m2m.db"

    def _open_m2m():
        c = sqlite3.connect(str(m2m_db))
        c.execute(
            "CREATE TABLE IF NOT EXISTS agent_messages ("
            "id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, correlation_id TEXT, "
            "method TEXT, payload TEXT, status TEXT, created_at TEXT)"
        )
        return c

    monkeypatch.setattr(DBPath, "open_m2m", _open_m2m)
    monkeypatch.setattr(MF.INBOX, "push", lambda frame: None)
    monkeypatch.setattr(J, "persist_job", lambda ctx: None)
    monkeypatch.setattr(J, "load_job", lambda jid: None)
    monkeypatch.setattr(LA, "_get_system_health", lambda: dict(SANTE_CPU_HAUT))
    monkeypatch.setattr(LA, "_journaliser_refus", lambda *a, **k: None)

    reg = types.SimpleNamespace(
        root=tmp_path,
        _task_db=lambda: sqlite3.connect(str(db_path)),
        _avertissement_agent=lambda ag: None,
        _ring_delegant=lambda r: max(0, min(4, int(r))),
        _reveiller_executeur_de=lambda ag: None,
    )

    # 1. task assign : 1re tache legere (pos 1), 2e tache lourde (pos 2)
    r1 = json.loads(asyncio.run(ToolRegistry.handle_task_assign(
        reg, {"agent": "CODEX", "task": "taille: S\npetite tache", "task_id": "t_pos_1"}, "CLAUDE", 1
    )))
    r2 = json.loads(asyncio.run(ToolRegistry.handle_task_assign(
        reg, {"agent": "CODEX", "task": "taille: L\ngrosse tache playwright", "task_id": "t_pos_2"}, "CLAUDE", 1
    )))
    assert r1["ok"] is True and r1["lourdeur"] == "legere" and r1["position_file"] == 1
    assert r2["ok"] is True and r2["lourdeur"] == "lourde" and r2["position_file"] == 2
    assert any("taille declaree L" in x for x in r2["lourdeur_raisons"])

    # 2. Tentative de claim de t_pos_2 sous CPU sature -> pose motif_attente sur t_pos_2
    TE = _charger_executor()
    monkeypatch.setattr(TE, "_estampiller_proprietaire", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_publier_tache", lambda *a, **k: None)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    assert TE._reclamer(conn, "t_pos_2", "CODEX", {"sub": "CODEX", "prouve": True}, enforce=True) is False
    conn.close()

    # 3. task status (fallback tasks.db + chemin jobs_state) rend motif_attente + lourdeur
    st_fb = json.loads(asyncio.run(ToolRegistry.handle_task_status(reg, {"task_id": "t_pos_2"}, "CLAUDE", 1)))
    assert st_fb["status"] == "pending"
    assert st_fb["lourdeur"] == "lourde"
    assert "attente de capacité" in st_fb["motif_attente"]

    monkeypatch.setattr(
        J,
        "load_job",
        lambda jid: types.SimpleNamespace(
            job_id=jid, status="pending", agent="CODEX", intent_type="task_assign", result_summary=None, error=None
        ),
    )
    st_ctx = json.loads(asyncio.run(ToolRegistry.handle_task_status(reg, {"task_id": "t_pos_2"}, "CLAUDE", 1)))
    assert st_ctx["status"] == "pending"
    assert st_ctx["lourdeur"] == "lourde"
    assert "attente de capacité" in st_ctx["motif_attente"]

    # 4. Vue des delegations (delegations_en_vol + _ligne_vue) expose lourdeur et motif_attente
    vols = WCLI.delegations_en_vol(db=db_path, de="CLAUDE")
    t2_vue = next(t for t in vols if t["task_id"] == "t_pos_2")
    assert t2_vue["lourdeur"] == "lourde"
    assert "attente de capacité" in t2_vue["motif_attente"]
    ligne = WCLI._ligne_vue(t2_vue)
    assert "lourdeur=lourde" in ligne
    assert "attente de capacité" in ligne

    # 5. handle_task_claim saute la tache lourde en attente et laisse passer la legere sous CPU sature
    db_claim = _creer_db(tmp_path / "sandbox", "claim.db")
    c_cl = sqlite3.connect(str(db_claim))
    c_cl.execute(
        "INSERT INTO tasks (id, agent, description, status, created_at) VALUES "
        "('c_heavy', 'CODEX', 'taille: L\nheavy', 'pending', '2026-11-23T22:00:01'), "
        "('c_light', 'CODEX', 'taille: S\nlight', 'pending', '2026-11-23T22:00:02')"
    )
    c_cl.commit()
    c_cl.close()
    reg_claim = types.SimpleNamespace(
        root=tmp_path,
        _task_db=lambda: sqlite3.connect(str(db_claim)),
        _ring_delegant=lambda r: max(0, min(4, int(r or 4))),
    )
    cl_rep = json.loads(asyncio.run(ToolRegistry.handle_task_claim(reg_claim, {"agent": "CODEX"}, "CODEX", 1)))
    assert cl_rep["ok"] is True and cl_rep["task_id"] == "c_light"
    c_verif = sqlite3.connect(str(db_claim))
    st_h, mot_h = c_verif.execute("SELECT status, motif_attente FROM tasks WHERE id='c_heavy'").fetchone()
    c_verif.close()
    assert st_h == "pending" and "attente de capacité" in (mot_h or "")


def test_admission_fail_closed_metriques_et_seuils_indisponibles(tmp_path, monkeypatch):
    """Fail-closed : toute indisponibilite/exception de mesure ou seuil (LAFORGE_RAM_THRESHOLD, RESERVE_GB) bloque la tache lourde."""
    TE = _charger_executor()
    db_path = _creer_db(tmp_path, "fail_closed.db")
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("INSERT INTO tasks (id, agent, description, status) VALUES ('fc_h1', 'CODEX', 'taille: L\nbig', 'pending')")
    conn.execute("INSERT INTO tasks (id, agent, description, status) VALUES ('fc_s1', 'CODEX', 'taille: S\nsmall', 'pending')")
    conn.commit()

    # 1. _get_system_health leve une exception -> admettre_tache_lourde refuse avec "attente de capacité : ..."
    monkeypatch.setattr(LA, "_journaliser_refus", lambda *a, **k: None)
    monkeypatch.setattr(LA, "_get_system_health", lambda: (_ for _ in ()).throw(RuntimeError("psutil down")))
    res_exc = LA.admettre_tache_lourde(est_lourde=True, en_vol_lourdes=0)
    assert res_exc["admit"] is False
    assert res_exc["motif"].startswith("attente de capacité : ")

    # 2. RESERVE_GB indisponible (None) -> admettre_tache_lourde refuse fail-closed
    monkeypatch.setattr(LA, "_get_system_health", lambda: dict(SANTE_CALME))
    monkeypatch.setattr(LA, "RESERVE_GB", None)
    res_res = LA.admettre_tache_lourde(est_lourde=True, en_vol_lourdes=0)
    assert res_res["admit"] is False
    assert res_res["motif"].startswith("attente de capacité : ")

    # 3. LAFORGE_RAM_THRESHOLD indisponible via _envf qui leve -> refuse fail-closed
    monkeypatch.setattr(LA, "RESERVE_GB", 4.0)
    monkeypatch.setattr(LA, "_envf", lambda *a, **k: (_ for _ in ()).throw(ValueError("seuil RAM indispo")))
    res_ram = LA.admettre_tache_lourde(est_lourde=True, en_vol_lourdes=0)
    assert res_ram["admit"] is False
    assert res_ram["motif"].startswith("attente de capacité : ")

    # 4. Sante degradee ou CPU absent -> refuse fail-closed
    monkeypatch.setattr(LA, "_envf", lambda k, d: float(d))
    res_deg = LA.admettre_tache_lourde(est_lourde=True, en_vol_lourdes=0, health={"degraded": True})
    assert res_deg["admit"] is False and res_deg["motif"].startswith("attente de capacité : ")
    res_nocpu = LA.admettre_tache_lourde(est_lourde=True, en_vol_lourdes=0, health={"ram_pct": 40.0})
    assert res_nocpu["admit"] is False and res_nocpu["motif"].startswith("attente de capacité : ")

    # 5. _verifier_admission_lourdeur capture toute exception de mesure et persiste motif_attente (sans bloquer une legere)
    monkeypatch.setattr(TE, "admettre_tache_lourde", lambda **k: (_ for _ in ()).throw(OSError("capteur KO")))
    ok_h, motif_h, _ = TE._verifier_admission_lourdeur(conn, "fc_h1", "CODEX", description="taille: L\nbig")
    assert ok_h is False
    assert motif_h and motif_h.startswith("attente de capacité : ")
    row_h = conn.execute("SELECT status, motif_attente FROM tasks WHERE id='fc_h1'").fetchone()
    assert row_h["status"] == "pending"
    assert row_h["motif_attente"] == motif_h

    ok_s, motif_s, _ = TE._verifier_admission_lourdeur(conn, "fc_s1", "CODEX", description="taille: S\nsmall")
    assert ok_s is True and motif_s is None
    conn.close()


def test_reinitialisation_motif_attente(tmp_path, monkeypatch):
    """motif_attente est reinitialise des que la tache est admise, demarree (_mark_running), ou terminee (_mark_done)."""
    monkeypatch.setattr(LA, "_journaliser_refus", lambda *a, **k: None)
    etat_sante = dict(SANTE_CPU_HAUT)
    monkeypatch.setattr(LA, "_get_system_health", lambda: dict(etat_sante))

    TE = _charger_executor()
    monkeypatch.setattr(TE, "_estampiller_proprietaire", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_publier_tache", lambda *a, **k: None)
    db_path = _creer_db(tmp_path, "reset_motif.db")
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute(
        "INSERT INTO tasks (id, agent, description, status) VALUES "
        "('r_1', 'CODEX', 'taille: L\nlot 1', 'pending'), "
        "('r_2', 'CODEX', 'taille: L\nlot 2', 'pending'), "
        "('r_3', 'CODEX', 'taille: L\nlot 3', 'pending')"
    )
    conn.commit()

    # Bloque sous CPU haut -> motif_attente pose
    for tid in ("r_1", "r_2", "r_3"):
        ok, motif, _ = TE._verifier_admission_lourdeur(conn, tid, "CODEX", description="taille: L\nlot")
        assert ok is False and "attente de capacité" in (motif or "")
        assert conn.execute("SELECT motif_attente FROM tasks WHERE id=?", (tid,)).fetchone()[0]

    # 1. Capacite revenue -> _verifier_admission_lourdeur reinitialise motif_attente a NULL sur r_1
    etat_sante.update(SANTE_CALME)
    ok1, motif1, _ = TE._verifier_admission_lourdeur(conn, "r_1", "CODEX", description="taille: L\nlot 1")
    assert ok1 is True and motif1 is None
    assert conn.execute("SELECT motif_attente FROM tasks WHERE id='r_1'").fetchone()[0] is None

    # 2. _mark_running reinitialise motif_attente sur r_2
    TE._mark_running(conn, "r_2")
    row_r2 = conn.execute("SELECT status, motif_attente FROM tasks WHERE id='r_2'").fetchone()
    assert row_r2["status"] == "running" and row_r2["motif_attente"] is None

    # 3. _mark_done reinitialise motif_attente sur r_3
    TE._mark_done(conn, "r_3", "termine", True, workdir=tmp_path)
    row_r3 = conn.execute("SELECT status, motif_attente FROM tasks WHERE id='r_3'").fetchone()
    assert row_r3["status"] == "completed" and row_r3["motif_attente"] is None
    conn.close()


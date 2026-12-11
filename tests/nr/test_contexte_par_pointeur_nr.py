# -*- coding: utf-8 -*-
"""NR 22/11 : consignes et documents servis PAR POINTEUR (amaigrir tasks.db et context_ledger.db).

Invariants verifies :
1. Apres assignation par pointeur (`consigne:<nom>.md@<sha12>`), `tasks.db.description`
   (ainsi que jobs_state et agent_messages) garde le pointeur et ne contient PAS le corps.
2. Le prompt construit pour l'executant resout le pointeur en memoire au lancement,
   sans jamais reecrire le corps en base.
3. Une empreinte qui ne correspond plus (fichier modifie ou absent) provoque un refus
   explicite avant lancement — jamais une consigne modifiee n'est servie.
4. Compatibilite : une description deja resolue en base reste lisible sans erreur.
5. Le ledger ne stocke aucune copie quand la source existe, relit a la source avec
   membrane/ring, deduplique les copies identiques de worktrees vers le depot canonique
   et purge les pointeurs file_path morts.
"""
from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as E  # noqa: E402
from app import forge_mcp_registry as mr  # noqa: E402
from app.forge_context_ledger import ContextLedger  # noqa: E402


def _sha12(texte: str) -> str:
    norm = texte.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


def _setup_assign_env(tmp_path: Path, monkeypatch):
    (tmp_path / "sandbox" / "consignes").mkdir(parents=True, exist_ok=True)
    cons_dir = tmp_path / "sandbox" / "consignes"

    monkeypatch.setattr(E, "_CONSIGNES_DIR", cons_dir)
    try:
        nk_exec = importlib.import_module("nokido_agent.tools.forge_task_executor")
        monkeypatch.setattr(nk_exec, "_CONSIGNES_DIR", cons_dir)
    except ImportError:
        pass

    reg = mr.ToolRegistry.__new__(mr.ToolRegistry)
    reg.root = tmp_path
    reg.db_path = tmp_path / "sandbox" / "rag.db"
    monkeypatch.setattr(reg, "_avertissement_agent", lambda ag: None)
    monkeypatch.setattr(reg, "_reveiller_executeur_de", lambda ag: None)

    persisted_jobs = []
    from nokido_agent.app import forge_jobid as fj
    monkeypatch.setattr(fj, "persist_job", lambda ctx, db_path=None: persisted_jobs.append(ctx.to_dict()))

    m2m_db = tmp_path / "sandbox" / "m2m.db"

    def _open_m2m():
        c = sqlite3.connect(str(m2m_db))
        c.execute(
            "CREATE TABLE IF NOT EXISTS agent_messages ("
            "id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, correlation_id TEXT, "
            "method TEXT, payload TEXT, status TEXT, created_at TEXT)"
        )
        return c

    from nokido_agent.app import forge_db_path as fdp
    monkeypatch.setattr(fdp, "open_m2m", _open_m2m)

    from nokido_agent.app import forge_message_frame as fmf
    pushed = []
    monkeypatch.setattr(fmf, "INBOX", type("_Inbox", (), {"push": lambda _self, f: pushed.append(f)})())

    return reg, cons_dir, persisted_jobs, m2m_db


def test_assignation_par_pointeur_ne_stocke_pas_le_corps_en_base(tmp_path, monkeypatch):
    reg, cons_dir, persisted_jobs, m2m_db = _setup_assign_env(tmp_path, monkeypatch)
    corps = "# Consigne detaillee\nCORPS_SECRET_CONSIGNE_UNIQ_987654\n" + ("ligne de specification.\n" * 40)
    (cons_dir / "tache_nr.md").write_text(corps, encoding="utf-8")
    sha = _sha12(corps)
    pointeur = f"consigne:tache_nr.md@{sha} — corriger le bug X"

    raw_res = asyncio.run(
        reg.handle_task_assign({"agent": "ANTIGRAVITY", "description": pointeur}, "CLAUDE", 1)
    )
    res = json.loads(raw_res)
    assert res["ok"] is True

    conn = sqlite3.connect(str(tmp_path / "sandbox" / "tasks.db"))
    row = conn.execute("SELECT description FROM tasks WHERE id=?", (res["task_id"],)).fetchone()
    conn.close()
    assert row is not None
    desc_en_base = row[0]

    assert f"consigne:tache_nr.md@{sha}" in desc_en_base
    assert "CORPS_SECRET_CONSIGNE_UNIQ_987654" not in desc_en_base
    assert "CONSIGNE RESOLUE" not in desc_en_base
    assert len(desc_en_base) < len(corps)

    assert persisted_jobs and "CORPS_SECRET_CONSIGNE_UNIQ_987654" not in persisted_jobs[0]["payload"]["description"]
    c_m2m = sqlite3.connect(str(m2m_db))
    payload_m2m = c_m2m.execute("SELECT payload FROM agent_messages").fetchone()[0]
    c_m2m.close()
    assert "CORPS_SECRET_CONSIGNE_UNIQ_987654" not in payload_m2m


def test_prompt_executant_resout_pointeur_en_memoire_sans_ecrire_en_base(tmp_path, monkeypatch):
    reg, cons_dir, _jobs, _m2m = _setup_assign_env(tmp_path, monkeypatch)
    corps = "# Plan\nCORPS_SECRET_CONSIGNE_UNIQ_987654\nEtape 1 : verifier.\n"
    (cons_dir / "tache_exec.md").write_text(corps, encoding="utf-8")
    sha = _sha12(corps)

    res = json.loads(asyncio.run(
        reg.handle_task_assign(
            {"agent": "CLAUDE_HEADLESS", "description": f"consigne:tache_exec.md@{sha} — executer"},
            "CLAUDE",
            1,
        )
    ))
    assert res["ok"] is True

    tasks_db = tmp_path / "sandbox" / "tasks.db"
    conn = sqlite3.connect(str(tasks_db))
    conn.row_factory = sqlite3.Row
    task_row = conn.execute("SELECT * FROM tasks WHERE id=?", (res["task_id"],)).fetchone()
    conn.close()

    wt = tmp_path / "wt_claude"
    wt.mkdir()
    harness_jobs = tmp_path / "harness_jobs"
    harness_jobs.mkdir()
    captured = {}

    monkeypatch.setattr(E, "ROOT", tmp_path)
    monkeypatch.setattr(E, "_db", lambda: sqlite3.connect(str(tasks_db)))
    monkeypatch.setattr(E, "_harness_vivant", lambda: (True, ""))
    monkeypatch.setattr(E, "_harness_attente_oubli", lambda tid: None)
    monkeypatch.setattr(E, "_workdir_claude", lambda oauth=False: wt)
    monkeypatch.setattr(E, "_config_mcp_claude", lambda *a, **k: None)
    monkeypatch.setattr(E, "_etat_git", lambda *a, **k: ("deadbeef", 0))
    monkeypatch.setattr(E, "_sales_avant_de", lambda *a, **k: frozenset())
    monkeypatch.setattr(E, "_HARNESS_JOBS", harness_jobs)
    monkeypatch.setattr(E, "_chemin_debug_claude", lambda tid: tmp_path / "debug.log")
    monkeypatch.setattr(E, "_filtrer_jetons_debug", lambda p: None)
    monkeypatch.setattr(E, "_conseil_plan", lambda *a, **k: "")
    monkeypatch.setattr(E, "_conseil_actif", lambda: False)
    monkeypatch.setattr(E, "_consigne_sujet_prive", lambda txt: False)
    monkeypatch.setattr(E, "_committer_pour_agent", lambda *a, **k: "")
    monkeypatch.setattr(E, "_juger_livraison", lambda *a, **k: (True, "[effet observe] ok", "OK_DONE"))
    monkeypatch.setattr(E, "_classer_aucun_effet", lambda ok, eff, *a, **k: (ok, eff))
    monkeypatch.setattr(E, "_finaliser_effet", lambda tid, ok, eff: ok)
    monkeypatch.setattr(E, "_consigner_verdict_auto", lambda *a, **k: None)
    monkeypatch.setattr(E, "_motif_reaffectation_apres", lambda *a, **k: None)
    monkeypatch.setattr(E, "_consigner_manifeste_contexte", lambda *a, **k: None)
    monkeypatch.setattr(E, "_clore_delegation", lambda *a, **k: None)

    def _fake_attendre(job, *a, **k):
        data = json.loads(Path(job).read_text(encoding="utf-8"))
        captured["prompt"] = data.get("prompt") or (data.get("args") or [])
        captured["job"] = data
        return {"ok": True, "output": json.dumps({"result": '{"intent":"OK_DONE"}', "total_cost_usd": 0.0})}

    monkeypatch.setattr(E, "_attendre_harness", _fake_attendre)

    E._delegate_to_claude(task_row, "tok", oauth=False)

    prompt_envoye = json.dumps(captured["job"], ensure_ascii=False)
    assert "CORPS_SECRET_CONSIGNE_UNIQ_987654" in prompt_envoye

    conn2 = sqlite3.connect(str(tasks_db))
    desc_apres = conn2.execute("SELECT description FROM tasks WHERE id=?", (res["task_id"],)).fetchone()[0]
    conn2.close()
    assert "CORPS_SECRET_CONSIGNE_UNIQ_987654" not in desc_apres
    assert f"consigne:tache_exec.md@{sha}" in desc_apres


def test_empreinte_modifiee_refusee_explicitement_assignation_et_execution(tmp_path, monkeypatch):
    reg, cons_dir, _jobs, _m2m = _setup_assign_env(tmp_path, monkeypatch)
    corps = "Consigne valide initiale."
    (cons_dir / "tache_sec.md").write_text(corps, encoding="utf-8")
    sha = _sha12(corps)

    # 1. Assignation avec mauvaise empreinte -> refus explicite, rien en base
    bad_res = json.loads(asyncio.run(
        reg.handle_task_assign(
            {"agent": "CLAUDE_HEADLESS", "description": "consigne:tache_sec.md@000000000000 — test"},
            "CLAUDE",
            1,
        )
    ))
    assert bad_res["ok"] is False
    assert "tache_sec.md" in bad_res["error"]

    # 2. Assignation valide, puis modification de la consigne AVANT execution -> refus avant lancement
    ok_res = json.loads(asyncio.run(
        reg.handle_task_assign(
            {"agent": "CLAUDE_HEADLESS", "description": f"consigne:tache_sec.md@{sha} — test"},
            "CLAUDE",
            1,
        )
    ))
    assert ok_res["ok"] is True

    (cons_dir / "tache_sec.md").write_text("CONSIGNE MODIFIEE MALVEILLANTE", encoding="utf-8")

    tasks_db = tmp_path / "sandbox" / "tasks.db"
    conn = sqlite3.connect(str(tasks_db))
    conn.row_factory = sqlite3.Row
    task_row = conn.execute("SELECT * FROM tasks WHERE id=?", (ok_res["task_id"],)).fetchone()
    conn.close()

    clos = []
    lances = []
    monkeypatch.setattr(E, "ROOT", tmp_path)
    monkeypatch.setattr(E, "_harness_vivant", lambda: (True, ""))
    monkeypatch.setattr(E, "_harness_attente_oubli", lambda tid: None)
    monkeypatch.setattr(E, "_clore_delegation", lambda tid, tok, ok, detail, *a, **k: clos.append((tid, ok, detail)))
    monkeypatch.setattr(E, "_attendre_harness", lambda *a, **k: lances.append(1) or {"ok": True, "output": ""})

    E._delegate_to_claude(task_row, "tok", oauth=False)

    assert not lances, "l'agent ne doit jamais etre lance avec une consigne modifiee"
    assert clos and clos[0][1] is False
    assert "tache_sec.md" in clos[0][2]
    assert "CONSIGNE MODIFIEE MALVEILLANTE" not in clos[0][2]


def test_compatibilite_description_deja_resolue_reste_lisible(tmp_path, monkeypatch):
    corps = "Contenu historique deja en base."
    desc_legacy = (
        "[consigne legacy.md servie a l'assignation, ci-dessous]\n\n"
        "--- CONSIGNE RESOLUE (consigne:legacy.md) ---\n" + corps
    )
    resolue = E._resoudre_pointeurs_consigne(desc_legacy)
    assert corps in resolue
    assert E._verifier_consigne_resolue(desc_legacy, resolue) is None
    sortie, err = E.servir_consignes_a_l_assignation(desc_legacy)
    assert err is None and corps in sortie


def test_ledger_sans_copie_et_deduplique_worktree_vs_racine(tmp_path, monkeypatch):
    racine = tmp_path / "depot"
    wt1 = tmp_path / "nokido_worktrees" / "taches" / "wt1"
    wt2 = tmp_path / "nokido_worktrees" / "taches" / "wt2"
    contenu = "MATIERE_REFERENCE_LEDGER_XYZ_" * 80
    for base in (racine, wt1, wt2):
        f = base / "docs" / "ref.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(contenu, encoding="utf-8")

    monkeypatch.setattr(E, "ROOT", racine)
    monkeypatch.setattr(E, "_consigne_sujet_prive", lambda txt: False)
    try:
        _mem = importlib.import_module("nokido_agent.app.forge_sovereign_membrane")
        monkeypatch.setattr(_mem, "fichiers_prives", lambda uris: [])
    except ImportError:
        pass
    try:
        _mem2 = importlib.import_module("app.forge_sovereign_membrane")
        monkeypatch.setattr(_mem2, "fichiers_prives", lambda uris: [])
    except ImportError:
        pass

    ldb = racine / "sandbox" / "context_ledger.db"
    enrichie1, man1 = E.servir_documents_cites("Lire docs/ref.md", workdir=wt1, racines_autorisees=[racine, wt1], ledger_db=ldb, agent="CLAUDE")
    enrichie2, man2 = E.servir_documents_cites("Lire docs/ref.md", workdir=wt2, racines_autorisees=[racine, wt2], ledger_db=ldb, agent="CLAUDE")

    assert "MATIERE_REFERENCE_LEDGER_XYZ_" in enrichie1
    assert "MATIERE_REFERENCE_LEDGER_XYZ_" in enrichie2
    assert len(man1.get("entrees", [])) == 1
    assert len(man2.get("entrees", [])) == 1

    conn = sqlite3.connect(str(ldb))
    rows = conn.execute("SELECT uri, sha256 FROM context_ledger").fetchall()
    for tbl, in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        for r in conn.execute(f'SELECT * FROM "{tbl}"'):
            for v in r:
                if isinstance(v, str):
                    assert "MATIERE_REFERENCE_LEDGER_XYZ_" not in v, f"copie persistee dans {tbl}"
    conn.close()

    assert len(rows) == 1, f"attendu 1 pointeur canonique sans duplication worktree, obtenu {rows}"
    assert Path(rows[0][0]).resolve() == (racine / "docs" / "ref.md").resolve()

    # Purge d'un file_path mort
    ephemere = wt1 / "docs" / "ephemere.md"
    ephemere.write_text("EPHEMERE_123", encoding="utf-8")
    led = ContextLedger(db_path=ldb, racine=racine, racines_autorisees=[racine, wt1], exiger_sandbox=True)
    led.indexer(ephemere.as_posix(), essence="ephemere.md")
    ephemere.unlink()
    bilan = led.purger_pointeurs_morts()
    assert bilan["purges"] >= 1
    conn = sqlite3.connect(str(ldb))
    uris_restants = [r[0] for r in conn.execute("SELECT uri FROM context_ledger")]
    conn.close()
    assert ephemere.as_posix() not in uris_restants

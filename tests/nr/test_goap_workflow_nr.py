"""NR — GOAP symbolique solide, LOT B : catalogue du flux de travail (consigne goap_symbolique_solide.md).

Etat reel FACTICE (tmp : watch_jobs/agent_chain_nodes SQLite, brouillons, fiches, memoire, tasks.db)
-> plan attendu par l'A* du lot A. Decision owner absente = le plan s'arrete a « demander ».
Aucun appel hub, LLM ni reseau (intuition=False).
"""
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.tools import forge_goap_workflow as wf
except ImportError:  # pragma: no cover - selon la racine d'import
    from tools import forge_goap_workflow as wf

JOB = "wj_abc1234567"
THEME = "planification symbolique"


def _noms(plan):
    return [a.name for a in plan]


def _watch_db(tmp_path, status="pending", step="digest", noeuds=("done", "done")):
    db = tmp_path / "watch.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE watch_jobs(id TEXT, theme TEXT, step TEXT, status TEXT, created_at TEXT)")
    c.execute("CREATE TABLE agent_chain_nodes(id TEXT, chain_id TEXT, status TEXT)")
    c.execute("INSERT INTO watch_jobs VALUES(?,?,?,?,?)", (JOB, THEME, step, status, "2026-11-26"))
    for i, s in enumerate(noeuds):
        c.execute("INSERT INTO agent_chain_nodes VALUES(?,?,?)", (f"n{i}", JOB, s))
    c.commit()
    c.close()
    return db


def _docs(tmp_path, chunks=5, fiche=True):
    d = tmp_path / "veilles"
    (d / "brouillons").mkdir(parents=True)
    (d / "brouillons" / f"brouillon_{JOB}_planif_2026-11-26.md").write_text(
        f"> Veille : `{JOB}` · `n_ingested=9` · `n_stored=9` · `chunks_lus={chunks}`\n", encoding="utf-8")
    if fiche:
        (d / "fiche_planif.md").write_text(f"# Fiche\nref veille {JOB}\n", encoding="utf-8")
    return d


def _memoire(tmp_path, decision):
    m = tmp_path / "memoire"
    m.mkdir()
    if decision:
        (m / "decision_planif.md").write_text(f"owner : GO chantier pour {JOB}\n", encoding="utf-8")
    return m


def _etat(tmp_path, **kw):
    return wf.capter_etat(theme=THEME, watch_db=kw.pop("watch_db", None), **kw)


def test_aucune_action_ne_produit_la_decision_owner():
    for a in wf.actions_workflow(THEME, JOB):
        assert wf.FAIT_GESTE_OWNER not in a.effects, a.name


def test_capteurs_etat_reel_factice(tmp_path):
    job, etat = _etat(tmp_path, watch_db=_watch_db(tmp_path), docs_dir=_docs(tmp_path),
                      memoire_dir=_memoire(tmp_path, decision=False))
    assert job == JOB  # resolu par theme
    assert etat["veille_lancee"] is True and etat["veille_completed"] is True
    assert etat["brouillon_non_vide"] is True and etat["fiche_ecrite"] is True
    assert etat[wf.FAIT_GESTE_OWNER] is False
    assert etat["chantier_delegue"] == wf.UNKNOWN and etat["nr_vert"] == wf.UNKNOWN


def test_decision_owner_absente_plan_s_arrete_a_demander(tmp_path):
    _, etat = _etat(tmp_path, watch_db=_watch_db(tmp_path), docs_dir=_docs(tmp_path),
                    memoire_dir=_memoire(tmp_path, decision=False))
    r = wf.plan_workflow(etat, "nr_vert", theme=THEME, job_id=JOB)
    assert _noms(r) == ["demander_decision_owner"]
    assert r.refus == wf.REFUS_ATTENTE_OWNER and not r.ok
    assert r.details["arret"] == "demander"
    assert r.details["plan_apres_decision"] == ["deleguer_chantier", "lancer_nr"]


def test_decision_owner_inconnue_ne_debloque_pas(tmp_path):
    # aucune source de decision (UNKNOWN) : tri-etat, le plan s'arrete aussi a demander
    _, etat = _etat(tmp_path, watch_db=_watch_db(tmp_path), docs_dir=_docs(tmp_path))
    assert etat[wf.FAIT_GESTE_OWNER] == wf.UNKNOWN
    r = wf.plan_workflow(etat, "nr_vert")
    assert r.refus == wf.REFUS_ATTENTE_OWNER and _noms(r) == ["demander_decision_owner"]


def test_decision_owner_presente_plan_jusqu_au_nr(tmp_path):
    _, etat = _etat(tmp_path, watch_db=_watch_db(tmp_path), docs_dir=_docs(tmp_path),
                    memoire_dir=_memoire(tmp_path, decision=True))
    r = wf.plan_workflow(etat, "nr_vert")
    assert r.ok and _noms(r) == ["deleguer_chantier", "lancer_nr"]


def test_rien_de_lance_plan_complet_jusqu_a_demander(tmp_path):
    vide = tmp_path / "vide.db"
    c = sqlite3.connect(vide)
    c.execute("CREATE TABLE watch_jobs(id TEXT, theme TEXT, step TEXT, status TEXT, created_at TEXT)")
    c.close()
    job, etat = _etat(tmp_path, watch_db=vide, docs_dir=tmp_path / "absent",
                      memoire_dir=_memoire(tmp_path, decision=False))
    assert job is None and etat["veille_lancee"] is False
    r = wf.plan_workflow(etat, "nr_vert")
    assert _noms(r) == ["lancer_veille", "attendre_veille", "digerer_veille", "rediger_fiche",
                        "demander_decision_owner"]
    assert r.refus == wf.REFUS_ATTENTE_OWNER


def test_brouillon_vide_redigere(tmp_path):
    _, etat = _etat(tmp_path, watch_db=_watch_db(tmp_path), docs_dir=_docs(tmp_path, chunks=0, fiche=False),
                    memoire_dir=_memoire(tmp_path, decision=False))
    assert etat["brouillon_non_vide"] is False
    r = wf.plan_workflow(etat, "fiche_ecrite")
    assert r.ok and _noms(r) == ["digerer_veille", "rediger_fiche"]


def test_veille_en_cours_attend(tmp_path):
    _, etat = _etat(tmp_path, watch_db=_watch_db(tmp_path, noeuds=("done", "pending")),
                    docs_dir=tmp_path / "absent")
    assert etat["veille_lancee"] is True and etat["veille_completed"] is False
    r = wf.plan_workflow(etat, "brouillon_non_vide")
    assert _noms(r) == ["attendre_veille", "digerer_veille"]


def test_chantier_delegue_mesure_dans_tasks_db_et_nr_vert(tmp_path):
    tdb = tmp_path / "tasks.db"
    c = sqlite3.connect(tdb)
    c.execute("CREATE TABLE tasks(id TEXT, title TEXT, status TEXT)")
    c.execute("INSERT INTO tasks VALUES('t1', ?, 'pending')", (f"chantier issu de {JOB}",))
    c.commit()
    c.close()
    kw = dict(watch_db=_watch_db(tmp_path), docs_dir=_docs(tmp_path),
              memoire_dir=_memoire(tmp_path, decision=True), tasks_db=tdb)
    _, etat = _etat(tmp_path, **kw)
    assert etat["chantier_delegue"] is True
    assert _noms(wf.plan_workflow(etat, "nr_vert")) == ["lancer_nr"]
    _, etat2 = _etat(tmp_path, nr_fn=lambda j: True, **kw)
    assert wf.plan_workflow(etat2, "nr_vert").refus == wf.gb.REFUS_DEJA_SATISFAIT


def test_capteur_watch_lecture_seule(tmp_path):
    db = _watch_db(tmp_path)
    conn = wf._ro(db)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("INSERT INTO watch_jobs VALUES('x','y','z','w','v')")
    finally:
        conn.close()


def test_but_hors_catalogue_refuse():
    with pytest.raises(ValueError):
        wf.plan_workflow({}, "inconnu")

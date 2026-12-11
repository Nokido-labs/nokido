"""tools/forge_goap_workflow.py — GOAP symbolique solide, LOT B : catalogue du flux de travail.

Consigne goap_symbolique_solide.md (lot B). Module SEPARE, justifie : forge_goap_hub_bridge.py
fait deja ~730 lignes (> 150) ; ce module ne cree AUCUN planificateur parallele, il ne fait
que fournir des Action/Goal reels au `GOAPPlanner` A* du lot A (anti-dup).

Chaine : veille_lancee -> veille_completed -> brouillon_non_vide -> fiche_ecrite
         -> decisions_owner -> chantier_delegue -> nr_vert

Faits MESURES par capteurs LECTURE SEULE (jamais de balayage RAG) :
- veille_lancee / veille_completed : ligne `watch_jobs` (par id) + `agent_chain_nodes` (par chain_id) ;
- brouillon_non_vide : docs/veilles/brouillons/brouillon_<job>_*.md avec `chunks_lus=N`, N > 0 ;
- fiche_ecrite : docs/veilles/fiche_*.md citant le job ;
- decisions_owner : fiche memoire decision_*.md citant le job/theme, ou entree SSoT (`ssot_fn`) ;
- chantier_delegue : table `tasks` de tasks.db citant le job (instr, colonnes texte) ;
- nr_vert : verdict du job pytest (`nr_fn`, injecte).
Tri-etat : source absente/illisible -> UNKNOWN (ne satisfait jamais une precondition, lot A).

`decisions_owner` n'est JAMAIS l'effet d'une action : c'est un geste owner. L'action
`demander_decision_owner` depose une question en choix multiple et le plan S'ARRETE
(refus nomme ATTENTE_DECISION_OWNER, arret="demander").
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

try:
    from nokido_agent.tools import forge_goap_hub_bridge as gb
except ImportError:  # pragma: no cover - selon la racine d'import
    from tools import forge_goap_hub_bridge as gb  # type: ignore

UNKNOWN = gb.UNKNOWN
ROOT = Path(__file__).resolve().parent.parent
DOCS_VEILLES = ROOT / "docs" / "veilles"

REFUS_ATTENTE_OWNER = "ATTENTE_DECISION_OWNER"
FAIT_GESTE_OWNER = "decisions_owner"
FAIT_QUESTION = "question_owner_deposee"
__FORGE_COLOR__ = "cognition/planification : catalogue GOAP du flux veille -> fiche -> decision owner -> chantier -> NR"  # organe declare le 2026-11-26 (lot B)

FAITS = ("veille_lancee", "veille_completed", "brouillon_non_vide", "fiche_ecrite",
         FAIT_GESTE_OWNER, "chantier_delegue", "nr_vert")

_STATUTS_VEILLE_FINIE = frozenset({"completed", "ingere_non_digere", "done"})
_NOEUDS_FINIS = frozenset({"done", "completed", "ok", "skipped"})
_RE_CHUNKS = re.compile(r"chunks_lus=(\d+)")


# --- capteurs (lecture seule) -------------------------------------------------------
def _ro(db) -> sqlite3.Connection:
    """Connexion SQLite en LECTURE SEULE (mode=ro) : un capteur n'ecrit jamais."""
    return sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def resoudre_job(conn, theme: str):
    """Dernier job de veille pour un theme (lecture ciblee par `theme`, jamais un balayage)."""
    if conn is None or not theme:
        return None
    try:
        row = conn.execute("SELECT id FROM watch_jobs WHERE theme=? ORDER BY created_at DESC LIMIT 1",
                           (theme,)).fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def capter_veille(conn, job_id) -> dict:
    inconnu = {"veille_lancee": UNKNOWN, "veille_completed": UNKNOWN}
    if conn is None:
        return inconnu
    if not job_id:
        return {"veille_lancee": False, "veille_completed": False}
    try:
        row = conn.execute("SELECT step, status FROM watch_jobs WHERE id=?", (job_id,)).fetchone()
    except sqlite3.Error:
        return inconnu
    if row is None:
        return {"veille_lancee": False, "veille_completed": False}
    fini = (row[1] or "") in _STATUTS_VEILLE_FINIE or (row[0] or "") == "done"
    if not fini:
        try:
            noeuds = conn.execute("SELECT status FROM agent_chain_nodes WHERE chain_id=?",
                                  (job_id,)).fetchall()
        except sqlite3.Error:
            noeuds = []
        fini = bool(noeuds) and all((n[0] or "") in _NOEUDS_FINIS for n in noeuds)
    return {"veille_lancee": True, "veille_completed": fini}


def capter_brouillon(docs_dir, job_id) -> bool:
    d = Path(docs_dir) / "brouillons"
    if not job_id or not d.is_dir():
        return False
    for p in sorted(d.glob(f"brouillon_{job_id}_*.md")):
        m = _RE_CHUNKS.search(p.read_text(encoding="utf-8", errors="replace")[:4000])
        if m and int(m.group(1)) > 0:
            return True
    return False


def capter_fiche(docs_dir, job_id) -> bool:
    d = Path(docs_dir)
    if not job_id or not d.is_dir():
        return False
    return any(job_id in p.read_text(encoding="utf-8", errors="replace")
               for p in sorted(d.glob("fiche_*.md")))


def capter_decision(job_id, theme, memoire_dir=None, ssot_fn=None):
    """Geste owner MESURE : fiche memoire decision_* ou entree SSoT. Aucune source -> UNKNOWN."""
    if memoire_dir is None and ssot_fn is None:
        return UNKNOWN
    refs = [r for r in (job_id, theme) if r]
    if memoire_dir is not None and Path(memoire_dir).is_dir() and refs:
        for p in sorted(Path(memoire_dir).glob("decision_*.md")):
            txt = p.read_text(encoding="utf-8", errors="replace")
            if any(r in txt for r in refs):
                return True
    if ssot_fn is not None:
        v = ssot_fn(job_id, theme)
        if v is True:
            return True
        if not isinstance(v, bool):
            return UNKNOWN
    return False


def capter_chantier(tasks_db, job_id):
    if tasks_db is None or not Path(tasks_db).is_file():
        return UNKNOWN
    if not job_id:
        return False
    try:
        conn = _ro(tasks_db)
        try:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()
                    if "CHAR" in (r[2] or "").upper() or "TEXT" in (r[2] or "").upper() or not r[2]]
            if not cols:
                return UNKNOWN
            cond = " OR ".join(f'instr(COALESCE("{c}", \'\'), ?) > 0' for c in cols)
            row = conn.execute(f"SELECT 1 FROM tasks WHERE {cond} LIMIT 1",
                               tuple(job_id for _ in cols)).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return UNKNOWN
    return row is not None


def capter_etat(job_id=None, theme="", *, watch_conn=None, watch_db=None, docs_dir=DOCS_VEILLES,
                memoire_dir=None, ssot_fn=None, tasks_db=None, nr_fn=None):
    """Mesure l'etat reel du flux. Rend (job_id, etat) ; etat tri-etat (True/False/UNKNOWN)."""
    conn, ouvert = watch_conn, False
    if conn is None and watch_db is not None and Path(watch_db).is_file():
        conn, ouvert = _ro(watch_db), True
    try:
        job_id = job_id or resoudre_job(conn, theme)
        etat = capter_veille(conn, job_id)
    finally:
        if ouvert:
            conn.close()
    etat["brouillon_non_vide"] = capter_brouillon(docs_dir, job_id)
    etat["fiche_ecrite"] = capter_fiche(docs_dir, job_id)
    etat[FAIT_GESTE_OWNER] = capter_decision(job_id, theme, memoire_dir, ssot_fn)
    etat["chantier_delegue"] = capter_chantier(tasks_db, job_id)
    v = nr_fn(job_id) if nr_fn is not None else None
    etat["nr_vert"] = v if isinstance(v, bool) else UNKNOWN
    return job_id, etat


# --- catalogue d'actions reelles ------------------------------------------------------
def actions_workflow(theme: str = "", job_id: str = "") -> list:
    """Actions du flux. INVARIANT : aucune n'a `decisions_owner` dans ses effets."""
    A = gb.Action
    return [
        A("lancer_veille", 1, {}, {"veille_lancee": True}, "research_agent",
          {"action": "veille", "theme": theme}),
        A("attendre_veille", 2, {"veille_lancee": True}, {"veille_completed": True}, "query",
          {"table": "watch_jobs", "id": job_id}),
        A("digerer_veille", 2, {"veille_completed": True}, {"brouillon_non_vide": True}, "run",
          {"action": "digest", "job_id": job_id}),
        A("rediger_fiche", 3, {"brouillon_non_vide": True}, {"fiche_ecrite": True}, "governed_edit",
          {"chemin": "docs/veilles/fiche_<slug>.md", "job_id": job_id}),
        A("demander_decision_owner", 1, {"fiche_ecrite": True}, {FAIT_QUESTION: True},
          "blackboard_propose_fact",
          {"intent": "QUESTION_OWNER", "choix_multiple": True, "job_id": job_id, "theme": theme}),
        A("deleguer_chantier", 2, {"fiche_ecrite": True, FAIT_GESTE_OWNER: True},
          {"chantier_delegue": True}, "task", {"job_id": job_id}),
        A("lancer_nr", 1, {"chantier_delegue": True}, {"nr_vert": True}, "run",
          {"action": "run_job", "script": "tools/forge_nr_worktree.py"}),
    ]


def plan_workflow(etat: dict, but: str = "nr_vert", *, theme: str = "", job_id: str = "",
                  max_expansions: int = gb.BORNE_EXPANSIONS) -> "gb.PlanResult":
    """Plan symbolique (A* du lot A) vers `but`. Si seul le geste owner manque, le plan
    s'arrete a `demander_decision_owner` : refus ATTENTE_DECISION_OWNER, arret="demander"."""
    if but not in FAITS:
        raise ValueError(f"but hors catalogue : {but!r} (attendus : {FAITS})")
    p = gb.GOAPPlanner()
    for a in actions_workflow(theme, job_id):
        p.add_action(a)
    kw = {"intuition": False, "doubt_reflex": False, "max_expansions": max_expansions}
    goal = gb.Goal(f"workflow:{but}", 1, {}, {but: True})
    r = p.plan(etat, goal, **kw)
    if r.refus != gb.REFUS_INATTEIGNABLE or gb._fait_prouve(etat, FAIT_GESTE_OWNER, True):
        return r
    hyp = p.plan({**etat, FAIT_GESTE_OWNER: True}, goal, **kw)
    if not hyp.ok:
        return r  # le blocage n'est pas (seulement) le geste owner : refus d'origine
    q = p.plan(etat, gb.Goal("workflow:demander_owner", 1, {}, {FAIT_QUESTION: True}), **kw)
    return gb.PlanResult(list(q) if q.ok else [], refus=REFUS_ATTENTE_OWNER,
                         cout=q.cout if q.ok else 0,
                         details={"but": goal.name, "arret": "demander", "geste": "owner",
                                  "fait_owner": FAIT_GESTE_OWNER, "question": q.refus or "deposer",
                                  "plan_apres_decision": [a.name for a in hyp]})

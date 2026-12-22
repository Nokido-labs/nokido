"""
forge_goap.py — Goal-Oriented Action Planning (GOAP)
=====================================================
DATE:2026-05-03 | VER:v1_goap_cortex_prefrontal
#FORGE:[score:95|agent:agt_gemini|temp:0.00|risk:0.10|ast:OK|test:OK|color:GREEN|attempt:2]

Organe      : Cortex prefrontal (planification hiérarchique)
Vascularisation :
  - Input   : goal (str, langage naturel) + context (dict) + ring (int 0-4)
  - LLM     : forge_cognitive_router.route_task (sélection modèle auto)
  - Whitelist: forge_trajectory.ALLOWED_METHODS (intents JSON-RPC)
  - Tracking: forge_trajectory.Trajectory + persist_trajectory
  - Output  : PlanTree → List[Intent] JSON-RPC dispatchables
Hémorragie  : crash GOAP → ForgeOrchestrator fallback SiloDomain direct (non-fatal)

Pattern Ruflo GOAP adapté Python-natif Nokido. Différence clé vs Ruflo :
- JSON-RPC strict (ALLOWED_METHODS whitelist, pas d'actions arbitraires)
- Ring-aware (ring 3/4 = exegol bloqué si ring contexte < requis)
- Persistence SQLite (plans dans embeddings.db table goap_plans)
- Intégration forge_trajectory pour tracking cross-session

STATUT: GREEN — implémentation LLM-backed + parallel execution OK.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sqlite3
import sys
import time
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from nokido_agent.app.forge_trajectory import (
    ALLOWED_METHODS,
    Trajectory,
    TrajectoryStep,
    parse_intent,
    persist_trajectory,
    IntentValidationError,
    SYSTEM_PROMPT_JSON_MODE,
)

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

__FORGE_COLOR__ = "GREEN"
__FORGE_TAGS__ = "#FORGE:[role:goap|organ:cortex_prefrontal|phase:skeleton]"

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "RAG" / "embeddings.db"

# ============================================================
# System prompt GOAP — LLM decompose goal → plan JSON
# ============================================================
GOAP_SYSTEM_PROMPT = """\
Tu es le planificateur GOAP (Goal-Oriented Action Planning) de Nokido.
Reçois un goal en langage naturel. Décompose-le en plan JSON strict.

FORMAT DE SORTIE OBLIGATOIRE (un seul objet JSON, aucun texte hors JSON) :
{{
  "goal": "<goal reçu>",
  "parallel": false,
  "subgoals": [
    {{
      "name": "inspection_initiale",
      "taille": "S",
      "actions": [
        {{"jsonrpc":"2.0","method":"rag_search","params":{{"query":"terme exact"}},"id":"act_1"}}
      ]
    }}
  ]
}}

RÈGLES STRICTES (tout manquement provoque un refus du plan) :
- N'invente JAMAIS de chemin factice (interdit : path/to, /path/to, <...>, <…>, chevrons de gabarit).
- N'utilise JAMAIS os.system dans aucune action ou paramètre.
- Aucun sous-objectif vide : subgoals non vide, chaque sous-objectif a un name non vide et au moins une action valide.
- Indique "taille" parmi "S" (petit/lecture), "M" (moyen) ou "L" (complexe/refactor/audit) sur chaque sous-objectif.

CONTRAINTES RING — tu ne peux inclure une méthode que si son ring <= ring_max :
  ring 0 : result, error
  ring 1 : run_python, run_shell, rag_ingest, sanitize_text, detect_lab, opsec_status
  ring 2 : embed, rag_search, swarm_vectorize, web_search, crawl, llm_call, llm_route, notify, event_publish, get_file_skeleton, get_function_dependencies, blackboard_read_zone, blackboard_propose_fact
  ring 3 : nmap, exegol_scan
  ring 4 : bruteforce_ssh, set_opsec_level

ring_max actuel : {ring_max}

MÉTHODES DISPONIBLES : {methods}

HEURISTIQUES CODE (économie de contexte, anti lost-in-the-middle) :
- AVANT d'éditer/écrire du code : d'abord get_file_skeleton(file_path) pour
  l'architecture, puis get_function_dependencies(function_name, file_path) pour
  l'impact (callers/callees). Ne jamais charger un fichier entier si squelette +
  corps ciblé suffisent. IMPÉRATIF : passe le chemin de fichier EXACT cité dans le
  goal (copie-le caractère pour caractère ; ne devine pas, ne substitue JAMAIS un
  autre fichier issu du contexte RAG).
- APRÈS une découverte réutilisable (fait, bug, contrainte) : blackboard_propose_fact
  (zone_name, fact). Consulter l'état partagé via blackboard_read_zone(zone_name).

Si le goal est impossible avec les méthodes disponibles : retourne
{{"goal":"...","plan_id":"...","parallel":false,"subgoals":[],"error":"raison"}}
"""


# ============================================================
# Structures de données
# ============================================================
@dataclass
class SubGoal:
    name: str
    actions: List[Dict[str, Any]] = field(default_factory=list)
    executant: str = ""
    modele: Optional[str] = None
    effort: Optional[str] = None
    taille: str = "M"


def plafonner_plan(plan, max_steps: int) -> dict:
    """Coupe le plan a `max_steps` ACTIONS (ordre des sous-buts conserve) AVANT toute execution.

    Audit ChatGPT 15/10, verifie et diff propose par AGY : `loop_orchestrate` lisait `max_steps` sans
    jamais l'appliquer. Rend {"prevu", "garde", "ecartees"} pour que l'appelant DISE ce qu'il a coupe.
    Un plafond negatif ou illisible vaut 0 (rien n'est execute) -- jamais « illimite »."""
    try:
        plafond = max(0, int(max_steps))
    except (TypeError, ValueError):
        plafond = 0
    prevu = sum(len(sg.actions) for sg in plan.subgoals)
    garde, gardes = 0, []
    for sg in plan.subgoals:
        reste = plafond - garde
        if reste <= 0:
            continue
        if len(sg.actions) > reste:
            sg.actions = sg.actions[:reste]
        garde += len(sg.actions)
        gardes.append(sg)
    plan.subgoals = gardes
    return {"prevu": prevu, "garde": garde, "ecartees": prevu - garde}


@dataclass
class PlanTree:
    goal: str
    plan_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    subgoals: List[SubGoal] = field(default_factory=list)
    parallel: bool = False
    ring_max: int = 2
    created_at: float = field(default_factory=time.time)
    error: Optional[str] = None
    modele_demande: Optional[str] = None
    modele_appele: Optional[str] = None
    repli: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "plan_id": self.plan_id,
            "parallel": self.parallel,
            "ring_max": self.ring_max,
            "created_at": self.created_at,
            "error": self.error,
            "modele_demande": self.modele_demande,
            "modele_appele": self.modele_appele,
            "repli": self.repli,
            "subgoals": [
                {
                    "name": sg.name,
                    "actions": sg.actions,
                    "executant": sg.executant,
                    "modele": sg.modele,
                    "effort": sg.effort,
                    "taille": sg.taille,
                }
                for sg in self.subgoals
            ],
        }

    def flat_actions(self) -> List[Dict[str, Any]]:
        """Aplatir toutes les actions en séquence."""
        return [a for sg in self.subgoals for a in sg.actions]

    def action_count(self) -> int:
        return sum(len(sg.actions) for sg in self.subgoals)


class GOAPError(Exception):
    pass


class GOAPRefusalError(GOAPError):
    """Refus nomme du planificateur GOAP (jamais de plan factice ou silencieux)."""

    def __init__(self, code: str, motif: str) -> None:
        self.code = str(code or "REFUS_GOAP")
        self.motif = str(motif or self.code)
        super().__init__(f"{self.code}: {self.motif}")


# Lot C (consigne goap_symbolique_solide.md, 26/11) : outil `plan` du hub. But du catalogue (lot B) -> plan
# SYMBOLIQUE (A* du lot A), aucun LLM ; sinon repli LLM local existant, et plan degenere refuse NOMME.
# NR : tests/nr/test_goap_plan_symbolique_lot_c_nr.py (cas reel 1988492b).
REFUS_PLAN_DEGENERE = "PLAN_DEGENERE"


def detecter_plan_degenere(plan: dict) -> Optional[str]:
    """Motif si le plan est degenere, None sinon : SANS_EFFET (sous-but sans action), ACTION_NON_EXECUTABLE (action
    sans methode ; une methode INCONNUE reste au fail-closed d'execution, NR test_goap_outil_inconnu_failclosed_nr),
    MEME_METHODE (>= 2 sous-buts, une seule methode pour toutes les actions : rien ne depend de rien, ex. 1988492b =
    9 x blackboard_propose_fact)."""
    sgs = list((plan or {}).get("subgoals") or [])
    methodes = set()
    for sg in sgs:
        actions = list(sg.get("actions") or []) if isinstance(sg, dict) else []
        if not actions:
            return "SANS_EFFET"
        for a in actions:
            m = str((a or {}).get("method") or "")
            if not m:
                return "ACTION_NON_EXECUTABLE"
            methodes.add(m)
    if len(sgs) >= 2 and len(methodes) == 1:
        return "MEME_METHODE"
    return None


def _but_catalogue(goal: str) -> Optional[str]:
    try:
        from nokido_agent.tools import forge_goap_workflow as wf
    except ImportError:  # pragma: no cover - selon la racine d'import
        from tools import forge_goap_workflow as wf
    but = str(goal or "").strip()
    but = but.split(":", 1)[1].strip() if but.startswith("workflow:") else but
    return but if but in wf.FAITS else None


async def planifier(goal: str, context: Optional[dict] = None, ring_max: int = 2, *, llm_plan_fn=None):
    """Rend (resultat, plan_executable). plan_executable = PlanTree seulement pour un plan LLM non degenere ;
    un plan symbolique ou refuse n'est jamais execute par cette voie."""
    context = dict(context or {})
    but = _but_catalogue(goal)
    if but is not None:
        try:
            from nokido_agent.tools import forge_goap_workflow as wf
        except ImportError:  # pragma: no cover
            from tools import forge_goap_workflow as wf
        job_id, etat = context.get("job_id", ""), context.get("etat")
        if not isinstance(etat, dict):
            try:
                try:
                    from nokido_agent.app.forge_watch_agent import _get_conn_ro
                except ImportError:  # pragma: no cover
                    from app.forge_watch_agent import _get_conn_ro
                job_id, etat = wf.capter_etat(job_id or None, context.get("theme", ""), watch_conn=_get_conn_ro())
            except Exception as e:  # noqa: BLE001 - etat illisible : refus NOMME, jamais un repli LLM silencieux
                return {"moteur": "symbolique", "but": but, "refus": "ETAT_ILLISIBLE",
                        "motif": type(e).__name__, "plan": []}, None
        r = wf.plan_workflow(etat, but, theme=context.get("theme", ""), job_id=job_id or "")
        return {"moteur": "symbolique", "but": but, "job_id": job_id, "plan": [a.name for a in r],
                "refus": r.refus, "cout": getattr(r, "cout", 0),
                "details": json.loads(json.dumps(getattr(r, "details", {}) or {}, default=str))}, None
    plan = await (llm_plan_fn or GoalPlanner.plan)(goal, context=context, ring_max=ring_max)
    res = plan.to_dict()
    motif = detecter_plan_degenere(res)
    if motif:
        return {"moteur": "llm", "refus": REFUS_PLAN_DEGENERE, "motif": motif, "plan_id": res.get("plan_id"),
                "goal": res.get("goal")}, None
    res["moteur"] = "llm"
    return res, plan


class GoalPlanner:
    """Cortex préfrontal : Planification d'objectifs (tool=plan)."""

    @staticmethod
    async def plan(goal: str, context: Optional[Dict[str, Any]] = None, ring_max: int = 2) -> PlanTree:
        """Point d'entrée unique pour la décomposition d'un goal."""
        return await decompose_goal(goal, context=context, ring_max=ring_max)


def warm() -> bool:
    """Charge laforge-qwen en RAM (keep_alive) pour tuer le cold-start du 1er
    plan (>120s à froid sur APU -> fast_path). Best-effort. À lancer dans un
    thread au boot du hub (non bloquant). Modèle = celui de decompose_goal."""
    try:
        import requests as _req

        _req.post(
            "http://127.0.0.1:11434/api/chat",
            json={
                "model": _planner_model(),
                "messages": [{"role": "user", "content": "ok"}],
                "stream": False,
                "options": {"num_predict": 1},
                "keep_alive": "10m",
            },
            timeout=120,
        )
        return True
    except Exception:
        return False


# ============================================================
# Persistence SQLite
# ============================================================
def persist_plan(plan: PlanTree, db_path: Optional[Path] = None) -> bool:
    db = Path(db_path) if db_path else DEFAULT_DB
    try:
        conn = sqlite3.connect(str(db))
        conn.execute("""
            CREATE TABLE IF NOT EXISTS goap_plans (
                plan_id TEXT PRIMARY KEY,
                goal TEXT,
                plan_json TEXT,
                ring_max INTEGER,
                created_at REAL
            )
        """)
        conn.execute(
            "INSERT OR REPLACE INTO goap_plans VALUES (?,?,?,?,?)",
            (plan.plan_id, plan.goal, json.dumps(plan.to_dict(), ensure_ascii=False), plan.ring_max, plan.created_at),
        )
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False


# ============================================================
# Cache de plans en-process (latence : skip l'appel LLM ~40-50s si un goal +
# context identique a été planifié récemment — gros gain sur les goals récurrents
# de la boucle autonome type health_check). Borné, TTL court, perdu au restart.
# ============================================================
_PLAN_CACHE: dict = {}
_PLAN_CACHE_TTL = 600.0  # 10 min
_PLAN_CACHE_HITS = 0
_PLAN_CACHE_MISSES = 0


def _planner_model() -> str:
    """Modèle du planner GOAP (goals OUVERTS uniquement — les goals CODE bypassent
    le LLM via le template-planner). Configurable via LAFORGE_PLANNER_MODEL pour
    pointer un modèle plus fort (ex: deepseek-r1:14b, qwen2.5-coder:32b, ou un
    provider cloud) sans toucher au code. Défaut = laforge-qwen:latest."""
    import os

    return (os.environ.get("LAFORGE_PLANNER_MODEL", "") or "").strip() or "laforge-qwen:latest"


_PLANNER_MAX_TOKENS_DEFAUT = 2048


def _planner_max_tokens() -> int:
    """Plafond de jetons du planner GOAP. 420 tronquait les plans multi-sous-objectifs
    (JSON coupe -> 'not valid JSON') : plancher 1500, defaut 2048, LAFORGE_PLANNER_MAX_TOKENS."""
    import os

    raw = os.environ.get("LAFORGE_PLANNER_MAX_TOKENS", "").strip()
    try:
        val = int(raw) if raw else _PLANNER_MAX_TOKENS_DEFAUT
    except ValueError:
        val = _PLANNER_MAX_TOKENS_DEFAUT
    return max(1500, val)


def _plan_cache_key(goal: str, context: Optional[Dict[str, Any]], ring_max: int) -> str:
    """Clé = goal + ring SEULEMENT (context EXCLU). Sur le chemin orchestrate le
    `context` contient le preflight RAG (résultats variables par run : rerank,
    access_count) → l'inclure donnait une clé différente à chaque appel → cache
    JAMAIS touché (constaté : 2 runs identiques re-planifiés ~170s). Goal+ring
    → les goals récurrents (boucle autonome) hit enfin le cache (TTL 10min borne
    le risque d'un plan obsolète sur context changé)."""
    import hashlib

    ctx = context if isinstance(context, dict) else {}
    # taille/escalade changent le palier (executant, modele, effort) : elles entrent dans la cle.
    taille = str(ctx.get("taille") or "").strip().upper()
    escalade = str(ctx.get("escalade") or "").strip()
    extra = f"\x00{taille}\x00{escalade}" if (taille or escalade) else ""
    return hashlib.sha256(f"{ring_max}\x00{goal}{extra}".encode("utf-8")).hexdigest()[:16]


def plan_cache_stats() -> dict:
    """Observabilité du cache de plans (hit-rate sur les goals récurrents)."""
    tot = _PLAN_CACHE_HITS + _PLAN_CACHE_MISSES
    return {
        "hits": _PLAN_CACHE_HITS,
        "misses": _PLAN_CACHE_MISSES,
        "hit_rate": round(_PLAN_CACHE_HITS / tot, 3) if tot else 0.0,
        "size": len(_PLAN_CACHE),
    }


def invalidate_plan_cache() -> int:
    """Vide le cache de plans — a appeler quand les capacites changent (nouvel outil
    forge) : sinon les goals recurrents servent un plan obsolete jusqu'au TTL."""
    n = len(_PLAN_CACHE)
    _PLAN_CACHE.clear()
    return n


def _sanitize_plan(plan, goal: str):
    """Grille corrige Réseau : le petit LLM planner substitue le fichier (depuis
    le RAG context) et met parfois un CHEMIN en zone_name. On IMPOSE de façon
    déterministe le chemin .py EXACT du goal aux tools code, et on rejette un
    zone_name qui est un chemin de fichier. Le LLM ne décide plus de ces champs."""
    import re

    m = re.search(r"[\w./\\-]+\.py", goal or "")
    goal_path = m.group(0).replace("\\", "/") if m else None
    _CODE = {"get_file_skeleton", "get_function_dependencies", "read_function_body"}
    try:
        for sg in plan.subgoals:
            for a in sg.actions:
                if not isinstance(a, dict):
                    continue
                method = a.get("method")
                params = a.get("params")
                if not isinstance(params, dict):
                    continue
                # override déterministe du fichier ciblé par le chemin EXACT du goal
                if goal_path and method in _CODE and params.get("file_path") not in (None, goal_path):
                    params["file_path"] = goal_path
                # zone_name ne doit JAMAIS être un chemin de fichier
                if method in ("blackboard_read_zone", "blackboard_propose_fact"):
                    zn = str(params.get("zone_name", ""))
                    if zn.endswith(".py") or "/" in zn or "\\" in zn:
                        params["zone_name"] = "discovered_facts"
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_goap.py', 313, exc_info=True)
    return plan


def _template_plan(goal: str, ring_max: int):
    """Planner DÉTERMINISTE pour goals code à forme reconnaissable. Bypass le LLM
    (petit modèle instable : hallucine le fichier/les tools) → plan FIXE fiable,
    zéro latence Ollama, 100% reproductible. None si aucun template ne matche
    (-> fallback planner LLM)."""
    import re

    g = goal or ""
    gl = g.lower()
    pm = re.search(r"[\w./\\-]+\.py", g)
    path = pm.group(0).replace("\\", "/") if pm else None
    if not path:
        return None
    fm = re.search(r"fonction\s+`?([A-Za-z_]\w*)`?", g) or re.search(r"`([A-Za-z_]\w*)`", g)
    func = fm.group(1) if fm else None
    if func and any(k in gl for k in ("caller", "callee", "dépendance", "dependance",
                                       "impact", "appelle", "appelé", "appelée")):
        actions = [
            {"jsonrpc": "2.0", "method": "get_file_skeleton", "params": {"file_path": path}, "id": "t1"},
            {"jsonrpc": "2.0", "method": "get_function_dependencies",
             "params": {"function_name": func, "file_path": path}, "id": "t2"},
        ]
    elif func and any(k in gl for k in ("test", "teste", "pytest", "unittest", "couvre", "couverture")):
        # test-gen : prélude-inspection (corps + dépendances pour savoir quoi mocker).
        # La génération du test (créatif) reste à l'agent/LLM, mais grounded.
        actions = [
            {"jsonrpc": "2.0", "method": "read_function_body",
             "params": {"file_path": path, "function_name": func}, "id": "t1"},
            {"jsonrpc": "2.0", "method": "get_function_dependencies",
             "params": {"function_name": func, "file_path": path}, "id": "t2"},
        ]
    elif func and any(k in gl for k in ("refactor", "refactore", "réécris", "reecris",
                                        "optimise", "améliore", "amélior")):
        # refactor : prélude-inspection complète (squelette + impact + corps) AVANT
        # toute édition. NE modifie PAS (déterministe = sûr) ; l'edit reste décidé après.
        actions = [
            {"jsonrpc": "2.0", "method": "get_file_skeleton", "params": {"file_path": path}, "id": "t1"},
            {"jsonrpc": "2.0", "method": "get_function_dependencies",
             "params": {"function_name": func, "file_path": path}, "id": "t2"},
            {"jsonrpc": "2.0", "method": "read_function_body",
             "params": {"file_path": path, "function_name": func}, "id": "t3"},
        ]
    elif func and any(k in gl for k in ("corps", "implémentation", "implementation",
                                         "montre la fonction", "affiche la fonction",
                                         "lis la fonction", "source de la fonction", "body")):
        actions = [{"jsonrpc": "2.0", "method": "read_function_body",
                    "params": {"file_path": path, "function_name": func}, "id": "t1"}]
    elif any(k in gl for k in ("squelette", "structure", "skeleton", "architecture", "signatures")):
        actions = [{"jsonrpc": "2.0", "method": "get_file_skeleton", "params": {"file_path": path}, "id": "t1"}]
    else:
        return None
    raw = json.dumps({"goal": goal, "plan_id": "tmpl", "parallel": False,
                      "subgoals": [{"name": "code_analysis", "actions": actions}]}, ensure_ascii=False)
    try:
        return _parse_plan_response(raw, goal, ring_max)
    except Exception:
        return None


def load_plan(plan_id: str, db_path: Optional[Path] = None) -> Optional[PlanTree]:
    db = Path(db_path) if db_path else DEFAULT_DB
    try:
        conn = sqlite3.connect(str(db))
        row = conn.execute("SELECT plan_json FROM goap_plans WHERE plan_id=?", (plan_id,)).fetchone()
        conn.close()
        if not row:
            return None
        d = json.loads(row[0])
        plan = PlanTree(
            goal=d["goal"],
            plan_id=d["plan_id"],
            parallel=d.get("parallel", False),
            ring_max=d.get("ring_max", 2),
            created_at=d.get("created_at", 0),
            error=d.get("error"),
            modele_demande=d.get("modele_demande"),
            modele_appele=d.get("modele_appele"),
            repli=d.get("repli"),
        )
        plan.subgoals = [
            SubGoal(
                name=sg["name"],
                actions=sg["actions"],
                executant=sg.get("executant", ""),
                modele=sg.get("modele"),
                effort=sg.get("effort"),
                taille=sg.get("taille", "M"),
            )
            for sg in d.get("subgoals", [])
        ]
        return plan
    except Exception:
        return None


def list_plans(limit: int = 20, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    db = Path(db_path) if db_path else DEFAULT_DB
    try:
        conn = sqlite3.connect(str(db))
        rows = conn.execute(
            "SELECT plan_id, goal, ring_max, created_at FROM goap_plans ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        conn.close()
        return [{"plan_id": r[0], "goal": r[1], "ring_max": r[2], "created_at": r[3]} for r in rows]
    except Exception:
        return []


# ============================================================
# Core GOAP — decompose_goal (TODO Gemini: implémenter _goap_llm_call)
# ============================================================
_LOG = logging.getLogger(__name__)
_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
# Noms constates comme repli fantome (job_1cee92d5f432/.err, job_5c828cabb55d/.err : le planner demandait
# laforge-qwen:latest et LiteLLM appelait gemini-3.5-flash-lite). Sert UNIQUEMENT quand le catalogue cloud
# reel est illisible ; catalogue lu -> c'est lui qui tranche.
_MODELES_HORS_CATALOGUE_CONNUS = frozenset({
    "gemini-3.5-flash-lite",
    "gemini/gemini-3.5-flash-lite",
    "models/gemini-3.5-flash-lite",
})
_CLOUD_PREFIXES = (
    "gemini/", "groq/", "mistral/", "openrouter/", "openai/", "anthropic/",
    "nvidia/", "cohere/", "deepseek/", "together/", "sambanova/", "cerebras/",
)
_RE_PATH_FACTICE = re.compile(r"(?i)(?:^|[^a-z0-9_])path[/\\]to(?:[/\\]|$|[^a-z0-9_])")
_RE_PLACEHOLDER_CHEVRONS = re.compile(r"<(?:…|\.\.\.|[A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_.\-:/\\ ]{0,40})>")
_RE_PLACEHOLDER_PATH_KEY = re.compile(r"<[^<>\n]{0,60}>")
_PATH_PARAM_KEYS = frozenset({
    "file_path", "path", "filepath", "target", "dir", "directory", "cwd", "repo", "db_path",
    "url", "filename", "source", "dest", "outfile", "infile",
})
_RE_OS_SYSTEM = re.compile(r"\bos\s*\.\s*system\b")
_RE_TAKEHOME = re.compile(
    r"(?i)(?:\btake[\s_-]*home\b|kernel_v2\.py|forge_takehome_evolution|forge_banc_amelioration)"
)
_METHODES_S = frozenset({
    "get_file_skeleton", "read_function_body", "get_function_dependencies", "read", "rag_search", "rag",
    "blackboard_read_zone", "opsec_status", "sanitize_text", "detect_lab", "embed", "result",
})
_METHODES_L = frozenset({
    "run_python", "run_shell", "forge_call_dynamic", "orchestrate", "loop_orchestrate",
    "trigger_autonomous_evolution",
})
_RE_TAILLE_L = re.compile(
    r"(?i)(?:\b(architecture|refactor\w*|migration|audit|securite|sécurité|cve|complexe|multi-[eé]tape|optimis\w*|bench\w*)\b|take[\s_-]*home)"
)
_RE_TAILLE_S = re.compile(
    r"(?i)\b(lire|lecture|squelette|skeleton|verifier|vérifier|lister|chercher|status|statut|inspecter)\b"
)

# Ordre des executants par taille : local/gratuit d'abord ; CODEX et CLAUDE_HEADLESS_OAUTH en DERNIER recours.
# Take-home : ANTIGRAVITY en TETE, puis les candidats de la taille (owner 24/11 : le take-home n'est jamais publie,
# mais n'est PAS un sujet prive ; tous les executants peuvent y travailler). NR test_goap_modele_effort_par_etape_nr.
_CANDIDATS_PAR_TAILLE = {
    "S": (("OPENCODE", "opencode"), ("ANTIGRAVITY", "agy"), ("VIBE", "vibe"), ("CLAUDE_HEADLESS", "claude_api"),
          ("CODEX", "codex"), ("CLAUDE_HEADLESS_OAUTH", "claude")),
    "M": (("ANTIGRAVITY", "agy"), ("VIBE", "vibe"), ("CLAUDE_HEADLESS", "claude_api"),
          ("CODEX", "codex"), ("CLAUDE_HEADLESS_OAUTH", "claude")),
    "L": (("ANTIGRAVITY", "agy"), ("CLAUDE_HEADLESS", "claude_api"), ("VIBE", "vibe"),
          ("CODEX", "codex"), ("CLAUDE_HEADLESS_OAUTH", "claude")),
}
_CANDIDATS_TAKEHOME = (("ANTIGRAVITY", "agy"),)


def _cle_modele(nom: str) -> str:
    s = str(nom or "").strip().lower()
    for pref in ("models/", "gemini/", "ollama/", "ollama_chat/"):
        if s.startswith(pref):
            return s[len(pref):]
    return s


def _est_modele_local(modele: str) -> bool:
    m = str(modele or "").strip().lower()
    if m.startswith(("ollama/", "ollama_chat/")):
        return True
    if m.startswith("gemini"):
        return False
    return not any(m.startswith(p) for p in _CLOUD_PREFIXES)


def _modele_dans_catalogue(modele: str, catalogue: List[str]) -> bool:
    """Le nom figure-t-il dans `catalogue` (prefixe fournisseur et tag `:latest` normalises) ?"""
    if not modele:
        return False
    m_cle = _cle_modele(modele)
    cles = {_cle_modele(c) for c in catalogue if c}
    if m_cle in cles:
        return True
    tag = m_cle if ":" in m_cle else f"{m_cle}:latest"
    return tag in {c if ":" in c else f"{c}:latest" for c in cles}


def _catalogue_ollama(base_url: str = _OLLAMA_BASE_URL, timeout: float = 3.0) -> Optional[List[str]]:
    """Catalogue Ollama local (/api/tags, ne charge aucun modele). None = injoignable (UNKNOWN, pas NO)."""
    try:
        import requests as _req

        r = _req.get(f"{base_url.rstrip('/')}/api/tags", timeout=timeout)
        if getattr(r, "status_code", 200) >= 400:
            return None
        data = r.json() or {}
        return [str(m.get("name")) for m in (data.get("models") or []) if m.get("name")]
    except Exception:
        return None


def _catalogue_cloud_reel() -> Optional[List[str]]:
    """Catalogue Gemini reel (forge_gemini_models_sync.catalogue). None = illisible."""
    try:
        _td = str(ROOT / "tools")
        if _td not in sys.path:
            sys.path.insert(0, _td)
        from forge_gemini_models_sync import catalogue as _cat_gemini

        noms, err = _cat_gemini()
        if not err and noms:
            return list(noms)
    except Exception:
        _LOG.debug("catalogue gemini illisible", exc_info=True)
    return None


def _modele_repli_catalogue_valide(
    modele: str,
    catalogue_local: Optional[List[str]] = None,
    catalogue_cloud: Optional[List[str]] = None,
) -> bool:
    """Un repli n'est admis que vers un nom PRESENT au catalogue reel quand celui-ci est lu ;
    catalogue illisible -> seuls les fantomes constates sont refuses."""
    if not modele:
        return False
    m = str(modele).strip().lower()
    if _est_modele_local(m):
        return catalogue_local is None or _modele_dans_catalogue(m, catalogue_local)
    if "gemini" in m:
        if catalogue_cloud is not None:
            return _modele_dans_catalogue(m, catalogue_cloud)
        return m not in _MODELES_HORS_CATALOGUE_CONNUS and _cle_modele(m) not in _MODELES_HORS_CATALOGUE_CONNUS
    return True


def _valeur_contient_factice_ou_interdit(val: Any, *, key_name: str = "") -> Optional[tuple]:
    """(code, motif) si `val` (recursif) porte un chemin factice, un gabarit <...> ou os.system."""
    if isinstance(val, str):
        if _RE_OS_SYSTEM.search(val):
            return ("REFUS_COMMANDE_INTERDITE", "appel os.system interdit dans le plan")
        if _RE_PATH_FACTICE.search(val):
            return ("REFUS_CHEMIN_FACTICE", f"chemin factice detecte: {val[:80]!r}")
        if key_name.lower() in _PATH_PARAM_KEYS:
            if _RE_PLACEHOLDER_PATH_KEY.search(val):
                return ("REFUS_CHEMIN_FACTICE", f"gabarit <...> dans {key_name}: {val[:80]!r}")
        elif _RE_PLACEHOLDER_CHEVRONS.search(val):
            return ("REFUS_VALEUR_FACTICE", f"gabarit <...> detecte: {val[:80]!r}")
        return None
    if isinstance(val, dict):
        for k, v in val.items():
            err = _valeur_contient_factice_ou_interdit(str(k)) or _valeur_contient_factice_ou_interdit(
                v, key_name=str(k)
            )
            if err:
                return err
        return None
    if isinstance(val, (list, tuple)):
        for item in val:
            err = _valeur_contient_factice_ou_interdit(item, key_name=key_name)
            if err:
                return err
    return None


def _valider_plan_strict(plan: PlanTree) -> None:
    """Dernier verrou avant persistance : plan non vide, chaque sous-objectif nomme, au moins une action,
    zero valeur factice, plan_id uuid4. Leve GOAPRefusalError sinon."""
    if not plan.subgoals:
        raise GOAPRefusalError("REFUS_PLAN_VIDE", "aucun sous-objectif dans le plan")
    try:
        if uuid.UUID(str(plan.plan_id)).version != 4:
            raise ValueError
    except ValueError:
        raise GOAPRefusalError("REFUS_PLAN_ID", f"plan_id {plan.plan_id!r} n'est pas un uuid4 du code")
    for sg in plan.subgoals:
        name = str(getattr(sg, "name", "") or "").strip()
        if not name:
            raise GOAPRefusalError("REFUS_SOUS_OBJECTIF_VIDE", "nom de sous-objectif vide")
        err = _valeur_contient_factice_ou_interdit(name)
        if err:
            raise GOAPRefusalError(*err)
        if not sg.actions:
            raise GOAPRefusalError("REFUS_SOUS_OBJECTIF_VIDE", f"sous-objectif {name!r} sans action")
        for act in sg.actions:
            err = _valeur_contient_factice_ou_interdit(act)
            if err:
                raise GOAPRefusalError(*err)


def _est_takehome(goal: str, sg_name: str = "", actions=None, context: Optional[Dict[str, Any]] = None) -> bool:
    ctx = context if isinstance(context, dict) else {}
    if ctx.get("take_home") or ctx.get("takehome"):
        return True
    blob = " ".join([str(goal or ""), str(sg_name or ""), json.dumps(actions or [], ensure_ascii=False, default=str)])
    return bool(_RE_TAKEHOME.search(blob))


def _deduire_taille_sous_objectif(goal: str, sg_raw: Dict[str, Any], actions: List[Dict[str, Any]],
                                  context: Optional[Dict[str, Any]] = None) -> str:
    """Taille S|M|L : celle declaree par le sous-objectif ou le contexte, sinon deduite des methodes."""
    ctx = context if isinstance(context, dict) else {}
    for brut in (sg_raw.get("taille"), ctx.get("taille")):
        if brut is not None and str(brut).strip().upper() in ("S", "M", "L"):
            return str(brut).strip().upper()
    label = str(sg_raw.get("name") or sg_raw.get("description") or "")
    methodes = [str(a.get("method") or "") for a in actions if isinstance(a, dict)]
    if len(actions) >= 4 or _RE_TAILLE_L.search(f"{goal}\n{label}"):
        return "L"
    if methodes and all(m in _METHODES_S for m in methodes):
        return "S"
    if any(m in _METHODES_L for m in methodes):
        return "L" if len(actions) >= 2 else "M"
    if _RE_TAILLE_S.search(label) and len(actions) <= 2:
        return "S"
    return "M"


def _module_palier():
    _td = str(ROOT / "tools")
    if _td not in sys.path:
        sys.path.insert(0, _td)
    import forge_palier_effort as _pe

    return _pe


def resoudre_palier_sous_objectif(goal: str, sg_raw: Dict[str, Any], actions: List[Dict[str, Any]],
                                  context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """(executant, modele, effort, taille) d'un sous-objectif via forge_palier_effort.resoudre.

    Executant indisponible (forge_task_executor.surface_est_indisponible) ou modele hors quota -> candidat
    suivant ; CODEX puis CLAUDE_HEADLESS_OAUTH en dernier ; take-home = ANTIGRAVITY en tete, puis repli par taille.
    Aucun candidat -> GOAPRefusalError("REFUS_PALIER_INDISPONIBLE")."""
    _pe = _module_palier()
    try:
        import forge_task_executor as _exec_mod
    except ImportError:
        _exec_mod = None
    indispo_fn = getattr(_exec_mod, "surface_est_indisponible", None)

    ctx = context if isinstance(context, dict) else {}
    taille = _deduire_taille_sous_objectif(goal, sg_raw, actions, ctx)
    label = str(sg_raw.get("name") or sg_raw.get("description") or "")
    takehome = _est_takehome(goal, label, actions, ctx)
    candidats = (_CANDIDATS_TAKEHOME + tuple(c for c in _CANDIDATS_PAR_TAILLE[taille] if c not in _CANDIDATS_TAKEHOME)
                 if takehome else _CANDIDATS_PAR_TAILLE[taille])
    maintenant = ctx.get("maintenant")
    # L = fort + haut : c'est la TABLE de forge_palier_effort qui le porte (agy L = effort high) ; aucune
    # escalade n'est inventee ici, seule celle verifiee transmise par le contexte est relayee.
    escalade = ctx.get("escalade")

    motifs: List[str] = []
    for executant, surface in candidats:
        if callable(indispo_fn):
            try:
                motif = indispo_fn(executant, maintenant)
            except Exception:
                motif = None
            if motif:
                motifs.append(f"{executant}: {motif}")
                continue
        try:
            palier = _pe.resoudre(surface, taille=taille, escalade=escalade, census=ctx.get("census"),
                                  maintenant=maintenant)
        except _pe.ModeleHorsQuota as exc:
            motifs.append(f"{executant}({surface}): {exc}")
            continue
        except ValueError as exc:
            motifs.append(f"{executant}({surface}): {exc}")
            continue
        return {"executant": executant, "modele": palier.get("modele"), "effort": palier.get("effort"),
                "taille": taille, "surface": surface}

    raise GOAPRefusalError(
        "REFUS_PALIER_INDISPONIBLE",
        ("take-home : ANTIGRAVITY prioritaire, repli epuise ; " if takehome else "")
        + ("; ".join(motifs) or f"aucun executant disponible pour taille={taille}"),
    )


def _appliquer_paliers_plan(plan: PlanTree, context: Optional[Dict[str, Any]] = None) -> PlanTree:
    for sg in plan.subgoals:
        pal = resoudre_palier_sous_objectif(plan.goal, {"name": sg.name, "taille": sg.taille}, sg.actions, context)
        sg.executant, sg.modele, sg.effort, sg.taille = pal["executant"], pal["modele"], pal["effort"], pal["taille"]
    return plan


def _parse_plan_response(raw: str, goal: str, ring_max: int,
                         context: Optional[Dict[str, Any]] = None) -> PlanTree:
    """Parse la réponse LLM en PlanTree validé : plan_id = uuid4 du CODE (celui du LLM est ignoré),
    zéro valeur factice, chaque sous-objectif non vide et porteur de (executant, modele, effort)."""
    s = (raw or "").strip()
    if s.startswith("```"):
        lines = s.splitlines()
        s = "\n".join(lines[1:-1] if lines and lines[-1].strip() == "```" else lines[1:]).strip()
    try:
        d = json.loads(s)
    except json.JSONDecodeError as e:
        raise GOAPRefusalError("REFUS_JSON_INVALIDE", f"LLM not valid JSON: {e}")
    if not isinstance(d, dict):
        raise GOAPRefusalError("REFUS_JSON_INVALIDE", "la racine du plan doit etre un objet JSON")
    if d.get("error"):
        raise GOAPRefusalError("REFUS_PLAN_LLM", str(d.get("error"))[:200])
    subgoals_raw = d.get("subgoals")
    if not isinstance(subgoals_raw, list) or not subgoals_raw:
        raise GOAPRefusalError("REFUS_PLAN_VIDE", "aucun sous-objectif dans le plan")

    plan = PlanTree(goal=str(d.get("goal") or goal), plan_id=str(uuid.uuid4()),
                    parallel=bool(d.get("parallel", False)), ring_max=ring_max)

    for sg_raw in subgoals_raw:
        if not isinstance(sg_raw, dict):
            raise GOAPRefusalError("REFUS_SOUS_OBJECTIF_VIDE", "sous-objectif non objet")
        sg_name = str(sg_raw.get("name") or sg_raw.get("description") or "").strip()
        if not sg_name:
            raise GOAPRefusalError("REFUS_SOUS_OBJECTIF_VIDE", "sous-objectif sans nom")
        err = _valeur_contient_factice_ou_interdit(sg_name)
        if err:
            raise GOAPRefusalError(*err)
        actions_raw = sg_raw.get("actions")
        if not isinstance(actions_raw, list) or not actions_raw:
            raise GOAPRefusalError("REFUS_SOUS_OBJECTIF_VIDE", f"sous-objectif {sg_name!r} sans action")

        sg = SubGoal(name=sg_name)
        for action_raw in actions_raw:
            err = _valeur_contient_factice_ou_interdit(action_raw)
            if err:
                raise GOAPRefusalError(*err)
            action_norm = action_raw
            if isinstance(action_raw, dict) and "jsonrpc" not in action_raw:
                action_norm = {"jsonrpc": "2.0", **action_raw}
            try:
                validated = parse_intent(json.dumps(action_norm))
                m = validated.get("method", "")
                if ALLOWED_METHODS.get(m, {}).get("ring", 0) > ring_max:
                    continue  # action au-dela du ring : ecartee (sous-objectif vide -> refus ci-dessous)
                sg.actions.append(validated)
            except IntentValidationError:
                _LOG.debug("action invalide ecartee (%s)", sg_name, exc_info=True)
        if not sg.actions:
            raise GOAPRefusalError("REFUS_SOUS_OBJECTIF_VIDE",
                                   f"sous-objectif {sg_name!r} sans action valide (ring_max={ring_max})")
        pal = resoudre_palier_sous_objectif(goal, sg_raw, sg.actions, context)
        sg.executant, sg.modele, sg.effort, sg.taille = pal["executant"], pal["modele"], pal["effort"], pal["taille"]
        plan.subgoals.append(sg)

    _valider_plan_strict(plan)
    return plan


def _filtrer_slots_router_catalogue(router: Any, catalogue_local: Optional[List[str]],
                                    catalogue_cloud: Optional[List[str]]) -> None:
    """Retire d'une instance LLMRouter tout modele absent du catalogue reel (slot vide -> slot retire)."""
    slots = getattr(router, "_slots", None)
    if not isinstance(slots, dict):
        return
    for sname in list(slots.keys()):
        slot = slots.get(sname)
        cfg = getattr(slot, "config", None)
        if not isinstance(cfg, dict):
            continue
        models = list(cfg.get("models") or [])
        valides = [m for m in models if _modele_repli_catalogue_valide(m, catalogue_local, catalogue_cloud)]
        if not valides:
            slots.pop(sname, None)
        elif valides != models:
            slot.config = {**cfg, "models": valides}


def _appeler_llm_planificateur(prompt: str, system: str) -> tuple:
    """Appelle LE modele demande (_planner_model). Repli seulement si ce modele est absent/injoignable :
    repli DIT (warning + trace), borne au catalogue reel ; sinon GOAPRefusalError nomme.

    Rend (texte, trace) avec trace = {modele_demande, modele_appele, repli}."""
    import os
    import requests as _req

    modele_demande = _planner_model()
    max_tok = _planner_max_tokens()
    trace: Dict[str, Any] = {"modele_demande": modele_demande, "modele_appele": None, "repli": None}

    def _ollama(model_name: str) -> str:
        payload = {
            "model": model_name,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "stream": False,
            "format": "json",
            "options": {"num_predict": max_tok},
            "keep_alive": "10m",
        }
        # 90s : laisse le cold-load de laforge-qwen sur APU aboutir.
        r = _req.post(f"{_OLLAMA_BASE_URL}/api/chat", json=payload, timeout=90)
        return (r.json().get("message", {}).get("content", "") or "").strip()

    cat_local = _catalogue_ollama()
    raison = ""
    if _est_modele_local(modele_demande):
        if cat_local is not None and not _modele_dans_catalogue(modele_demande, cat_local):
            raison = f"{modele_demande} absent du catalogue Ollama local"
        else:
            try:
                txt = _ollama(modele_demande)
                if txt:
                    trace["modele_appele"] = modele_demande
                    return txt, trace
                raison = f"reponse vide de {modele_demande}"
            except Exception as exc:
                raison = f"{modele_demande}: {type(exc).__name__}: {str(exc)[:100]}"
        if os.environ.get("LAFORGE_PLANNER_LOCAL_ONLY") == "1":
            raise GOAPRefusalError("REFUS_MODELE_LOCAL_INDISPONIBLE", raison)
    else:
        raison = f"modele cloud demande {modele_demande}"

    cat_cloud = _catalogue_cloud_reel()
    if not _est_modele_local(modele_demande) and not _modele_repli_catalogue_valide(
        modele_demande, cat_local, cat_cloud
    ):
        raise GOAPRefusalError("REFUS_MODELE_HORS_CATALOGUE",
                               f"modele demande {modele_demande!r} absent du catalogue reel")
    try:
        from nokido_agent.app.forge_llm_router import LLMRouter

        router = LLMRouter()
        _filtrer_slots_router_catalogue(router, cat_local, cat_cloud)
        r = router.call_cascade(prompt, use_case="strategy", system=system, max_tokens=max_tok,
                                temperature=0.2, json_mode=True)
    except GOAPRefusalError:
        raise
    except Exception as exc:
        raise GOAPRefusalError("REFUS_REPLI_ECHOUE", f"{raison}; {type(exc).__name__}: {str(exc)[:120]}")
    if not (isinstance(r, dict) and r.get("ok") and (r.get("text") or "").strip()):
        err_r = r.get("error") if isinstance(r, dict) else "reponse vide"
        raise GOAPRefusalError("REFUS_REPLI_ECHOUE", f"{raison}; router={err_r}")
    modele_retour = str(r.get("requested_model") or r.get("model") or r.get("provider") or "").strip()
    if not _modele_repli_catalogue_valide(modele_retour, cat_local, cat_cloud):
        raise GOAPRefusalError("REFUS_REPLI_HORS_CATALOGUE",
                               f"le repli a repondu avec {modele_retour!r}, absent du catalogue reel")
    if _cle_modele(modele_retour) == _cle_modele(modele_demande):
        trace["modele_appele"] = modele_retour
        return r["text"], trace
    msg = f"repli {modele_demande} -> {modele_retour} ({raison})"
    _LOG.warning("[goap] %s", msg)
    trace["modele_appele"] = modele_retour
    trace["repli"] = msg
    return r["text"], trace


async def decompose_goal(
    goal: str,
    context: Optional[Dict[str, Any]] = None,
    ring_max: int = 2,
    max_retries: int = 2,
    llm_call_fn=None,
) -> PlanTree:
    """Décompose un goal en PlanTree via LLM.

    Args:
        goal: objectif en langage naturel ("analyse le repo X pour CVEs")
        context: contexte additionnel (dict libre)
        ring_max: ring maximum autorisé (0-4)
        max_retries: tentatives si LLM hallucine
        llm_call_fn: async fn(prompt, system) -> str
                     Si None: _planner_model() (repli dit, borne au catalogue reel)

    Returns: PlanTree validé et persisté.
    """
    import time as _t

    global _PLAN_CACHE_HITS, _PLAN_CACHE_MISSES
    _ck = _plan_cache_key(goal, context, ring_max)
    _hit = _PLAN_CACHE.get(_ck)
    if _hit and (_t.time() - _hit[0]) < _PLAN_CACHE_TTL:
        _PLAN_CACHE_HITS += 1
        return _hit[1]  # cache : skip l'appel LLM (~40-50s économisés)
    _PLAN_CACHE_MISSES += 1

    # Planner DÉTERMINISTE : goal code reconnaissable -> plan FIXE, bypass total
    # du LLM (ni hallucination ni latence Ollama). Le LLM ne sert qu'aux goals ouverts.
    def _retenir(plan: PlanTree) -> PlanTree:
        _valider_plan_strict(plan)
        persist_plan(plan)
        if len(_PLAN_CACHE) > 256:
            _PLAN_CACHE.clear()
        _PLAN_CACHE[_ck] = (_t.time(), plan)
        return plan

    _tpl = _template_plan(goal, ring_max)
    if _tpl is not None and _tpl.subgoals:
        if context:
            _appliquer_paliers_plan(_tpl, context=context)
        return _retenir(_tpl)

    # Avant : _default_llm_call passait D'ABORD par LLMRouter().call_cascade(use_case="strategy")
    # -> le planner configure laforge-qwen:latest n'etait jamais appele et LiteLLM servait
    # gemini-3.5-flash-lite (job_1cee92d5f432.err, job_5c828cabb55d.err). Desormais : modele demande
    # = modele appele ; repli seulement s'il est absent/injoignable, DIT et borne au catalogue reel.
    modele_trace: Dict[str, Any] = {}
    if llm_call_fn is None:

        async def _default_llm_call(p, s):
            txt, tr = await asyncio.to_thread(_appeler_llm_planificateur, p, s)
            modele_trace.clear()
            modele_trace.update(tr)
            return txt

        llm_call_fn = _default_llm_call

    methods_available = [m for m, meta in ALLOWED_METHODS.items() if meta.get("ring", 0) <= ring_max]
    # Outils DYNAMIQUES forges (registre separe) : injectes pour que le planner les
    # invoque via forge_call_dynamic (1 seul method whitelist, ring-gate).
    dyn = ""
    if "forge_call_dynamic" in methods_available:
        try:
            from nokido_agent.app.forge_tool_forger import forge_list_dynamic_tools

            _lst = forge_list_dynamic_tools().get("tools", [])
            if _lst:
                _rows = [f"  - {t['name']}{t.get('signature', '')} — {t.get('description', '')}" for t in _lst[:30]]
                dyn = (
                    '\n\nOUTILS DYNAMIQUES forges (invoquer via '
                    '{"method":"forge_call_dynamic","params":{"name":"<nom>","kwargs":{...}}}) :\n'
                    + "\n".join(_rows)
                )
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_goap.py', 557, exc_info=True)
    system = GOAP_SYSTEM_PROMPT.format(
        ring_max=ring_max,
        methods=", ".join(sorted(methods_available)),
    ) + dyn
    # Vascularisation (fiche_capability_graph_joint) : le planificateur PREFERE les methodes EPROUVEES
    # par l'usage en trajectoire (joint forge_capability_crosswalk.actions_prouvees sur la preuve reelle
    # des INTENTS = analyze_trajectories, pas le socle MCP). Advisory (aucune methode retiree),
    # reversible (LAFORGE_GOAP_PREUVE=0), fail-open (sans donnee/joint : prompt inchange).
    import os as _os
    import sys as _sys
    if _os.environ.get("LAFORGE_GOAP_PREUVE", "1") != "0":
        try:
            _td = str(ROOT / "tools")
            if _td not in _sys.path:
                _sys.path.insert(0, _td)
            from forge_capability_crosswalk import annotation_preference
            from nokido_agent.app.forge_trajectory import analyze_trajectories

            _stats = analyze_trajectories(limit=500).get("method_stats", {})
            system += annotation_preference(methods_available, ALLOWED_METHODS, _stats)
        except Exception:  # muet-ok : advisory, ne doit jamais casser la planification
            pass
    ctx_str = json.dumps(context or {}, ensure_ascii=False)[:500]
    prompt = f"Goal: {goal}\nContext: {ctx_str}"

    last_err = ""
    last_exc: Optional[BaseException] = None
    for attempt in range(max_retries + 1):
        # Troncature (JSON non termine) : rejouer la meme demande se coupe au meme
        # endroit (23/11 : 3 echecs identiques). On reduit la demande.
        _tronque = any(m in last_err for m in ("Unterminated", "Expecting", "EOF"))
        full_prompt = (
            prompt
            if attempt == 0
            else (
                f"{prompt}\n\n[Erreur tentative {attempt}: {last_err}]\n"
                + ("Reponse TRONQUEE : plan COURT, 5 sous-objectifs au plus, textes de "
                   "80 caracteres au plus.\n" if _tronque else "")
                + "Re-génère le plan JSON en corrigeant l'erreur. Aucun texte hors JSON."
            )
        )
        try:
            raw = await llm_call_fn(full_prompt, system)
            plan = _parse_plan_response(raw, goal, ring_max, context=context)
            plan = _sanitize_plan(plan, goal)  # Grille corrige Réseau (fichier exact, zone_name valide)
            if modele_trace:
                plan.modele_demande = modele_trace.get("modele_demande")
                plan.modele_appele = modele_trace.get("modele_appele")
                plan.repli = modele_trace.get("repli")
            return _retenir(plan)
        except Exception as e:
            last_err = str(e)
            last_exc = e

    # Echec LLM : repli DIT sur le planner deterministe, sinon refus nomme (jamais de plan factice).
    try:
        _tpl_secours = _template_plan(goal, ring_max)
    except Exception:
        _tpl_secours = None
    if _tpl_secours is not None and _tpl_secours.subgoals:
        if context:
            _appliquer_paliers_plan(_tpl_secours, context=context)
        _tpl_secours.repli = f"repli _template_plan ({last_err[:200]})"
        _LOG.warning("[goap] %s", _tpl_secours.repli)
        return _retenir(_tpl_secours)

    code = last_exc.code if isinstance(last_exc, GOAPRefusalError) else "REFUS_DECOMPOSITION_GOAP"
    raise GOAPRefusalError(code, f"GOAP decomposition failed after {max_retries + 1} attempts: {last_err}")


class GOAPExecutionError(GOAPError):
    def __init__(self, message: str, step_idx: int, trajectory: Trajectory):
        super().__init__(message)
        self.step_idx = step_idx
        self.trajectory = trajectory


def make_reconstruction_aware_dispatch(base_dispatch, max_expansions: int = 1):
    """Wraps dispatch_fn avec reconstruction-loss retry.

    Sur échec : calcule Jaccard vs golden_dataset. Si RETRY_WITH_EXPANSION,
    relance forge_extern_patterns en DEEP_AST puis retente une fois.
    Si NO_GOLDEN ou score OK : raise normalement.
    """
    import logging as _log

    _logger = _log.getLogger("Nokido.GOAP.ReconDispatch")
    expansions = [0]

    async def _wrapped(action: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return await base_dispatch(action)
        except GOAPExecutionError:
            raise
        except Exception as first_err:
            if expansions[0] >= max_expansions:
                raise
            try:
                from nokido_agent.app.forge_reconstruction_loss import validate_and_adapt

                task_id = action.get("method", "unknown")
                produced = [{"name": task_id, "arguments": action.get("params", {})}]
                verdict = validate_and_adapt(task_id, {"tool_calls": produced})
                if verdict["status"] == "RETRY_WITH_EXPANSION":
                    expansions[0] += 1
                    from nokido_agent.app.forge_extern_patterns import extract_patterns_from_gitingest

                    lib_hint = action.get("params", {}).get("lib")
                    r = extract_patterns_from_gitingest(lib_name=lib_hint, depth="DEEP_AST")
                    _logger.info(f"[GOAP] Expansion #{expansions[0]} for {task_id} | patterns={r}")
                    return await base_dispatch(action)
            except (GOAPExecutionError, Exception):
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_goap.py', 650, exc_info=True)
            raise first_err from None

    return _wrapped


async def rollback_action(action: Dict[str, Any], result: Any) -> bool:
    """Tente d'annuler une action (best-effort). NON IMPLÉMENTÉ : renvoie False.

    HONNÊTETÉ (audit ZCode 2026-07-23) : l'ancien code renvoyait True sans rien
    annuler = il MENTAIT sur le succès du rollback. Pour un système qui écrit des
    fichiers/exécute du code, prétendre un rollback réussi laisse un état incohérent
    pris pour propre. Tant que les undo réels ne sont pas câblés (write->restore,
    rag_ingest->rag_delete), on renvoie False = "rollback NON effectué", le caller
    sait qu'il reste un résidu à traiter, plutôt que de le croire nettoyé.
    """
    method = action.get("method")
    params = action.get("params", {})
    import logging as _log
    _log.getLogger("Nokido.GOAP").warning(
        "[goap] rollback NON implémenté pour %s (params=%s) — état résiduel NON annulé",
        method, list(params.keys()),
    )
    return False


async def _execute_subgoal(sg: SubGoal, dispatch_fn: Any, traj: Trajectory) -> None:
    """Exécute un subgoal séquentiellement avec arrêt au premier échec."""
    sg_steps: List[TrajectoryStep] = []
    for action in sg.actions:
        step = traj.append(action, agent="goap")
        idx = len(traj.steps) - 1
        step.subgoal = sg.name
        step.subgoal_closed = False
        sg_steps.append(step)
        try:
            # Dispatcher strict ALLOWED_METHODS via forge_trajectory
            result = await dispatch_fn(action)

            # 1. Vérification réponse présente et lisible : aucun succès sans réponse lue, illisible = UNKNOWN
            if result is None:
                traj.fail(idx, "UNKNOWN: absence de reponse du dispatcher (None)")
                raise GOAPExecutionError("Action failed: UNKNOWN: absence de reponse du dispatcher (None)", idx, traj)

            if not isinstance(result, dict):
                traj.fail(idx, f"UNKNOWN: reponse illisible (type {type(result).__name__})")
                raise GOAPExecutionError(f"Action failed: UNKNOWN: reponse illisible (type {type(result).__name__})", idx, traj)

            if not result:
                traj.fail(idx, "UNKNOWN: reponse vide du hub / dispatcher")
                raise GOAPExecutionError("Action failed: UNKNOWN: reponse vide du hub / dispatcher", idx, traj)

            # 2. Gestion des échecs explicites : error OU ok == False OU status == 'UNKNOWN'
            if result.get("error") or result.get("ok") is False or result.get("status") == "UNKNOWN":
                err = result.get("error") or result.get("stderr") or result.get("message") or result.get("reason") or "ok: false"
                msg = err.get("message") if isinstance(err, dict) else str(err)
                traj.fail(idx, msg)
                raise GOAPExecutionError(f"Action failed: {msg}", idx, traj)

            # Succès vérifié
            res_data = result.get("result") if "result" in result else result
            traj.complete(idx, res_data)

        except GOAPExecutionError:
            raise
        except Exception as e:
            traj.fail(idx, str(e))
            raise GOAPExecutionError(f"Execution crash: {e}", idx, traj)

    # Sortie sans exception = sous-but clos (jamais clos en cas d'echec)
    for step in sg_steps:
        step.subgoal_closed = True


async def execute_plan(
    plan: PlanTree,
    dispatch_fn=None,
    rollback: bool = True,
    use_reconstruction_loss: bool = False,
    capacite: int = 0,
) -> Trajectory:
    """Exécute un PlanTree, track dans Trajectory, rollback si échec.

    Args:
        plan: PlanTree issu de decompose_goal
        dispatch_fn: async fn(intent) -> dict
        rollback: si True, tente d'annuler les étapes réussies en cas d'échec
        capacite: capacite explicite de l'appelant (0 par defaut)

    Returns: Trajectory complète.
    """
    import asyncio
    from nokido_agent.app.forge_trajectory import dispatch_intent

    if dispatch_fn is not None:
        fn = dispatch_fn
    elif capacite > 0:
        async def _dispatch_with_cap(intent):
            return await dispatch_intent(intent, capacite=capacite)
        fn = _dispatch_with_cap
    else:
        fn = dispatch_intent
    if use_reconstruction_loss:
        fn = make_reconstruction_aware_dispatch(fn)
    traj = Trajectory(metadata={"goal": plan.goal, "plan_id": plan.plan_id})

    try:
        if plan.parallel:
            # Note: le rollback en parallèle est plus complexe, ici on gather
            results = await asyncio.gather(
                *[_execute_subgoal(sg, fn, traj) for sg in plan.subgoals],
                return_exceptions=True,
            )
            first_goap_err = next((r for r in results if isinstance(r, GOAPExecutionError)), None)
            if first_goap_err is not None:
                raise first_goap_err
            first_exc = next((r for r in results if isinstance(r, BaseException)), None)
            if first_exc is not None:
                raise first_exc
        else:
            for sg in plan.subgoals:
                await _execute_subgoal(sg, fn, traj)

    except GOAPExecutionError as exc:
        if rollback:
            print(f"[goap] Failure detected at step {exc.step_idx}. Starting rollback...")
            # Rollback en sens inverse des étapes complétées
            for i in range(exc.step_idx - 1, -1, -1):
                step = traj.steps[i]
                if step.status == "completed":
                    await rollback_action(step.intent, step.result)

    persist_trajectory(traj)

    try:
        from nokido_agent.app.forge_handoff import compacter_trajectoire_par_sous_but

        compacter_trajectoire_par_sous_but(traj)
    except Exception as _cmp_err:
        __import__("logging").getLogger(__name__).debug(
            "compaction par sous-but ignoree (%s)", _cmp_err
        )

    return traj


# ============================================================
# Queue runner — agent_messages → PlanTree → execute_plan
# ============================================================
def _task_to_intent(task: dict) -> dict:
    """Convert agent_messages task dict → JSON-RPC intent."""
    desc = (task.get("desc") or task.get("title") or "").strip()
    tid = task.get("id") or f"task_{uuid.uuid4().hex[:8]}"
    if desc.startswith("!"):
        return {"jsonrpc": "2.0", "method": "run_shell", "params": {"command": desc[1:].strip()}, "id": tid}
    if desc.lower().startswith("cmd:"):
        return {"jsonrpc": "2.0", "method": "run_shell", "params": {"command": desc[4:].strip()}, "id": tid}
    if desc.lower().startswith(("python:", "py:")):
        code = desc.split(":", 1)[1].strip()
        return {"jsonrpc": "2.0", "method": "run_python", "params": {"code": code}, "id": tid}
    return {
        "jsonrpc": "2.0",
        "method": "llm_call",
        "params": {"prompt": f"[Task: {task.get('title', '')}]\n{desc}"},
        "id": tid,
    }


def tasks_to_plan(tasks: list, ring_max: int = 3) -> PlanTree:
    """Convert list of task dicts (agent_messages format) → PlanTree."""
    plan = PlanTree(goal=f"Queue: {len(tasks)} tasks", ring_max=ring_max, parallel=False)
    for task in sorted(tasks, key=lambda t: t.get("priority", 99)):
        intent = _task_to_intent(task)
        required_ring = ALLOWED_METHODS.get(intent["method"], {}).get("ring", 0)
        if required_ring > ring_max:
            continue
        plan.subgoals.append(SubGoal(name=task.get("title") or task.get("id") or "task", actions=[intent]))
    return plan


async def run_queue(
    agent: str = "agt_daemon",
    max_tasks: int = 10,
    ring_max: int = 3,
    db_path: Optional[Path] = None,
    dispatch_fn=None,
) -> dict:
    """Read pending task_batch from agent_messages, execute as sequential GOAP plan."""
    import sqlite3 as _sql
    from nokido_agent.app.forge_db_path import m2m_path as _m2m_path   # scission M2M : agent_messages, pas goap_plans

    db = Path(db_path) if db_path else Path(_m2m_path())
    try:
        conn = _sql.connect(str(db), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        rows = conn.execute(
            "SELECT id, payload FROM agent_messages WHERE to_agent=? AND status='unread' ORDER BY created_at LIMIT ?",
            (agent, max_tasks * 4),
        ).fetchall()
        conn.close()
    except Exception as e:
        return {"ok": False, "error": str(e)}

    tasks: List[Dict[str, Any]] = []
    msg_ids: List[str] = []
    for row_id, payload_str in rows:
        try:
            payload = json.loads(payload_str)
            if payload.get("type") == "task_batch":
                for t in payload.get("tasks", []):
                    tasks.append(t)
                    msg_ids.append(row_id)
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_goap.py', 827, exc_info=True)

    # Resume stale 'processing' messages (crashed mid-run, > 5 min ago)
    try:
        _rc = _sql.connect(str(db), timeout=10)
        _rc.execute("PRAGMA journal_mode=WAL")
        stale = _rc.execute(
            "SELECT id, payload FROM agent_messages "
            "WHERE to_agent=? AND status='processing' "
            "AND created_at < datetime('now', '-5 minutes') LIMIT ?",
            (agent, max_tasks),
        ).fetchall()
        for sid, spay in stale:
            try:
                sp = json.loads(spay)
                if sp.get("type") == "task_batch":
                    for t in sp.get("tasks", []):
                        tasks.append(t)
                        msg_ids.append(sid)
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_goap.py', 847, exc_info=True)
        # Reset stale to unread so they go through normal path
        if stale:
            _rc.execute(
                "UPDATE agent_messages SET status='unread' WHERE id IN (%s)" % ",".join("?" * len(stale)),
                [r[0] for r in stale],
            )
            _rc.commit()
        _rc.close()
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_goap.py', 857, exc_info=True)

    if not tasks:
        return {"ok": True, "tasks": 0, "skipped": len(rows)}

    tasks = tasks[:max_tasks]
    plan = tasks_to_plan(tasks, ring_max=ring_max)
    persist_plan(plan)

    # Mark as processing before execution (checkpoint start)
    try:
        conn = _sql.connect(str(db), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        for mid in set(msg_ids[: len(tasks)]):
            conn.execute("UPDATE agent_messages SET status='processing' WHERE id=?", (mid,))
        conn.commit()
        conn.close()
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_goap.py', 875, exc_info=True)

    traj = await execute_plan(plan, dispatch_fn=dispatch_fn, rollback=False, capacite=ring_max)
    done = sum(1 for s in traj.steps if s.status == "completed")
    failed = sum(1 for s in traj.steps if s.status == "failed")

    # Mark final status
    try:
        conn = _sql.connect(str(db), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        for mid in set(msg_ids[: len(tasks)]):
            final = "done" if failed == 0 else "partial_done"
            conn.execute("UPDATE agent_messages SET status=? WHERE id=?", (final, mid))
        conn.commit()
        conn.close()
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_goap.py', 891, exc_info=True)

    return {"ok": True, "plan_id": plan.plan_id, "tasks": len(tasks), "completed": done, "failed": failed}


# Audit C2.1 (29/10) : delai de drain_queue appelee depuis une boucle active ; l'appelant est LIBERE a ce delai.
GOAP_DELAI_S = 120.0


def drain_queue(
    agent: str = "agt_daemon",
    max_tasks: int = 10,
    ring_max: int = 3,
    db_path: Optional[Path] = None,
) -> dict:
    """Synchronous wrapper — safe to call from homeostasis tick or CLI."""
    import asyncio

    coro = run_queue(agent, max_tasks, ring_max, db_path)
    try:
        return asyncio.run(coro)
    except RuntimeError:
        # Already inside a running loop
        import concurrent.futures

        # `with` attendait la tache en sortie de bloc (shutdown(wait=True)) et le TimeoutError, leve dans ce
        # handler, remontait a l'appelant : pool ferme SANS attendre, delai rendu comme un echec.
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="goap_drain")
        try:
            return pool.submit(asyncio.run, coro).result(timeout=GOAP_DELAI_S)
        except concurrent.futures.TimeoutError:
            return {"ok": False, "error": "DELAI %.0f s depasse (drain abandonne, appelant libere)" % GOAP_DELAI_S}
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ============================================================
# CLI debug
# ============================================================
if __name__ == "__main__":
    import sys

    if "--list-plans" in sys.argv:
        plans = list_plans(20)
        print(json.dumps(plans, indent=2, ensure_ascii=False))
    elif "--load" in sys.argv:
        idx = sys.argv.index("--load")
        plan_id = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ""
        p = load_plan(plan_id)
        print(json.dumps(p.to_dict() if p else {"error": "not found"}, indent=2, ensure_ascii=False))
    elif "--methods" in sys.argv:
        ring = int(sys.argv[sys.argv.index("--ring") + 1]) if "--ring" in sys.argv else 2
        avail = {m: v for m, v in ALLOWED_METHODS.items() if v.get("ring", 0) <= ring}
        print(json.dumps(avail, indent=2))
    elif "--drain-queue" in sys.argv:
        _agent = sys.argv[sys.argv.index("--agent") + 1] if "--agent" in sys.argv else "agt_daemon"
        _ring = int(sys.argv[sys.argv.index("--ring") + 1]) if "--ring" in sys.argv else 3
        _max = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 10
        print(json.dumps(drain_queue(agent=_agent, max_tasks=_max, ring_max=_ring), indent=2))
    else:
        print("Usage:")
        print("  forge_goap.py --list-plans              # plans récents")
        print("  forge_goap.py --load <plan_id>          # charger un plan")
        print("  forge_goap.py --methods [--ring N]      # méthodes disponibles par ring")
        print("  forge_goap.py --drain-queue [--agent X] [--ring N] [--max N]  # exécute queue")

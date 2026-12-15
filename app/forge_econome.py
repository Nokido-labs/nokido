# -*- coding: utf-8 -*-
"""
forge_econome.py — Organe ECONOME (gouverneur du cout cloud)
============================================================
Organe P2 jusqu'ici DORMANT (cf. forge_organ_agents : "budget cloud :
CORTISOL_QUOTA_CLOUD emis, gate s'en sert, PAS DE GOUVERNEUR SOURCE").

L'efferent existait deja et n'attendait qu'une source :
  - forge_llm_router.call_cascade : cortisol > 0.5 -> cascade LOCAL-ONLY.
  - forge_orchestration_gate : cortisol -> escalade cloud bloquee (garde cout).
  - forge_provider_quota.should_skip/filter_chain : ecarte les providers epuises.

L'ECONOME est la SOURCE : a chaque tick homeostatique il lit le cout reel du
jour (forge_token_monitor.daily_report = table token_usage) + la pression quota
(providers cloud epuises) et EMET CORTISOL_QUOTA_CLOUD proportionnellement
(forge_endocrine.release). Emission CONTINUE (vs 1x/jour par daily_report).

Anti-dup : reutilise daily_report (cout), should_skip (quota), endocrine.release
(emission). Ne re-tracke rien.
"""
from __future__ import annotations

import os
from typing import Optional

# Providers cloud tier-0 (free/quota) — pression quota = fraction epuisee.
CLOUD_TIER0 = (
    "groq", "cerebras", "nvidia", "mistral",
    "openrouter", "sambanova", "cohere",  # gpt4o_github RETIRE 15/10 (410 Gone)
)

# Surfaces reellement consommees (26/11, LOT 2) : hors API a en-tetes ; seule AGY a une mesure locale.
SURFACES_REELLES = (
    "AGY", "CLAUDE_HEADLESS", "CLAUDE_HEADLESS_OAUTH", "CODEX",
    "OPENCODE_GLM", "OPENCODE_DEFAUT2", "MAMMOUTH_HEADLESS",
)


def etat_agy() -> str:
    """'EPUISE' | 'DISPONIBLE' | 'INCONNU' d'AGY d'apres _fetch_agy_models_quota (absence de preuve = INCONNU)."""
    try:
        try:
            from forge_quota_tracker import _fetch_agy_models_quota  # meme dossier app/
        except ImportError:  # pragma: no cover - namespace legacy (nokido_agent) hors ce worktree
            from nokido_agent.app.forge_quota_tracker import _fetch_agy_models_quota
        m = _fetch_agy_models_quota()
    except Exception:
        return "INCONNU"
    sts = [(v or {}).get("status") for v in (m or {}).values()]
    if not sts:
        return "INCONNU"
    if all(x == "quota_reached" for x in sts):
        return "EPUISE"
    if any(x == "ok" for x in sts):
        return "DISPONIBLE"
    return "INCONNU"


def _etat_surface(nom: str) -> str:
    return etat_agy() if nom == "AGY" else "INCONNU"  # aucune mesure pour les surfaces CLI


# Seuil doc : CORTISOL_QUOTA_CLOUD produite quand cost/daily_budget > 0.8.
RATIO_ONSET = 0.8
DEFAULT_DAILY_BUDGET_USD = 5.0
CORTISOL_TTL_S = 1800  # 30 min : re-emis chaque tick si le stress persiste, decay sinon.


def _daily_cost() -> Optional[float]:
    """Cout cloud reel du jour ($) — reutilise forge_token_monitor.daily_report.

    None = ILLISIBLE (constitution UNKNOWN != NO, NR test_econome_inconnu_pas_calme_nr) : avant le 26/11 une
    lecture en echec rendait 0.0, un faux calme qui retenait le cortisol."""
    try:
        from nokido_agent.app.forge_token_monitor import daily_report
        return float(daily_report().get("daily_cost_usd", 0.0) or 0.0)
    except Exception:
        __import__("logging").getLogger(__name__).debug("cout du jour ILLISIBLE", exc_info=True)
        return None


def _quota_pressure() -> tuple[Optional[float], int]:
    """(fraction des providers cloud tier-0 epuises parmi les LISIBLES, nombre d'illisibles).

    Pression None = aucun fournisseur lisible. Un fournisseur illisible n'est compte ni epuise ni disponible :
    il sort du denominateur et se compte a part (symetrie : l'inconnu ne fabrique ni calme ni pression)."""
    try:
        from nokido_agent.app import forge_provider_quota as _fpq
        _etat = getattr(_fpq, "etat_quota", None)
    except Exception:
        __import__("logging").getLogger(__name__).debug("forge_provider_quota ILLISIBLE", exc_info=True)
        return None, len(CLOUD_TIER0)
    lisibles = 0
    exhausted = 0
    illisibles = 0
    for p in CLOUD_TIER0:
        try:
            if _etat is not None:
                e = _etat(p)
                if e == "INCONNU":
                    illisibles += 1
                    continue
                exhausted += 1 if e == "EPUISE" else 0
            elif _fpq.should_skip(p):
                exhausted += 1
            lisibles += 1
        except Exception:
            illisibles += 1
            __import__("logging").getLogger(__name__).debug("quota ILLISIBLE pour %s", p, exc_info=True)
    for nom in SURFACES_REELLES:
        e = _etat_surface(nom)
        if e == "INCONNU":
            illisibles += 1
            continue
        exhausted += 1 if e == "EPUISE" else 0
        lisibles += 1
    return ((exhausted / lisibles) if lisibles else None), illisibles


def _stress_level(ratio: float, quota_pressure: float) -> float:
    """Niveau de cortisol [0..1]. Cost-stress des ratio>0.8 ; quota-stress des 50% epuises."""
    cost_stress = 0.0
    if ratio >= RATIO_ONSET:
        cost_stress = min(1.0, 0.5 + (ratio - RATIO_ONSET) * 1.25)  # 0.8->0.5, 1.2->1.0
    quota_stress = 0.0
    if quota_pressure >= 0.5:
        quota_stress = min(1.0, quota_pressure)  # 0.5->0.5, 1.0->1.0
    return max(cost_stress, quota_stress)


def govern_budget(daily_budget: Optional[float] = None, emit: bool = True) -> dict:
    """Gouverne le cout cloud : lit cout+quota reels, emet CORTISOL_QUOTA_CLOUD.

    Retour = snapshot ECONOME. Re-emis chaque tick (source de l'efferent deja cable).
    N'emet PAS de cortisol si stress < 0.5 (laisse decroitre — un 0 raierait l'episode).
    """
    if daily_budget is None:
        try:
            daily_budget = float(os.environ.get("LAFORGE_DAILY_BUDGET_USD", DEFAULT_DAILY_BUDGET_USD))
        except Exception:
            daily_budget = DEFAULT_DAILY_BUDGET_USD

    cost = _daily_cost()
    ratio = (cost / daily_budget) if (cost is not None and daily_budget > 0) else (None if cost is None else 0.0)
    qp, n_illisibles = _quota_pressure()
    # Stress calcule sur la part LISIBLE seulement ; l'inconnu n'y entre ni comme 0 rassurant ni comme alarme.
    stress = _stress_level(ratio or 0.0, qp or 0.0)
    mesure = {"cout": "ILLISIBLE" if cost is None else "LUE",
              "quota": "ILLISIBLE" if qp is None else "LUE",
              "fournisseurs_illisibles": n_illisibles}
    incertain = cost is None or qp is None

    emitted = False
    if emit and stress >= 0.5:
        try:
            from nokido_agent.app.forge_endocrine import release
            release(
                "CORTISOL_QUOTA_CLOUD",
                level=stress,
                ttl_s=CORTISOL_TTL_S,
                source="econome",
                reason="cost %s/%.0f ratio=%s quota_exhausted=%s" % (
                    "ILLISIBLE" if cost is None else "$%.2f" % cost, daily_budget,
                    "ILLISIBLE" if ratio is None else "%.2f" % ratio, "ILLISIBLE" if qp is None else "%.0f%%" % (qp * 100)),
                meta={
                    "cost_usd_today": None if cost is None else round(cost, 4),
                    "daily_budget": daily_budget,
                    "ratio": None if ratio is None else round(ratio, 3),
                    "quota_pressure": None if qp is None else round(qp, 3),
                    "mesure": mesure,
                },
            )
            emitted = True
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_econome.py', 111, exc_info=True)

    return {
        "ok": True,
        "cost_usd_today": None if cost is None else round(cost, 4),
        "daily_budget": daily_budget,
        "ratio": None if ratio is None else round(ratio, 3),
        "quota_pressure": None if qp is None else round(qp, 3),
        "stress": round(stress, 3),
        "cortisol_emitted": emitted,
        "mesure": mesure,
        "recommendation": "local_first+agy" if stress >= 0.5 else ("INCERTAIN" if incertain else "normal"),
    }


def run_cycle() -> dict:
    """Alias homeostatique (convention des organes du tick)."""
    return govern_budget()

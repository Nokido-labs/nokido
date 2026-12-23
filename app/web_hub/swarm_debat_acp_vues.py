# -*- coding: utf-8 -*-
"""Section K (consigne ui_lot_owner_20261123_soir) : donnees MESUREES des pages /swarm et /forge/debate.

Module de vues dedie (app.py est CRITIQUE) : monte par wired_routes, comme hub_vues.

Source UNIQUE des participants : `forge_debate_job.preflight_providers` (table provider_scores,
lecture `mode=ro`, statut/grade/ttft/fraicheur). Aucun registre ajoute : la doctrine du preflight
(tools/forge_debate_job.py, bloc « ON NE CREE AUCUN REGISTRE ») s'applique ici aussi. Trois etats par
provider (ELIGIBLE / INELIGIBLE / INCONNU) avec le motif ; base illisible -> liste vide ET raison dite.

  GET /api/swarm/participants -> menu du swarm (providers mesures + roles du fan-out du hub)
  GET /api/debate/options     -> participants, roles, tours, criteres d'arret, juges,
                                 efforts, combinaisons proposees et prix (cout estime)

Les validateurs `roles_swarm` et `params_debat` servent aux relais POST de wired_routes : ce qui part
vers le hub ou le worker deporte est borne et typé, jamais recopie brut depuis le navigateur.
"""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter
from fastapi.responses import JSONResponse

__FORGE_COLOR__ = "peau/section K : participants mesures du swarm et parametres du debat"

log = logging.getLogger("nokido.hub.swarm_debat")
router = APIRouter()

SOURCE_MESURE = "provider_scores (tools/forge_debate_job.py preflight_providers, lecture seule)"
_PROVIDER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,39}$")
_ROLE_RE = re.compile(r"^[A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9_ \-]{0,39}$")
MAX_PARTICIPANTS = 8
MAX_ASK = 400
TOURS_MIN, TOURS_MAX = 1, 3  # borne du worker deporte (tools/forge_debate_run_job.py)

# Roles du fan-out REEL du hub (tools/nokido_hub.py swarm_run, `default_roles`) : memes noms, memes
# consignes ; le provider n'est plus fige, il est CHOISI dans le menu mesure.
ROLES_SWARM = [
    {"role": "PLANNER", "ask": "Plan en 4 étapes, liste numérotée."},
    {"role": "CODER", "ask": "Écris le code demandé (~15 lignes)."},
    {"role": "TESTER", "ask": "Écris 3 tests pytest (cas nominal, limite, erreur)."},
    {"role": "REVIEWER", "ask": "Checklist sécurité courte (5 points)."},
]


def _debat():
    from nokido_agent.tools import forge_debate_job as D

    return D


def _preflight() -> dict:
    """Etat MESURE des providers (meme lecteur que le debat). Jamais leve : illisible = dit."""
    try:
        return _debat().preflight_providers()
    except Exception as e:  # noqa: BLE001
        from app.web_hub import erreur_publique
        log.warning("preflight providers illisible : %s", e)
        return {"lisible": False, "raison": erreur_publique(e, "preflight providers illisible"),
                "eligibles": [], "detail": []}


def _participants(pf: dict) -> list:
    """ELIGIBLE d'abord (deja tries par ttft), puis INCONNU, puis INELIGIBLE ; motif conserve."""
    rang = {"ELIGIBLE": 0, "INCONNU": 1, "INELIGIBLE": 2}
    elig = [d["provider"] for d in pf.get("eligibles") or []]
    out = []
    for d in pf.get("detail") or []:
        if not isinstance(d, dict) or not _PROVIDER_RE.match(str(d.get("provider") or "")):
            continue
        out.append({k: d.get(k) for k in ("provider", "etat", "statut", "grade", "ttft_ms", "age_s", "motif")})
    out.sort(key=lambda d: (rang.get(d["etat"], 3),
                            elig.index(d["provider"]) if d["provider"] in elig else 0))
    return out


@router.get("/api/swarm/participants")
async def api_swarm_participants():
    pf = _preflight()
    return JSONResponse({"source": SOURCE_MESURE, "lisible": bool(pf.get("lisible")),
                         "raison": pf.get("raison"), "participants": _participants(pf),
                         "roles": ROLES_SWARM})


def _prix(providers: list) -> dict:
    """{provider: tier, prix, contexte, modele} depuis forge_provider_specs (SOURCE DES PRIX)."""
    from nokido_agent.app.forge_provider_specs import get_spec, get_tier

    out = {}
    for p in providers:
        spec = get_spec(p)
        # une surface `*_cli` est un abonnement : le repli par prefixe de get_tier donnerait
        # a `claude_cli` le tarif au token de l'API `claude`.
        out[p] = {"tier": "subscription_quota" if p.endswith("_cli") else get_tier(p),
                  **{k: spec.get(k) for k in
                     ("cost_usd_per_1m_in", "cost_usd_per_1m_out", "context", "model")}}
    return out


@router.get("/api/debate/options")
async def api_debate_options():
    pf = _preflight()
    parts = _participants(pf)
    try:
        D = _debat()
        roles = [{"nom": n, "consigne": c} for n, c in D._ROLES]
        arrets = [{"id": k, "description": v} for k, v in D.ARRETS.items()]
        quorum = D.QUORUM_MIN
    except Exception as e:  # noqa: BLE001
        log.warning("forge_debate_job illisible : %s", e)
        roles, arrets, quorum = [], [{"id": "tours_fixes", "description": "joue tous les tours"}], 2
    juges = ["router"] + [p["provider"] for p in parts if p["etat"] == "ELIGIBLE"]
    propose = {"combinaisons": [], "indisponibles": [], "raison": None}
    efforts, prix, estimation = [], {}, None
    try:
        D = _debat()
        efforts = [{"id": k, **v} for k, v in D.EFFORTS.items()]
        estimation = {"prompt_moyen": D.PROMPT_MOYEN_TOKENS, "juge_max_tokens": D.JUGE_MAX_TOKENS,
                      "formule": D.FORMULE_COUT}
        prix = _prix([p["provider"] for p in parts])
        propose = D.combinaisons(pf, prix)
    except Exception as e:  # noqa: BLE001
        from app.web_hub import erreur_publique
        log.warning("combinaisons de debat indisponibles : %s", e)
        propose["raison"] = erreur_publique(e, "Combinaisons de débat indisponibles")
    return JSONResponse({"source": SOURCE_MESURE, "lisible": bool(pf.get("lisible")),
                         "raison": pf.get("raison"), "participants": parts, "roles": roles,
                         "tours": {"min": TOURS_MIN, "max": TOURS_MAX}, "arrets": arrets,
                         "juges": juges, "quorum": quorum, "efforts": efforts,
                         "combinaisons": propose["combinaisons"],
                         "combinaisons_raison": propose["raison"],
                         "indisponibles": propose["indisponibles"],
                         "prix": prix, "estimation": estimation})


def roles_swarm(brut) -> tuple:
    """(roles valides, erreur). `None` -> (None, None) : le hub garde ses defauts."""
    if brut is None:
        return None, None
    if not isinstance(brut, list) or not brut or len(brut) > MAX_PARTICIPANTS:
        return None, "roles : liste de 1 a %d participants" % MAX_PARTICIPANTS
    out = []
    for r in brut:
        if not isinstance(r, dict):
            return None, "roles : chaque participant est un objet {role, provider, ask}"
        role, prov, ask = str(r.get("role") or ""), str(r.get("provider") or ""), r.get("ask")
        if not _ROLE_RE.match(role) or not _PROVIDER_RE.match(prov):
            return None, "roles : role/provider invalide (%r, %r)" % (role[:40], prov[:40])
        if ask is not None and (not isinstance(ask, str) or len(ask) > MAX_ASK):
            return None, "roles : ask = texte de %d caracteres au plus" % MAX_ASK
        out.append({"role": role, "provider": prov, "ask": ask or ""})
    return out, None


def params_debat(body: dict) -> tuple:
    """(participants, juge, arret, effort, erreur) pour /api/debate/run ; participants None = panel mesure."""
    def _refus(msg):
        return None, None, None, None, msg

    juge = str(body.get("juge") or "router")
    if not _PROVIDER_RE.match(juge):
        return _refus("juge invalide")
    arret = str(body.get("arret") or "tours_fixes")
    if arret not in ("tours_fixes", "consensus"):
        return _refus("arret inconnu (tours_fixes | consensus)")
    effort = str(body.get("effort") or "moyen")
    if effort not in ("bas", "moyen", "haut"):
        return _refus("effort inconnu (bas | moyen | haut)")
    brut = body.get("participants")
    if brut in (None, []):
        return None, juge, arret, effort, None
    if not isinstance(brut, list) or len(brut) > MAX_PARTICIPANTS:
        return _refus("participants : liste de %d au plus" % MAX_PARTICIPANTS)
    parts = []
    for x in brut:
        if not isinstance(x, dict):
            return _refus("participants : objets {nom, provider, role}")
        nom, prov, role = str(x.get("nom") or ""), str(x.get("provider") or ""), x.get("role")
        if not _ROLE_RE.match(nom) or not _PROVIDER_RE.match(prov):
            return _refus("participant invalide (%r, %r)" % (nom[:40], prov[:40]))
        if not isinstance(role, str) or not role.strip() or len(role) > MAX_ASK:
            return _refus("role : texte non vide de %d caracteres au plus" % MAX_ASK)
        parts.append({"nom": nom, "provider": prov, "role": role.strip()})
    return parts, juge, arret, effort, None

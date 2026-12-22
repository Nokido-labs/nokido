# -*- coding: utf-8 -*-
"""forge_palier_effort -- UNE table : modele ET effort par taille de tache (S|M|L) et par surface headless.

Levier A (owner 23/10). Source UNIQUE : l'executeur (`_MODELE_CLAUDE_PAR_TAILLE`, `_args_claude`) et la facade
`nokido_headless` la consomment, aucune valeur n'est dispersee.

Regles :
- un modele que le census (sandbox/free_tier_census.json) PROUVE a 0 req/min est REFUSE, jamais tente ;
- un drapeau d'effort se LIT dans l'aide du binaire (DRAPEAUX_LUS) ; drapeau absent = UNKNOWN journalise, pas d'invention ;
- S = bas, M = bas, L = moyen ; effort HAUT seulement sur escalade apres echec VERIFIE (nr_rouge | juge), jamais par defaut.
"""
from __future__ import annotations

import logging
from pathlib import Path

__FORGE_COLOR__ = "interface/lanceur_client : table unique modele+effort par palier S|M|L (levier A)"

_LOG = logging.getLogger(__name__)
_ROOT = Path(__file__).resolve().parent.parent

TAILLES = ("S", "M", "L")
SURFACES = ("claude", "agy", "vibe", "opencode", "claude_api", "codex")
ESCALADES = ("nr_rouge", "juge")          # echecs VERIFIES : seuls motifs d'un effort haut
EFFORT_ESCALADE = "high"
EFFORTS_HAUTS = ("high", "xhigh", "max")

# Fournisseur tel que nomme au census (cle `fournisseur:modele`).
FOURNISSEUR = {"claude": "anthropic", "agy": "google", "vibe": "mistral", "opencode": "ollama", "claude_api": "anthropic", "codex": "openai"}

# Drapeaux d'effort LUS dans l'aide du binaire. `drapeau` None = absent/illisible = UNKNOWN.
DRAPEAUX_LUS = {
    # codex : cle `model_reasoning_effort` VERIFIEE dans config-reference.md (30/10), passee par `codex exec -c`.
    "codex": {"drapeau": "-c model_reasoning_effort", "commande_aide": "developers.openai.com/codex/config-file/config-reference.md",
              "niveaux_aide": ("low", "medium", "high")},
    "claude": {"drapeau": "--effort", "commande_aide": "claude --help",
               "niveaux_aide": ("low", "medium", "high", "xhigh", "max")},
    # agy : aide RELUE le 30/10 puis le 18/12 (agy 1.6.0, sortie owner cmd-009ebbd895a4) : --effort none|...|max.
    "agy": {"drapeau": "--effort", "commande_aide": "agy --help (agy 1.6.0, relue le 18/12, sortie owner)",
            "niveaux_aide": ("none", "low", "medium", "high", "xhigh", "max")},
    # 18/12 (sortie owner cmd-009ebbd895a4, NR test_palier_effort_drapeaux_mesures_nr) : aides RELUES sur les binaires.
    # Un drapeau lu ici n'est consomme que par l'executeur qui l'ECRIT dans l'argv ; aujourd'hui seul AGY le fait.
    "vibe": {"drapeau": "--thinking", "commande_aide": "vibe --help (vibe 3.1.5, relue le 18/12)",
             "niveaux_aide": ("off", "low", "medium", "high", "xhigh", "max")},
    # opencode v2 : l'effort est un SUFFIXE du modele (`--model provider/model#variant`), pas un drapeau separe.
    "opencode": {"drapeau": "#variant", "commande_aide": "opencode run --help (opencode v2.4.2, relue le 18/12)",
                 "niveaux_aide": ()},
    "copilot": {"drapeau": "--reasoning-effort", "commande_aide": "copilot --help (Copilot CLI 1.0.128, relue le 18/12)",
                "niveaux_aide": ("none", "minimal", "low", "medium", "high", "xhigh", "max")},
    "mammouth": {"drapeau": "--variant", "commande_aide": "mammouth run --help (1.17.11.2, relue le 18/12)",
                 "niveaux_aide": ()},
    # gemini 0.51.0 : AUCUN drapeau d'effort dans l'aide relue le 18/12 -> None (UNKNOWN), jamais invente.
    "gemini": {"drapeau": None, "commande_aide": "gemini --help (0.51.0, relue le 18/12 : pas de drapeau d'effort)",
               "niveaux_aide": ()},
    "claude_api": {"drapeau": "effort", "commande_aide": "API Messages : parametre effort (doc platform.claude.com)",
                   "niveaux_aide": ("low", "medium", "high")},
}

# LA table : (modele, effort) par surface et taille. Effort None = pas de drapeau connu.
TABLE = {
    # modele None : celui du profil Codex de l'owner (aucun modele Codex mesure au census) ; seul l'effort est regle.
    # aligne sur _EFFORT_CODEX_PAR_TAILLE (decision deja en place, NR test_codex_effort_selon_taille_nr)
    # 20/12 (owner : « y a pas d'effort sur codex, que deux modeles joignables » ; quota mensuel Free tres petit) :
    # plus d'effort ; la taille choisit le modele parmi les deux VISIBLES au compte (models_cache.json 20/12).
    # NR : test_palier_codex_effort_nr, test_codex_effort_selon_taille_nr
    "codex": {"S": ("gpt-5.6-luna", None), "M": ("gpt-6-luna", None), "L": ("gpt-6-luna", None)},
    "claude": {"S": ("claude-haiku-5-5", "low"), "M": ("claude-sonnet-5-5", "low"), "L": ("claude-opus-5-5", "medium")},
    # agy (owner 30/10 « Gemini 4 Argon tres puissant mais vide les tokens ») : modele LEGER pose par taille, jamais le
    # /model de l'owner par defaut ; `agy models` (30/10) : gemini-3.8-flash-{low,medium,high}, gemini-4-argon-* --
    # Argon reserve a l'escalade verifiee, jamais par defaut. 6/11 (owner, `agy models` relu) : le groupe Claude et GPT
    # d'AGY a son propre quota, 96,8 % le 6/11, quand flash-low rendait « Individual quota reached » et des rendus faux.
    # 6/11 17:30 (owner) : Claude hors quota jusqu'a ~19:33, Gemini revenu, « argon a tres peu de quota restant, reste sur 3.8 et
    # en dessous si necessaire ». Retour sur Claude a decider : le choix par modele suivra la lecture du quota.
    # AGY refuse un suffixe de modele qui contredit --effort : les deux vont ensemble.
    # 16/11 (`agy models` relu par l'owner ; doc antigravity.google/docs/models.md) : Gemini 4 Hydrogen = code courant,
    # tous plans, efforts low|medium|high|xhigh -> S/M. L RESTE sur 3.8-flash-medium : _modele_agy met une tache L en
    # attente tant que l'etat quota de SON modele est inconnu (prouve seulement par une delegation reussie) ; basculer L
    # sur un Hydrogen jamais prouve bloquerait toutes les L. Orchestrator (Argon) = gemini-pro-orchestrator-g1-pro :
    # planifie avec Argon -> reserve a l'escalade/au collaboratif (forcage LAFORGE_AGY_MODEL), jamais par defaut.
    "agy": {"S": ("gemini-4-hydrogen-low", "low"), "M": ("gemini-4-hydrogen-low", "low"),
            "L": ("gemini-4-hydrogen-high", "high")},
    "vibe": {t: ("codestral-latest", None) for t in TAILLES},
    # opencode : S local (Ollama, 0 jeton cloud) ; M/L = modele de l'instance (config), non pose par la facade.
    "opencode": {"S": ("qwen2.5-coder:7b", None), "M": (None, None), "L": (None, None)},
    "claude_api": {"S": ("claude-haiku-5-5", "low"), "M": ("claude-sonnet-5-5", "low"), "L": ("claude-opus-5-5", "medium")},
}

# Replis ordonnes par surface et taille en cas de modele hors quota/epuise.
REPLIS = {
    "agy": {
        # 02/12 (OPENCODE_GLM 797137820, relecture externe) : gemini-3.8-flash-* n'est plus servi par AGY (owner :
        # absent des modeles disponibles) -- un repli vers lui n'aboutissait jamais.
        # 16/12 owner « sur neon, argon et carbon il doit repondre » : rester sur Gemini (neon puis carbon, ids
        # `agy models` du 06/12) avant le groupe Claude. NR test_agy_trois_orchestrateurs_nr.
        "S": (("gemini-4-neon-low", "low"), ("gemini-4-carbon-low", "low"), ("claude-sonnet-5-5-low", "low")),
        "M": (("gemini-4-neon-low", "low"), ("gemini-4-carbon-low", "low"), ("claude-sonnet-5-5-low", "low")),
        "L": (("gemini-4-neon-high", "high"), ("gemini-4-carbon-high", "high"), ("claude-opus-5-5-medium", "medium")),
    },
}

# 16/12 owner : les trois orchestrateurs AGY, dans l'ordre d'essai (Neon, Carbon, Argon) avant la table.
ORCHESTRATEURS_AGY = ("gemini-pro-orchestrator-neon", "gemini-pro-orchestrator", "gemini-pro-orchestrator-argon")

# Efforts supportes par modele connu sur sa surface.
# Modele absent = pas de plafond connu (INCONNU, on ne bride pas).
# Faits tires de DRAPEAUX_LUS, TABLE, `agy models` (30/10) et platform.claude.com.
EFFORTS_SUPPORTES: dict[tuple[str, str], tuple[str, ...]] = {
    # agy : gemini-3.8-flash-{low,medium,high} supportent low, medium, high selon `agy models`
    # 16/11 `agy models` : gemini-4-hydrogen-{low,medium,high,xhigh}
    ("agy", "gemini-4-hydrogen-low"): ("low", "medium", "high", "xhigh"),
    # 16/11 choix owner « basculer L sur Hydrogen » : L restait sur 3.8-flash-medium, dont plus aucune S/M n'ecrivait la
    # preuve de sante -> toute L attendait indefiniment (NR test_agy_L_hydrogen_preuve_famille_nr). Effort haut si L.
    ("agy", "gemini-4-hydrogen-high"): ("low", "medium", "high", "xhigh"),
    # 01/12 : entrees gemini-3.8-flash-{low,medium} RETIREES -- agy rend « --effort is not supported for model
    # gemini-3.8-flash-* » (agy_job_c570461d ; drapeau omis par forge_task_executor.effort_pour_modele_agy) et
    # « gemini-3.8-flash-medium is not recognized as a known model » (agy_job_fa6b5412). Aucun plafond a declarer.
    ("agy", "claude-sonnet-5-5-low"): ("low", "medium", "high"),
    ("agy", "claude-opus-5-5-medium"): ("low", "medium", "high"),
    # claude_api : platform.claude.com specifie low, medium, high pour l'API Messages
    ("claude_api", "claude-haiku-5-5"): ("low", "medium", "high"),
    ("claude_api", "claude-sonnet-5-5"): ("low", "medium", "high"),
    ("claude_api", "claude-opus-5-5"): ("low", "medium", "high"),
    # claude CLI : aide binaire
    ("claude", "claude-haiku-5-5"): ("low", "medium", "high", "xhigh", "max"),
    ("claude", "claude-sonnet-5-5"): ("low", "medium", "high", "xhigh", "max"),
    ("claude", "claude-opus-5-5"): ("low", "medium", "high", "xhigh", "max"),
}

ORDRE_EFFORT = ("low", "medium", "high", "xhigh", "max")


def borner_effort(surface: str, modele: str | None, effort: str | None) -> tuple[str | None, str | None]:
    """Si l'effort demande n'est pas supporte pour ce (surface, modele), rend le plus haut
    niveau supporte INFERIEUR et un motif ; sinon (effort, None).
    Un modele absent de EFFORTS_SUPPORTES = pas de plafond connu (INCONNU, inchange)."""
    if effort is None or modele is None:
        return effort, None
    cle = (surface, modele)
    if cle not in EFFORTS_SUPPORTES:
        return effort, None
    supportes = EFFORTS_SUPPORTES[cle]
    if effort in supportes:
        return effort, None
    # Chercher le plus haut niveau supporte inferieur a `effort`
    if effort in ORDRE_EFFORT:
        idx = ORDRE_EFFORT.index(effort)
        candidats_inferieurs = [niv for niv in ORDRE_EFFORT[:idx] if niv in supportes]
        if candidats_inferieurs:
            repli = candidats_inferieurs[-1]
            motif = "effort %r non supporte par %s:%s -> borne a %r" % (effort, surface, modele, repli)
            return repli, motif
    # Effort demande SOUS tous les niveaux supportes (ou hors echelle) : le plus BAS supporte -- un bornage
    # n'augmente jamais l'effort (et donc le cout) au-dela du minimum accepte par le modele.
    repli = supportes[0] if supportes else effort
    motif = "effort %r non supporte par %s:%s -> borne a %r" % (effort, surface, modele, repli)
    return repli, motif

_TOURS_CLAUDE = {"S": 15, "M": 40, "L": 80}


class ModeleHorsQuota(ValueError):
    """Le census prouve le modele hors d'usage (0 req/min ou mort) : refuse, jamais tente."""


def _taille(valeur) -> str:
    t = str(valeur if valeur is not None else "M").strip().upper()
    if t not in TAILLES:
        raise ValueError("taille refusee : %r (attendu : %s)" % (valeur, "|".join(TAILLES)))
    return t


def modele_de(surface: str, taille: str):
    """Modele de la table (sans census) -- pour les modules qui derivent leur constante de la table."""
    return TABLE[surface][_taille(taille)][0]


def resoudre(surface: str, taille="M", effort=None, escalade=None, census=None, maintenant: float | None = None,
             mode: str | None = None) -> dict:
    """Modele + effort retenus pour (surface, taille). ValueError : surface/taille/escalade/effort/mode refuses ;
    ModeleHorsQuota : census a 0 req/min ou quota epuise. Si le modele de la table est epuise, bascule sur les
    replis declares par la table. `effort` n'est accepte que s'il n'est pas haut (sinon escalade exigee)."""
    if surface not in TABLE:
        raise ValueError("surface refusee : %r (attendu : %s)" % (surface, "|".join(SURFACES)))
    if mode is not None and mode != "orchestrator":
        raise ValueError("mode inconnu : %r" % (mode,))
    t = _taille(taille)
    if escalade is not None and escalade not in ESCALADES:
        raise ValueError("escalade refusee : %r (preuve attendue : %s)" % (escalade, "|".join(ESCALADES)))
    if effort in EFFORTS_HAUTS and escalade is None:
        raise ValueError("effort %r refuse sans escalade verifiee (%s)" % (effort, "|".join(ESCALADES)))
    modele_initial, effort_table = TABLE[surface][t]
    candidats = [(modele_initial, effort_table)] + list(REPLIS.get(surface, {}).get(t, ()))

    modele = None
    effort_retenu = None
    dernier_motif = None

    import forge_task_executor
    if mode == "orchestrator" and surface == "agy":
        for orch_modele in ORCHESTRATEURS_AGY:
            motif_orch = forge_task_executor.surface_est_indisponible(orch_modele, maintenant)
            if not motif_orch:
                motif_orch = forge_task_executor._modele_hors_quota(FOURNISSEUR[surface], orch_modele, census,
                                                                    maintenant=maintenant)
            if not motif_orch:
                drap = DRAPEAUX_LUS[surface]
                inconnu = None
                if drap["drapeau"] is None:
                    inconnu = "UNKNOWN : drapeau d'effort absent/non lu pour %s (%s)" % (surface, drap["commande_aide"])
                    _LOG.warning(inconnu)
                return {"surface": surface, "taille": t, "modele": orch_modele, "effort": None,
                        "drapeau_effort": drap["drapeau"], "inconnu": inconnu}
            _LOG.warning("orchestrateur %s indisponible (%s) -> orchestrateur suivant", orch_modele, motif_orch)
        _LOG.warning("orchestrateurs %s tous indisponibles -> repli sur la table", "/".join(ORCHESTRATEURS_AGY))
    for cand_modele, cand_effort in candidats:
        if cand_modele:
            if "argon" in cand_modele.lower():
                continue
            motif = forge_task_executor.surface_est_indisponible(cand_modele, maintenant)
            if not motif:
                motif = forge_task_executor._modele_hors_quota(FOURNISSEUR[surface], cand_modele, census, maintenant=maintenant)
            if motif:
                dernier_motif = motif
                continue
        modele = cand_modele
        effort_retenu = cand_effort
        break

    if modele is None and dernier_motif:
        raise ModeleHorsQuota(dernier_motif)
    if effort_retenu is None:
        effort_retenu = effort_table

    drap = DRAPEAUX_LUS[surface]
    inconnu = None
    if drap["drapeau"] is None:
        if escalade is not None:
            raise ValueError("escalade impossible sur %s : drapeau d'effort UNKNOWN" % surface)
        inconnu = "UNKNOWN : drapeau d'effort absent/non lu pour %s (%s)" % (surface, drap["commande_aide"])
        _LOG.warning(inconnu)
        retenu = None
    elif escalade is not None:
        retenu = EFFORT_ESCALADE if EFFORT_ESCALADE in drap["niveaux_aide"] else effort_retenu
    else:
        retenu = effort if effort is not None else effort_retenu
        if retenu is not None and retenu not in drap["niveaux_aide"]:
            raise ValueError("effort %r absent de l'aide de %s" % (retenu, surface))
    retenu, motif_borne = borner_effort(surface, modele, retenu)
    if motif_borne:
        _LOG.info(motif_borne)
    res = {"surface": surface, "taille": t, "modele": modele, "effort": retenu,
           "drapeau_effort": drap["drapeau"], "inconnu": inconnu}
    if motif_borne:
        res["motif_borne"] = motif_borne
    return res

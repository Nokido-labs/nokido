"""Etat VIVANT des organes pour l'onglet Organisme de /forge/network (owner 23/11).

Lit la reponse de `/supervisor/status` (deja servie par le superviseur, lue par le hub via `_sup_call`)
et n'en garde que des SCALAIRES : nom, etat, intention, essentiel, redemarrages, pouls, alerte.
Jamais de pid, de ligne de commande, de port, de chemin ni de compte systeme (meme patron que
`network_mood` : la page est publique sur :8766).

UNKNOWN != NO : un superviseur muet ou une reponse sans `services` rend `lisible: False` avec son motif,
et un etat que l'on ne reconnait pas est rendu ILLISIBLE -- jamais « eteint », jamais « sain ».
"""
from __future__ import annotations

# Organe : proprioception (lecture de l'etat des organes pour l'interface). Pourquoi un module : la page publique
# :8766 ne doit recevoir que des SCALAIRES ; ni forge_supervisor_ctl (CLI) ni le registre n'offraient ce filtre.
__FORGE_COLOR__ = "Observabilite/Trace"

ILLISIBLE = "ILLISIBLE"
#: Etats emis par proxy_deno/core/supervisor.ts (status = "...").
ETATS_CONNUS = frozenset({"running", "sleeping", "stopped", "starting", "restarting",
                          "degraded", "quarantine", "disabled",
                          # 18/12 : ressource explicitement absente, bloque jusqu'a rearmement explicite
                          "blocked"})
#: Etats qui sont une alerte meme pour un organe non essentiel.
# 18/12 (revue owner) : `blocked` (ressource absente) ne remplit pas sa fonction : alerte, et KO s'il est essentiel.
ETATS_ALERTE = frozenset({"degraded", "quarantine", "blocked"})
#: Etats ou un organe ESSENTIEL ne remplit pas sa fonction.
ETATS_ESSENTIEL_KO = frozenset({"stopped", "degraded", "quarantine", "restarting", "starting", "blocked"})


def _texte(v, borne: int = 160):
    return None if v is None else str(v)[:borne]


def _organe(nom: str, s: dict) -> dict:
    brut = s.get("status")
    etat = brut if brut in ETATS_CONNUS else ILLISIBLE
    essentiel = bool(s.get("essential"))
    hb = s.get("heartbeat")
    pouls = _texte(hb.get("health"), 32) if isinstance(hb, dict) else None
    motifs = []
    if etat == ILLISIBLE:
        motifs.append("etat illisible (%s)" % _texte(brut, 32))
    if etat in ETATS_ALERTE:
        motifs.append(etat)
    if essentiel and etat in ETATS_ESSENTIEL_KO:
        motifs.append("essentiel %s" % etat)
    if pouls and pouls not in ("ok", "healthy", "never_read"):
        motifs.append("pouls %s" % pouls)
    try:
        redem = int(s.get("restarts") or 0)
    except (TypeError, ValueError):
        redem = None
    return {
        "nom": _texte(nom, 64),
        "etat": etat,
        "intention": _texte(s.get("intention")),
        "essentiel": essentiel,
        "redemarrages": redem,
        "pouls": pouls,
        "alerte": "; ".join(motifs) or None,
    }


def lire_organes(reponse) -> dict:
    """`reponse` = retour de `_sup_call("GET", "/supervisor/status")` : {ok, status, data|error}."""
    if not isinstance(reponse, dict):
        return {"lisible": False, "motif": "aucune reponse du superviseur", "organes": [], "compte": {}}
    if not reponse.get("ok"):
        return {"lisible": False, "motif": _texte(reponse.get("error") or "HTTP %s" % reponse.get("status")),
                "organes": [], "compte": {}}
    data = reponse.get("data")
    services = data.get("services") if isinstance(data, dict) else None
    if not isinstance(services, dict):
        return {"lisible": False, "motif": "reponse du superviseur sans 'services'", "organes": [], "compte": {}}
    organes = [_organe(n, s if isinstance(s, dict) else {}) for n, s in sorted(services.items())]
    compte: dict = {}
    for o in organes:
        compte[o["etat"]] = compte.get(o["etat"], 0) + 1
    return {"lisible": True, "motif": None, "organes": organes, "compte": compte,
            "alertes": sum(1 for o in organes if o["alerte"])}

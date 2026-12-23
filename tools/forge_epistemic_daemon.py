"""forge_epistemic_daemon.py — la SOIF DE CONNAISSANCE, cablee sur les vraies requetes.

Boucle metacognitive demandee par l'owner : Nokido detecte ses LACUNES -> emet un
ressenti (M2M) -> veille approfondie -> integration. Les briques existaient, mortes :
  * forge_epistemic_veille : gap -> ressenti (critical_event + CORTISOL_EPISTEMIC) +
    veille_on_gap (research_agent). Ecrit, jamais appele.
  * forge_veille_digest : integration biblio -> suggestions (repare le 24-07).
  * query_log : trace des recherches RAG reelles.
Ce daemon est le DECLENCHEUR manquant : il lit les requetes reellement posees au RAG,
mesure leur couverture, et sur un gap CERTAIN emet le ressenti + propose au blackboard.

DETECTION FIABLE, PAS un capteur menteur. Le score de pertinence (rerank) chevauche
dans la zone grise : `coverage_dense` rend gap=True SEULEMENT sous un plancher calibre,
gap=None (abstention) au milieu. Mesure 25-07 : zero faux positif sur le jeu calibre.
On ne veille que sur la CERTITUDE — rater un gap (soif muette) coute moins qu'une
veille sur du bruit.

La veille effective (research_agent, lourde) est DESARMEE par defaut
(LAFORGE_EPISTEMIC_AUTO_VEILLE=1 pour armer), avec un cap strict par cycle : par
defaut le daemon DETECTE + RESSENT + PROPOSE, l'execution reste une decision.
"""
from __future__ import annotations

__FORGE_COLOR__ = "cognition/reasoning epistemique, soif de connaissance (think)"  # declare le 2026-09-06 (audit : REGULE sans organe)

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nokido_agent.app.forge_db_path import db_path  # noqa: E402
from nokido_agent.app import forge_epistemic_veille as ev  # noqa: E402

HEARTBEAT = ROOT / "sandbox" / "epistemic_daemon.heartbeat"
AUTO_VEILLE = os.environ.get("LAFORGE_EPISTEMIC_AUTO_VEILLE", "0") == "1"
MAX_VEILLES_CYCLE = int(os.environ.get("LAFORGE_EPISTEMIC_MAX_VEILLE", "1"))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS epistemic_seen (
    query_hash TEXT PRIMARY KEY,
    query_text TEXT,
    verdict TEXT,
    score REAL,
    seen_at REAL
);
"""


# Un compteur qui AVANCE dans le libelle est de l'ETAT (« depuis combien de
# temps »), jamais du SUJET (« de quoi »). Le laisser dans la cle de memoire
# donne un hash NEUF a chaque cycle : l'organe re-pose eternellement la meme
# question sans jamais se souvenir de l'avoir posee.
# MESURE 2026-07-27 (diagnostic AGY, verifie en base) : la question
# « Workers daemon morts heartbeat stale : ['rss_watcher'] (chronique depuis N
# cycles) » figure ~10 fois dans epistemic_seen sous DIX hash differents, toutes
# en indetermine_abstention — dense + rerank rejoues a chaque cycle pour rien.
# Le texte STOCKE garde son compteur (il informe) ; seule la CLE l'ignore.
_VOLATILE = re.compile(r"depuis\s+\d+\s+cycles?", re.I)

# Refractaire par SUJET d'intention (48 h). Borne basse proposee par AGY le
# 27-07 et retenue : un sujet traite se tait le temps qu'une veille ou un
# travail humain puisse le combler, puis redevient exigible s'il est encore le
# moins couvert. Trop court = harcelement ; definitif = amnesie.
_INTENTION_TTL_S = float(os.environ.get("LAFORGE_EPISTEMIC_INTENTION_TTL_S", 48 * 3600))

# ── EXAMEN EXTEROCEPTIF A LA DEMANDE (owner 2026-09-30) ─────────────────────────
# Mesure du jour : 22/22 cycles BLOQUE_PAR_DEPENDANCE, en ALTERNANCE reranker / dense.
# L'examen a besoin de l'embedder (:8099) ET du reranker (:8100) dans le MEME cycle ;
# la soif ne reclamait que le reranker (rien pour le dense), le keeper allumait UN
# pilier puis l'eteignait « INUTILE » 15 min plus tard (TTL de l'intention = intervalle
# de la soif), pendant que le cycle suivant reclamait l'autre : 1,4 a 3,2 Go reveilles
# toutes les 15 min pour ZERO examen.
# Decision owner : l'examen (~4,6 Go de piliers) ne part plus a heure fixe. Il part sur
# un SEUIL de besoin, a la MAIN (--examiner), ou au plus tard apres EXAMEN_MAX_AGE_S ;
# il reclame ses piliers ENSEMBLE et attend (borne) qu'ils repondent. Sous pression RAM
# le keeper ne les demarre pas : l'examen est DIFFERE, rien n'a ete allume, donc rien
# que l'autoregulation doive couper. L'interoception (soin) ne coute rien : elle garde
# son rythme.
SEUIL_EXAMEN = int(os.environ.get("LAFORGE_EPISTEMIC_SEUIL_EXAMEN", "10"))
EXAMEN_MAX_AGE_S = float(os.environ.get("LAFORGE_EPISTEMIC_EXAMEN_MAX_AGE_S", 24 * 3600))
ATTENTE_PILIERS_S = float(os.environ.get("LAFORGE_EPISTEMIC_ATTENTE_PILIERS_S", "180"))
DEMANDE_TTL_S = 6 * 3600
_PILIERS_EXAMEN = (("embed.wanted", "http://127.0.0.1:8099/health"),
                   ("rerank.wanted", "http://127.0.0.1:8100/health"),
                   (None, "http://127.0.0.1:6333/readyz"))   # Qdrant : service permanent


def _norm(q: str) -> str:
    return _VOLATILE.sub("depuis N cycles", " ".join((q or "").lower().split()))[:200]


def _beat(msg: str) -> None:
    # CHEMIN CANONIQUE UNIQUE (`forge_heartbeat.beat_daemon`). L'ecriture maison
    # n'inscrivait aucun `pid` : le pouls attestait d'une vie sans dire QUI la porte,
    # donc aucune autorite ne pouvait lui etre attribuee. `beat_daemon` ne leve
    # jamais et constate l'emission au passage.
    from nokido_agent.app.forge_heartbeat import beat_daemon

    beat_daemon("epistemic_daemon", note=msg)


def _propose_gap(query: str, cov: dict, motif: str = "gap_certain") -> dict:
    """Emet le ressenti (feel_gap), OUVRE la lacune (lot B) et propose le gap au blackboard (M2M).

    Le ressenti recoit la mesure DEJA faite (`cov`) : la re-sonder avec un autre instrument
    donnait deux verites sur la meme question. Rend l'issue de l'ouverture de la lacune."""
    try:
        # La mesure DEJA faite par coverage_dense : un seul instrument juge (2026-10-01).
        # Sans `cov`, feel_gap rejugeait avec coverage_score (preflight), dont la panne
        # valait lacune -- cortisol et evenement critique sur une source muette.
        ev.feel_gap(domain="reference", query=query, cov=cov)  # critical_event + CORTISOL_EPISTEMIC
    except Exception:  # noqa: BLE001 - le ressenti ne doit pas tuer le daemon
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_epistemic_daemon.py', 119, exc_info=True)
    try:
        # feel_gap vient de ressentir : pas de second evenement ni de seconde emission (18/11, B1c).
        lacune = ev.ouvrir_lacune(query, cov, motif=motif, ressentir=False)
    except Exception as e:  # noqa: BLE001 - registre illisible : on le DIT, on n'ecrase rien
        lacune = {"ok": False, "refus": "registre des lacunes illisible (%s)" % type(e).__name__}
        _journal("lacune NON ouverte : %s" % lacune["refus"])
    try:
        sys.path.insert(0, str(ROOT))
        import asyncio

        from nokido_agent.app.forge_swarm_blackboard import apply_fact

        # `forge_blackboard` n'a JAMAIS existe (le reel est forge_swarm_blackboard) et
        # l'ImportError tombait dans un except muet : AUCUN gap n'a jamais atteint le
        # tableau noir. Sa fonction est ASYNC, son parametre est `zone`, et son ACL est
        # par RING -- la zone discovered_facts exige ring<=2 alors que le defaut est 4,
        # donc sans ce ring l'ecriture repart en {"error": "ACL..."} sans rien lever.
        h = hashlib.md5(query.encode()).hexdigest()[:12]
        _r = asyncio.run(apply_fact(
            "discovered_facts",
            f"GAP de connaissance mesure (rerank {cov.get('score')}) sur: {query[:150]}",
            category="knowledge_gap", trust=0.7,
            key=f"gap_{h}",
            source="epistemic_daemon", ring=2))
        if not _r.get("ok"):
            print(f"[epistemic] gap NON propose au blackboard : {_r}", flush=True)
    except Exception as e:  # noqa: BLE001 - ne tue pas le daemon, mais NE SE TAIT PAS
        print(f"[epistemic] blackboard indisponible ({type(e).__name__}: {e})", flush=True)
    return lacune


# ── PLAFOND ALGEDONIQUE PAR FENETRE (lot B, 2026-10-02) ──────────────────────────
# L'escalade sur TRANSITION (lot A, self_care_state.json) dit QUAND une douleur merite le
# canal rapide. Elle ne borne pas COMBIEN de douleurs distinctes peuvent le prendre : dix
# plaies differentes qui s'ouvrent dans l'heure font dix escalades, et l'owner recoit la meme
# fatigue d'alerte par un autre chemin. On COMPTE donc les N derniers tirs (jamais une moyenne
# depuis toujours : un historique ancien ne doit ni diluer ni bloquer le present) ; si les N
# sont tous dans la fenetre, le tir suivant passe par la VOIE LENTE, et le dit.
PLAFOND_TIRS = int(os.environ.get("LAFORGE_SOIF_PLAFOND_TIRS", "3"))
FENETRE_TIRS_S = float(os.environ.get("LAFORGE_SOIF_FENETRE_TIRS_S", 6 * 3600))
TIRS_ALGEDONIQUES = ROOT / "sandbox" / "algedonique_tirs.json"


def _tir_algedonique_autorise(sig: str, sev: str, maintenant: float | None = None) -> tuple:
    """(autorise, detail). Ne garde que les N derniers tirs ; plafond si les N sont dans la fenetre.

    Registre illisible -> REFUS du canal rapide (la douleur prend la voie lente, rien n'est
    perdu) : sans historique, on ne sait pas si l'on harcele."""
    import json as _json

    t = time.time() if maintenant is None else float(maintenant)
    try:
        etat = _json.loads(TIRS_ALGEDONIQUES.read_text(encoding="utf-8"))
        tirs = list(etat.get("tirs") or [])
    except FileNotFoundError:
        tirs = []
    except Exception as e:  # noqa: BLE001 - registre illisible : refus DIT
        return False, {"motif": "registre des tirs illisible (%s)" % type(e).__name__}
    recents = [x for x in tirs[-PLAFOND_TIRS:] if t - float(x.get("ts", 0)) < FENETRE_TIRS_S]
    if PLAFOND_TIRS <= 0 or len(recents) >= PLAFOND_TIRS:
        return False, {"motif": "plafond algedonique : %d tir(s) sur les %d derniers en %.0f h"
                       % (len(recents), PLAFOND_TIRS, FENETRE_TIRS_S / 3600),
                       "tirs_recents": len(recents)}
    tirs = (tirs + [{"ts": t, "sig": sig, "sev": sev}])[-PLAFOND_TIRS:]
    try:
        TIRS_ALGEDONIQUES.parent.mkdir(parents=True, exist_ok=True)
        tmp = TIRS_ALGEDONIQUES.with_suffix(".json.tmp")
        tmp.write_text(_json.dumps({"tirs": tirs}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, TIRS_ALGEDONIQUES)
    except OSError as e:
        # Un tir qu'on ne peut pas compter ne part pas : sinon le plafond ne plafonne rien.
        return False, {"motif": "tir non enregistrable (%s)" % type(e).__name__}
    return True, {"tirs_recents": len(recents) + 1}


# ── Afférence INTÉROCEPTIVE ──────────────────────────────────────────────────
# La soif ne lisait QUE `query_log` : ce qu'on a DEMANDÉ au RAG. Afférence
# purement extéroceptive, donc muette dès que personne ne demande rien. Mesuré le
# 2026-07-26 : 147 requêtes au total, toutes déjà dans `epistemic_seen`, et un
# heartbeat « examinees 0, gaps 0, veilles 0 » à chaque cycle. L'organe n'était
# pas mort, il était À SEC.
#
# En physiologie, l'allocation de réparation ne suit pas ce qu'on a regardé : elle
# suit ce qui FAIT MAL — l'inflammation se localise sur la lésion. Il manquait donc
# l'intéroception : les signaux de détresse que le corps publie déjà et que
# personne ne consommait (`health_diagnostic.json`, 5 lacunes, score 50).
#
# On reste sous la MÊME discipline de certitude : ces questions passent par
# `coverage_dense`, qui s'abstient dans la zone grise. Et on ne convertit qu'un
# sous-ensemble : une lacune n'est une question que si elle porte sur un MÉCANISME
# apprenable. « 1067 hash dupliqués » est un arriéré, pas une ignorance ;
# « effecteur en échec » ou « heartbeat mort » en est une.
# DEUX VOIES DISTINCTES, demandé par l'owner — et la distinction est clinique.
#
#   SOIN (self-care)  : il manque une ACTION. Un worker mort, un service DOWN, une
#                       saturation. On ne lit pas un article sur un `rss_watcher`
#                       mort, on le relance. Analogue : inflammation -> réparation.
#   SOIF (épistémique) : il manque un SAVOIR. Comment tel organe doit être régulé,
#                       pourquoi tel effecteur échoue. Analogue : exploration.
#
# Discriminateur : une plaie unique relève du SOIN ; une plaie qui ne guérit PAS
# malgré le traitement cesse d'être un problème de soin et devient un problème de
# DIAGNOSTIC. Un défaut est donc promu en question de connaissance quand il
# PERSISTE — aigu vers soin, chronique vers soif. Mesuré le 2026-07-26 : 4 593
# tentatives d'unload identiques échouées faute d'avoir compris qu'un compte ne
# peut pas terminer le process d'un autre. C'était une ignorance déguisée en panne.
_CARE_MARKERS = ("heartbeat", "stale", "mort", "DOWN", "échec", "echec", "satur", "RAM",
                 # 2026-09-25 : les examens des autres organes (forge_health_diagnostic._lignes_examens).
                 # Sans ces mots, une regression de capacite restait dans un rapport que personne ne lit.
                 "PÉRIMÉ", "REGRESSION", "ERREUR_OUTIL")
_KNOW_MARKERS = ("zone_morte", "régulation", "regulation", "effecteur",
                 "autorégulation", "autoregulation")
_CHRONIC_AFTER = 3  # cycles de persistance avant promotion soin -> soif

# GRADATION NOCICEPTIVE. Le rapport de santé marquait DÉJÀ la gravité — ❌ critique,
# ⚠ alerte, ~ mineur — et personne ne la lisait : un `rss_watcher` mort et une RAM
# saturée partaient avec la même priorité et la même trust=0.7.
# Or un nocicepteur qui ne gradue pas ne protège rien. La douleur EST une échelle :
# c'est ce qui fait qu'on retire la main du feu avant de soigner une écharde.
# Vocabulaire aligné sur `forge_viable_system.algedonic_to_police`, qui escalade vers
# S5 sur "high" et "critical" — inventer un mot ici rendrait l'escalade muette.
_SEV_BY_MARK = {"❌": "critical", "⚠": "medium", "~": "low"}
_SEV_ORDER = ("low", "medium", "high", "critical")


# LA CHRONICITE N'EST PAS UNE AGGRAVATION (2026-10-01). `_sev_bump` montait d'un cran tout
# defaut present depuis _CHRONIC_AFTER cycles : un « ⚠ » banal devenait une douleur HIGH au
# bout de 45 min, et le restait -- deux « DOULEUR high » a chaque cycle, escaladees a l'owner
# toutes les 15 min (fatigue d'alerte). Ce qui dure signale surtout une ABSENCE DE TRAITEMENT,
# pas un mal qui s'etend : la severite vient desormais du MARQUEUR du defaut (❌ ⚠ ~), qui
# monte quand le defaut lui-meme s'aggrave. La duree reste comptee (`cycles`) et continue de
# promouvoir le defaut en question de SOIF. Revue claude.ai (mission_rsi_soif), verifiee.
_ETAT_SOIN = Path(__file__).resolve().parent.parent / "sandbox" / "self_care_state.json"


def _lire_etat_soin() -> dict:
    """{sig: {"n": cycles, "sev_emise": severite deja escaladee | None}} ; l'ancien format
    {sig: n} se lit encore (aucune escalade connue). Illisible -> {} (rien d'escalade connu)."""
    try:
        brut = json.loads(_ETAT_SOIN.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}
    if not isinstance(brut, dict):
        return {}
    etat = {}
    for sig, v in brut.items():
        if isinstance(v, dict):
            etat[sig] = {"n": int(v.get("n", 0) or 0), "sev_emise": v.get("sev_emise")}
        else:
            try:
                etat[sig] = {"n": int(v or 0), "sev_emise": None}
            except (TypeError, ValueError):
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_epistemic_daemon.py', 271, exc_info=True)
                continue
    return etat


def _noter_emission(sig: str, sev: str) -> None:
    """Retient qu'une douleur a ete escaladee a `sev` : elle ne le sera plus tant qu'elle ne
    s'aggrave pas (periode refractaire). Une lesion guerie sort de l'etat et, si elle revient,
    s'ouvre a nouveau -- c'est une nouvelle douleur, elle s'escalade."""
    etat = _lire_etat_soin()
    entree = etat.setdefault(sig, {"n": 0, "sev_emise": None})
    entree["sev_emise"] = sev
    try:
        _ETAT_SOIN.write_text(json.dumps(etat, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        print(f"[epistemic] escalade NON retenue ({type(e).__name__}) : elle sera redite", flush=True)


def _interoceptive_split(limit: int = 8, ecrire: bool = True) -> dict:
    """Sépare SOIN (défaut à réparer) et SOIF (mécanisme à comprendre).

    Rend {"soif": [questions], "soin": [défauts]}, jamais d'exception : une
    afférence qui casse son organe est pire qu'une afférence absente.

    Les compteurs de persistance vivent dans `sandbox/self_care_state.json`. Un
    défaut ABSENT du cycle courant voit son compteur effacé : une lésion guérie se
    remet à zéro, sinon un incident ancien resterait « chronique » à vie et
    déclencherait une veille sur un problème résolu.
    """
    import hashlib as _h
    import json as _json
    import re as _re
    from pathlib import Path as _P

    base = _P(__file__).resolve().parent.parent / "sandbox"
    try:
        d = _json.loads((base / "health_diagnostic.json").read_text(
            encoding="utf-8", errors="replace"))
    except Exception:  # noqa: BLE001
        return {"soif": [], "soin": []}
    counters = _lire_etat_soin()

    soif, soin, live = [], [], {}
    for g in (d.get("gaps") or []):
        g = str(g)
        clean = _re.sub(r"\s+", " ", _re.sub(r"[^\w\s:'\-\.\[\]]", " ", g)).strip()
        if len(clean) <= 8:
            continue
        sig = _h.sha256(clean.encode()).hexdigest()[:12]
        prec = counters.get(sig) or {"n": 0, "sev_emise": None}
        n = prec["n"] + 1
        live[sig] = {"n": n, "sev_emise": prec["sev_emise"]}
        is_know = any(m in g for m in _KNOW_MARKERS)
        is_care = any(m in g for m in _CARE_MARKERS)
        if is_know or (is_care and n >= _CHRONIC_AFTER):
            why = "mécanisme" if is_know else f"chronique depuis {n} cycles"
            soif.append("regulation Nokido — %s (%s)" % (clean[:170], why))
        # Le SOIN continue PENDANT le diagnostic : une plaie chronique reste une
        # plaie. Promouvoir un défaut en question de connaissance n'annule pas le
        # besoin de le réparer — les deux voies sont simultanées, pas exclusives.
        # (Première écriture de ce bloc : un `elif` faisait disparaître le soin dès
        # la promotion, c'est-à-dire au moment précis où le patient va le plus mal.)
        if is_care:
            sev = "low"
            for _mark, _s in _SEV_BY_MARK.items():
                if _mark in g:
                    sev = _s
                    break
            soin.append({"fault": clean[:180], "cycles": n, "sig": sig, "severity": sev,
                         "sev_emise": prec["sev_emise"]})
    try:
        if ecrire:   # `ecrire=False` : lecture a blanc (--enquete-a-blanc), les compteurs n'avancent pas
            (base / "self_care_state.json").write_text(
                _json.dumps(live, ensure_ascii=False), encoding="utf-8")
    except OSError:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_epistemic_daemon.py', 345, exc_info=True)
    # LE PLUS GRAVE D'ABORD. Sans ce tri, l'ordre de traitement était celui du
    # rapport, c'est-à-dire arbitraire : une blessure sérieuse pouvait attendre
    # derrière une petite gêne.
    soin.sort(key=lambda x: (-_SEV_ORDER.index(x["severity"]), -x["cycles"]))
    return {"soif": soif[:limit], "soin": soin[:limit]}


def _propose_care(item: dict) -> None:
    """Route un défaut vers le SOIN, à une intensité PROPORTIONNELLE à sa gravité.

    - high / critical -> canal ALGÉDONIQUE (`forge_critical_events.persist`, que la
      coagulation consomme), à l'OUVERTURE et quand la douleur S'AGGRAVE seulement.
      En VSM le signal algédonique SAUTE les niveaux — exactement comme une douleur
      vive court-circuite la délibération : on retire la main avant d'analyser. Et
      AUSSI la voie lente ci-dessous, pour que le soin la voie.
    - medium / low -> proposition au tableau noir, voie lente et délibérative,
      chemin éprouvé de `_propose_gap` (zone discovered_facts, ring=2 obligatoire)
      avec `category="self_care"` pour ne pas se confondre avec une lacune de
      connaissance dans le flux.

    On n'émet PAS de nouvelle hormone : le vocabulaire endocrinien en place n'a pas
    de terme pour « blessure », et en inventer un le rendrait illisible par les
    récepteurs existants. La douleur passe par le canal qui a déjà des lecteurs.

    Dans tous les cas on PROPOSE : l'exécution du remède reste à l'organe de
    remédiation.
    """
    sev = item.get("severity", "low")
    deja = item.get("sev_emise")
    # ESCALADE SUR TRANSITION SEULEMENT (2026-10-01), patron de `_transition_blocage` :
    # a l'OUVERTURE d'une douleur grave, puis quand elle S'AGGRAVE -- jamais parce qu'elle
    # dure. Avant : `persist` a chaque cycle (une ligne neuve sans cle), la coagulation
    # escaladait, prevenait l'owner, marquait traite, et le cycle suivant recreait
    # l'evenement : la meme alerte toutes les 15 min.
    # `algedonic_to_police` n'est plus appele ici : fonction PURE dont le retour
    # (« reevaluer_perimetre_police ») etait imprime comme une action que rien n'executait.
    nouvelle = deja not in _SEV_ORDER or _SEV_ORDER.index(sev) > _SEV_ORDER.index(deja)
    # PLAFOND PAR FENETRE (lot B, claude.ai, 2026-10-02), PAR-DESSUS la transition : meme une
    # douleur qui s'ouvre ou s'aggrave ne prend la voie rapide que si le registre des N derniers
    # tirs le permet ; au-dela, voie lente avec le motif (registre illisible -> voie lente, dit).
    rapide, plafond = False, {}
    if sev in ("high", "critical") and nouvelle:
        rapide, plafond = _tir_algedonique_autorise(item.get("sig", ""), sev)
        if not rapide:
            _journal("DOULEUR %s sur voie lente -- %s : %s" % (sev, plafond.get("motif"),
                                                               item.get("fault", "")[:80]))
    if rapide:
        try:
            sys.path.insert(0, str(ROOT))
            from nokido_agent.app.forge_critical_events import persist

            transition = f"{deja or 'ouverture'} -> {sev}"
            rid = persist("self_care", sev, {"fault": item["fault"],
                                             "cycles": item["cycles"],
                                             "sig": item["sig"],
                                             "transition": transition,
                                             "source": "epistemic_daemon"})
            _noter_emission(item["sig"], sev)
            print(f"[epistemic] DOULEUR {sev} escaladee id={rid} ({transition}, sig {item['sig']})",
                  flush=True)
        except Exception as e:  # noqa: BLE001 - la voie lente ci-dessous porte quand meme le soin
            print(f"[epistemic] canal algedonique indisponible "
                  f"({type(e).__name__}: {e}) -> voie lente seule", flush=True)
    # VOIE LENTE TOUJOURS, graves comprises (2026-10-01). Le `return` apres l'escalade faisait
    # SAUTER le tableau noir aux douleurs high/critical ; or le seul consommateur du soin
    # (pat_self_improvement) lit discovered_facts/self_care : il ne voyait que les douleurs
    # legeres. Le fait est cle par `self_care_{sig}` : une douleur qui dure le met a jour,
    # elle ne le multiplie pas.
    try:
        sys.path.insert(0, str(ROOT))
        import asyncio

        from nokido_agent.app.forge_swarm_blackboard import apply_fact

        _r = asyncio.run(apply_fact(
            "discovered_facts",
            f"SOIN requis [{sev}] (persistant {item['cycles']} cycle(s))"
            + (f" [{plafond['motif']}]" if plafond.get("motif") else "")
            + f" : {item['fault']}",
            category="self_care", trust=0.6 if sev == "low" else 0.75,
            key=f"self_care_{item['sig']}",
            source="epistemic_daemon", ring=2))
        if not _r.get("ok"):
            print(f"[epistemic] soin NON propose au blackboard : {_r}", flush=True)
    except Exception as e:  # noqa: BLE001 - ne tue pas le daemon, mais NE SE TAIT PAS
        print(f"[epistemic] blackboard indisponible ({type(e).__name__}: {e})", flush=True)


def _intentional_split(limit: int = 6) -> list:
    """Ce que Nokido VEUT FAIRE — la source la plus pertinente, et la derniere branchee.

    LECON MESUREE (25-07) : un score de couverture bas mesure la DISTANCE au
    savoir, PAS la pertinence. Chiffres : « flash attention 3 », vrai manque
    utile, scorait -9.05 contre des ancres de domaine, PLUS BAS que « alpagas »
    a -8.8. Le detecteur seul ne distingue donc pas « je devrais apprendre ca »
    de « ca ne me concerne pas ». La pertinence vient de l'INTENTION.

    D'ou cette troisieme source, a cote de l'exteroception (query_log, ce qu'on
    nous demande) et de l'interoception (nos propres douleurs) : ce que le corps
    VISE, lu dans le SSoT roadmap — jalon suivant, blocages, priorites.

    Elle a une propriete que les deux autres n'ont pas : ses questions sont
    ON-DOMAINE PAR CONSTRUCTION. Une couverture basse y designe donc un manque
    REEL et actionnable, sans avoir besoin du filtre hors-variete (seuil ~0.76
    mesure le 25-07) qui reste, lui, necessaire pour le query_log arbitraire.

    Ne leve jamais : sans SSoT lisible, l'organe garde ses deux autres sources.
    """
    out: list = []
    try:
        import json as _j

        d = _j.loads((ROOT / "docs" / "roadmap_state.json").read_text(encoding="utf-8"))
        cibles = []
        if d.get("next_milestone"):
            cibles.append(("vise", d["next_milestone"]))
        for b in (d.get("blockers") or [])[:3]:
            cibles.append(("bute sur", b))
        for niveau in ("P0", "P1", "P2"):
            for it in ((d.get("roadmap") or {}).get(niveau) or [])[:2]:
                cibles.append((niveau, it))
        for tag, txt in cibles:
            t = " ".join(str(txt).split())
            if not t or t.startswith("…"):
                continue  # ligne de plafond d'affichage, pas un objectif
            out.append(f"Nokido {tag} : {t[:160]}")
    except Exception:  # noqa: BLE001
        return []
    return out[:limit]


_MODULE_CITE = re.compile(r"\b((?:forge|nokido)_[a-z0-9_]+)\b", re.I)
# Seules demandes EXPLICITES de savoir exterieur qui justifient une veille web sur une intention.
_EXTERNE_EXPLICITE = ("etat de l'art", "état de l'art", "veille sur", "litterature", "littérature",
                      "specification", "spécification", "rfc ", "http://", "https://")


def _manque_interne(q: str) -> list:
    """Preuves qu'un objectif d'INTENTION est un manque INTERNE (vide = veille web legitime).

    RECIDIVE du 2026-09-25 16:58 : le critere « cite un module » laissait passer mon propre fait P0
    (« la soif n est PAS morte, elle est BLOQUEE ») -- veille web, « REUSSIE, ingerees 10 » sur
    « epistemologie dependance ». Les intentions viennent de la ROADMAP de Nokido
    (_intentional_split) : du travail interne PAR CONSTRUCTION. Interne par defaut, donc ; externe
    seulement sur demande explicite de savoir exterieur. Dans le doute, s'abstenir : rater une veille
    se rattrape, une pollution du corpus vivant se paie a chaque recherche.
    """
    modules = _modules_du_depot_cites(q)
    if modules:
        return modules
    ql = " ".join((q or "").lower().split()) + " "
    if any(m in ql for m in _EXTERNE_EXPLICITE):
        return []
    return ["item de roadmap sans demande de savoir externe"]


def _modules_du_depot_cites(q: str) -> list:
    """Modules DU DEPOT que cite un objectif -- s'il en cite, le manque est INTERNE.

    MESURE 2026-09-25 (epreuve owner « comme un vrai medecin ») : le manque de rang 1 etait l'item
    NEXT de la roadmap, une autopsie de forge_acp_* / forge_a2a_*. Envoye en veille WEB, il a rendu
    « REUSSIE, ingerees 9 » -- et 35 chunks arXiv sur les mesons B et Navier-Stokes-« P1 » sont
    entres dans la base vivante. Le web ne documente pas le code de Nokido : ce manque-la se traite
    par enquete de code, et une veille n'y ajoute que du bruit. Seul un nom qui EXISTE sous app/ ou
    tools/ compte : citer un module imaginaire ne prouve rien.
    """
    vus: list = []
    for nom in _MODULE_CITE.findall(q or ""):
        nom = nom.lower()
        if nom in vus:
            continue
        for dossier in ("app", "tools"):
            try:
                if (ROOT / dossier / (nom + ".py")).is_file():
                    vus.append(nom)
                    break
            except OSError:  # muet-ok : dossier illisible = nom NON prouve interne, la veille reste possible
                continue
    return vus


def _demande_manuelle() -> Path:
    return ROOT / "sandbox" / "soif_examen.wanted"


def _marque_dernier_examen() -> Path:
    return ROOT / "sandbox" / "soif_dernier_examen"


# NUIT PRODUCTIVE (decision owner 2026-12-03, job_2be58ee02d75) : la nuit personne ne pose de
# question, besoin < SEUIL_EXAMEN, et l'echeance de 24 h tenait l'examen EN_ATTENTE jusqu'au
# lendemain soir. En phase de sommeil circadien (NREM1/NREM3/REM, 22 h-6 h), l'echeance raccourcit.
EXAMEN_MAX_AGE_NUIT_S = float(os.environ.get("LAFORGE_EPISTEMIC_EXAMEN_MAX_AGE_NUIT_S", 4 * 3600))
_PHASES_NUIT = ("NREM1", "NREM3", "REM")


def _phase_nuit(now=None):
    """True/False selon la phase circadienne ; None si ILLISIBLE (pas de fenetre nuit alors)."""
    try:
        try:
            from nokido_agent.app.forge_circadian import current_phase
        except ImportError:
            from forge_circadian import current_phase  # lance depuis tools/ : app/ au sys.path
        return str(getattr(current_phase(now), "value", current_phase(now))) in _PHASES_NUIT
    except Exception as e:  # noqa: BLE001 - phase illisible : DITE, et sans effet
        _journal(f"phase circadienne ILLISIBLE ({type(e).__name__}) -- pas de fenetre nuit")
        return None


def _rang_externe_suivant(notes, deja_vu, interne):
    """Premier (score, q, cov) de `notes` (triees, moins couverte d'abord) ni INTERNE ni refractaire.

    Repli de la nuit productive : quand le rang 1 ne part pas en veille (manque interne ou
    periode refractaire), le corps ne s'arrete plus la -- il prend le manque EXTERNE suivant."""
    for item in notes:
        q = item[1]
        if interne(q) or deja_vu(q):
            continue
        return item
    return None


def _decision_examen(besoin: int):
    """Motif de l'examen exteroceptif, ou None : on attend. Trois declencheurs.

    Une date ILLISIBLE ne declenche rien (on ne reveille pas 4,6 Go sur une mesure
    manquee) ; une marque ABSENTE declenche : aucun examen n'a jamais ete enregistre.
    La nuit (phase circadienne lisible), l'echeance est EXAMEN_MAX_AGE_NUIT_S."""
    now = time.time()
    try:
        if now - _demande_manuelle().stat().st_mtime < DEMANDE_TTL_S:
            return "demande manuelle"
    except FileNotFoundError:
        pass    # muet-ok : demande absente = aucune demande, c'est l'etat nominal
    except OSError as e:
        _journal(f"demande manuelle ILLISIBLE ({type(e).__name__}) -- ignoree")
    if besoin >= SEUIL_EXAMEN:
        return f"seuil : {besoin} question(s) en attente >= {SEUIL_EXAMEN}"
    try:
        age = now - _marque_dernier_examen().stat().st_mtime
    except FileNotFoundError:
        return "aucun examen enregistre"
    except OSError as e:
        _journal(f"date du dernier examen ILLISIBLE ({type(e).__name__}) -- pas d'examen sur echeance")
        return None
    if age >= EXAMEN_MAX_AGE_S:
        return f"echeance : dernier examen il y a {age / 3600:.0f} h"
    if age >= EXAMEN_MAX_AGE_NUIT_S and _phase_nuit() is True:
        return f"echeance nuit : dernier examen il y a {age / 3600:.0f} h"
    return None


def _reveiller_piliers(attente_s=None):
    """(prets, detail) : reclame les piliers de l'examen ENSEMBLE, puis attend (borne).

    Le keeper passe environ toutes les 30 s et ne demarre rien au-dessus de son seuil
    RAM : des piliers muets a l'echeance veulent dire DIFFERE par la regulation."""
    import urllib.request as _u

    attente_s = ATTENTE_PILIERS_S if attente_s is None else attente_s
    try:
        from nokido_agent.app.forge_embed_router import declare_wanted

        poses = {f: bool(declare_wanted(f, motif="soif epistemique : examen exteroceptif"))
                 for f, _ in _PILIERS_EXAMEN if f}
    except Exception as e:  # noqa: BLE001 - l'intention non posee se DIT dans le detail
        poses = {"intention": "NON POSEE (%s)" % type(e).__name__}

    def _repond(url: str) -> bool:
        try:
            import sys as _sys  # EXG-C17 : pilier Qdrant = cle lecture seule (seule source : forge_rag_store)

            _app = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
            if _app not in _sys.path:
                _sys.path.insert(0, _app)
            from forge_rag_store import requete_qdrant

            with _u.urlopen(requete_qdrant(url), timeout=3) as r:
                return r.status == 200
        except Exception:  # noqa: BLE001 - muet-ok : un pilier muet est l'objet meme de l'attente
            return False

    fin = time.time() + attente_s
    while True:
        muets = [u.split("/")[2] for _, u in _PILIERS_EXAMEN if not _repond(u)]
        if not muets:
            return True, f"piliers prets (intentions : {poses})"
        if time.time() >= fin:
            return False, (f"piliers muets apres {attente_s:.0f} s : {', '.join(muets)} "
                           f"(intentions : {poses})")
        _beat(f"examen : attente des piliers ({', '.join(muets)})")
        time.sleep(10)


# ── EFFECTEUR DE SOIF (debat tour 3, Q4 ; owner 15/10 : « desarme, 1 enquete a blanc ») ──────────
# Une douleur CHRONIQUE que le soin ne guerit pas est une question de DIAGNOSTIC. L'effecteur la
# confie a une ENQUETE en lecture seule (tache M2M a ANTIGRAVITY) qui rend un rapport et un verdict
# RESOLU | NON_RESOLU | INDECIDABLE. Il PROPOSE, n'applique jamais.
# Bornes : 1 enquete par 24 h ; par douleur, recul 24 -> 48 -> 96 h ; 3 enquetes sans guerison ->
# QUARANTAINE_EPISTEMIQUE 30 j. CLOTURE par le CAPTEUR seul : la douleur absente du diagnostic
# 2 cycles de suite. Un rapport « RESOLU » ne clot rien : declare n'est pas observe.
# DESARME par defaut (LAFORGE_EFFECTEUR_ENQUETE=1, geste owner) : desarme, il calcule ce qu'il
# AURAIT confie et le rend, sans rien deposer. Etat illisible : rien n'est depose, et c'est dit.
_EFFECTEUR_ETAT = ROOT / "sandbox" / "enquetes" / "effecteur_etat.json"
_WORKTREE_AGY = ROOT.parent / "nokido_worktrees" / "antigravity"
_ENQUETE_BUDGET_S = 24 * 3600        # au plus une enquete deposee par fenetre
_ENQUETE_RECUL_S = 24 * 3600         # recul par douleur : x1, x2, x4 apres chaque enquete
_ENQUETE_MAX = 3                     # enquetes sans guerison avant quarantaine
_QUARANTAINE_S = 30 * 86400
_CLOTURE_CYCLES = 2
_RAPPORT_DELAI_S = 24 * 3600
_VERDICTS = ("RESOLU", "NON_RESOLU", "INDECIDABLE")


def _drapeau_actif(nom: str) -> bool:
    """Interrupteur d'environnement, par la primitive du corps (app/forge_drapeau_env.actif) : defaut
    INACTIF (observation) ; une valeur non reconnue rend le defaut, jamais un « off » silencieux."""
    from nokido_agent.app.forge_drapeau_env import actif
    return actif(nom, False)


def _effecteur_arme() -> bool:
    return _drapeau_actif("LAFORGE_EFFECTEUR_ENQUETE")


def _lire_effecteur():
    """Etat de l'effecteur ; absent = neuf ; ILLISIBLE = None (on ne depose rien sur un etat inconnu)."""
    try:
        d = json.loads(_EFFECTEUR_ETAT.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"sigs": {}, "derniere_ts": 0.0}
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("sigs"), dict):
        return None
    return d


def _ecrire_effecteur(etat: dict) -> bool:
    try:
        _EFFECTEUR_ETAT.parent.mkdir(parents=True, exist_ok=True)
        tmp = _EFFECTEUR_ETAT.with_suffix(".tmp")
        tmp.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, _EFFECTEUR_ETAT)
        return True
    except OSError as e:
        print(f"[epistemic] etat de l'effecteur NON ecrit ({type(e).__name__})", flush=True)
        return False


def _presence_capteur():
    """Signatures de TOUS les defauts du dernier diagnostic (pas seulement les 8 soins rendus) ;
    None = capteur illisible : une absence illisible ne clot jamais une enquete."""
    try:
        brut = json.loads(_ETAT_SOIN.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None
    return set(brut) if isinstance(brut, dict) else None


def _verdict_du_rapport(chemin: Path):
    """Verdict ecrit par l'enquete (`VERDICT: X`), ou None si absent / non reconnu."""
    try:
        texte = chemin.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r"VERDICT\s*:\s*\**\s*(RESOLU|NON_RESOLU|INDECIDABLE)", texte)
    return m.group(1) if m else None


def description_enquete(item: dict, rapport_rel: str) -> str:
    return (
        "Enquete epistemique (effecteur de soif, LECTURE SEULE). Douleur CHRONIQUE du corps depuis "
        "%s cycles : « %s » (sig %s, severite %s). Le soin ne la guerit pas : c'est une question de "
        "DIAGNOSTIC.\n"
        "1. Lis avec l'outil `read` du hub, sur l'ARBRE PRINCIPAL : sandbox/health_diagnostic.json et le "
        "LOG de l'organe concerne (le log porte la dimension temps). Consulte `introspect` puis "
        "`tools/forge_symptom_index.py --ask` sur ce symptome avant toute hypothese.\n"
        "2. N'edite RIEN hors de ton rapport : aucun commit de code, aucune relance de service.\n"
        "3. Rapport %s dans ton worktree : cause probable avec preuves (file:line, extraits de log), ce "
        "qui CONTREDIRAIT cette cause, remede PROPOSE (jamais applique), ce que tu n'as pas pu voir, et "
        "une ligne `VERDICT: RESOLU|NON_RESOLU|INDECIDABLE` (RESOLU = cause etablie sur pieces et remede "
        "precis ; la cloture reste au capteur).\n"
        'Ligne finale exigee : {"intent":"OK_DONE","pointer_ref":"%s"}'
        % (item.get("cycles"), str(item.get("fault"))[:180], item.get("sig"), item.get("severity"),
           rapport_rel, rapport_rel))


# ── SOIF INTERNE -> ENQUETE DE CODE (owner 25/10, P1_soif_et_auto_amelioration_productives) ──────
# Une lacune d'INTENTION interne n'a pas de remede web : on depose UNE tache d'enquete de code a un
# executeur GRATUIT (OPENCODE_GLM), par la meme primitive que l'effecteur (_deposer_enquete).
# OBSERVER AVANT D'ENFORCER : sans LAFORGE_EPISTEMIC_ENQUETE_CODE=1, on journalise « SERAIT deposee ».
MAX_ENQUETES_CYCLE = 1
MAX_ENQUETES_JOUR = 3
_ENQUETE_CODE_ETAT = ROOT / "sandbox" / "enquetes" / "enquete_code_etat.json"


def _enquete_code_active() -> bool:
    return _drapeau_actif("LAFORGE_EPISTEMIC_ENQUETE_CODE")


def description_enquete_code(cle: str, q: str, internes) -> str:
    return (
        "Enquete de CODE (soif interne du daemon epistemique, LECTURE SEULE). Question : « %s ».\n"
        "Preuves du manque interne : %s.\n"
        # Jamais de chemin ici : l'anonymisation publique y insere un %NOM% qui casse ce format (23/12).
        "Utilise `introspect` puis `forge_deep_explore` ; n'interroge pas la base RAG (embeddings.db).\n"
        # « SEUL fichier », jamais « ne modifie aucun code » : cette tournure exemptait le juge RIEN_PRODUIT
        # (2 faux OK_DONE le 24/10, gotcha_consigne_lecture_seule_exempte_juge).
        "SEUL fichier a creer et committer : docs/enquetes/%s.md (rapport citant file:line).\n"
        'Ligne finale exigee : {"intent":"OK_DONE","pointer_ref":"docs/enquetes/%s.md"}'
        % (q, ", ".join(str(i) for i in (internes or [])[:6]), cle, cle))


def _enquete_code_interne(cle, q, internes, deja_cycle, maintenant=None) -> dict:
    """Depose (ou refuse, ou observe) l'enquete de code d'une lacune interne. Jamais de silence."""
    maintenant = time.time() if maintenant is None else maintenant
    jour = time.strftime("%Y-%m-%d", time.localtime(maintenant))
    etat = {"cles": {}, "jours": {}}
    try:
        d = json.loads(_ENQUETE_CODE_ETAT.read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("cles"), dict) and isinstance(d.get("jours"), dict):
            etat = d
    except FileNotFoundError:  # muet-ok : pas d'etat = aucune enquete de code deposee jusqu'ici, etat vide voulu
        pass
    except (OSError, ValueError):
        _journal("enquete de code NON deposee (etat_illisible) : %s" % cle)
        return {"statut": "REFUSEE", "motif": "etat_illisible"}

    def _refus(motif):
        _journal("enquete de code NON deposee (%s) : cle=%s" % (motif, cle))
        return {"statut": "REFUSEE", "motif": motif.split(":")[0]}

    if not cle:
        return _refus("cle_absente")
    if cle in etat["cles"]:
        return _refus("doublon")
    if deja_cycle >= MAX_ENQUETES_CYCLE:
        return _refus("budget_cycle")
    if int(etat["jours"].get(jour, 0)) >= MAX_ENQUETES_JOUR:
        return _refus("budget_jour")
    desc = description_enquete_code(cle, q, internes)
    if not _enquete_code_active():
        _journal("enquete de code SERAIT deposee (observation, LAFORGE_EPISTEMIC_ENQUETE_CODE=1 pour "
                 "deposer) : cle=%s | %s" % (cle, q[:120]))
        return {"statut": "A_BLANC", "description": desc}
    # 3/11 (owner, arbitre de saillance) : sous tension metabolique l'enquete est DIFFEREE avant tout depot --
    # ni budget du jour ni cle consommes, elle repart au cycle suivant.
    tendu, raison = ev.corps_sous_tension()
    if tendu:
        _journal("enquete de code DIFFEREE (DIFFERE_METABOLIQUE : %s) : cle=%s" % (raison, cle))
        return {"statut": "DIFFEREE", "motif": "DIFFERE_METABOLIQUE", "raison": raison}
    res = _deposer_enquete_code(desc)
    if not isinstance(res, dict) or res.get("error") or not res.get("task_id"):
        return _refus("depot_refuse: %s" % ((res or {}).get("error") if isinstance(res, dict) else res))
    etat["cles"][cle] = {"task_id": res["task_id"], "ts": maintenant}
    etat["jours"][jour] = int(etat["jours"].get(jour, 0)) + 1
    if not _ecrire_etat_enquetes(etat):
        _journal("enquete de code deposee mais etat NON ecrit : doublon possible")
    try:
        ev.debuter_enquete(cle, "enquete_code")
    except Exception as e:  # noqa: BLE001
        _journal("debuter_enquete KO: %s: %s" % (type(e).__name__, e))
    # Meme ligne sur les deux voies (premiere detection et lacune stagnante) : c'est celle qu'on observe.
    _journal("lacune INTERNE %s -> enquete de code deposee (tache %s, OPENCODE_GLM)" % (cle, res["task_id"]))
    return {"statut": "DEPOSEE", "task_id": res["task_id"]}


# ── SUIVI DES ENQUETES DEPOSEES (08/12, docs/enquetes/73232a920f1b2d90.md §2.3 et §3) ─────────────
# Le depot seul ne produit rien : 14 rapports restaient sur leurs branches et un echec n'etait jamais redepose. A chaque
# cycle, la tache est relue ; OK_DONE -> le rapport entre dans alpha par `forge_merge_gate.reconcilier` ; echec -> UN
# redepot a un autre executeur, puis ECHEC_DIT. Le verdict se lit sur l'INTENT : `completed` ne vaut pas succes.
_TASKS_DB = ROOT / "sandbox" / "tasks.db"
_STATUTS_FINIS = ("completed", "done", "failed", "cancelled")
_STATUTS_CLOS_ENQUETE = ("INTEGREE", "ECHEC_DIT")
_EXECUTEURS_ENQUETE = ("OPENCODE_GLM", "ANTIGRAVITY", "MISTRAL")
_RE_INTENT_RENDU = re.compile(r'\\?"intent\\?"\s*:\s*\\?"([A-Z_]+)')
_RE_PLAGE_LIVREE = re.compile(r"commits produits : [1-9]\d* \([0-9a-f]+\.\.([0-9a-f]{7,40})\)")


def _lire_tache(task_id: str) -> dict | None:
    """{status, agent, description, intent, sha} lu dans tasks.db ; None si la tache est absente."""
    conn = sqlite3.connect(_TASKS_DB.as_uri() + "?mode=ro", uri=True, timeout=15)
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
        row = conn.execute(
            "SELECT status, agent, description, result, %s, %s FROM tasks WHERE id=?"
            % tuple(c if c in cols else "NULL" for c in ("executant_observe", "reaffectations")), (task_id,)).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    statut, agent, description, result, observe, reaffectations = row
    # Executants reels (observe au demarrage, reaffectations) : « un autre executeur » doit les exclure aussi.
    executants = []
    try:
        executants.append(json.loads(observe or "{}").get("surface"))
        for r in json.loads(reaffectations or "[]"):
            executants.append((r.get("vers") or r.get("agent") or r.get("to")) if isinstance(r, dict) else r)
    except (ValueError, TypeError, AttributeError):  # muet-ok : trace illisible, l'agent demande reste exclu
        pass
    result = result or ""
    try:
        intent = json.loads(result).get("intent")
    except (ValueError, AttributeError):  # muet-ok : detail brut de l'executeur, l'intent final est la DERNIERE mention
        trouves = _RE_INTENT_RENDU.findall(result)
        intent = trouves[-1] if trouves else None
    # sha : fiche de livraison du cycle de vie GOAP, sinon la plage du constat de l'executeur.
    sha = None
    try:
        fiche = _TASKS_DB.parent / "goap_cycle_vie" / (re.sub(r"[^A-Za-z0-9_.-]", "_", task_id) + ".json")
        sha = json.loads(fiche.read_text(encoding="utf-8")).get("sha")
    except (OSError, ValueError, AttributeError):  # muet-ok : pas de fiche, la plage du constat prend le relais
        pass
    if not sha:
        plage = _RE_PLAGE_LIVREE.search(result)
        sha = plage.group(1) if plage else None
    return {"status": statut, "agent": agent, "description": description or "", "intent": intent, "sha": sha,
            "executants": [str(x) for x in executants if x]}


def _reconcilier(sha, fichiers, **kw) -> dict:
    from nokido_agent.tools import forge_merge_gate

    return forge_merge_gate.reconcilier(sha, fichiers, root=ROOT, **kw)


def _rapport_dans_alpha(cle: str) -> str | None:
    """sha du dernier commit d'alpha portant le rapport ; None s'il n'y est pas."""
    from nokido_agent.tools import forge_merge_gate

    chemin = "docs/enquetes/%s.md" % cle
    if forge_merge_gate._git(["cat-file", "-e", "alpha:" + chemin], ROOT)[0] != 0:
        return None
    rc, out, _ = forge_merge_gate._git(["log", "-1", "--format=%H", "alpha", "--", chemin], ROOT)
    return (out or "").strip() or None if rc == 0 else None


def _executeur_joignable(agent: str) -> bool:
    """Joignable = non suspendu au sens de l'executeur de taches (registre et coupe-circuit)."""
    from nokido_agent.tools import forge_task_executor

    return not forge_task_executor._executeur_suspendu(agent)


def _ecrire_etat_enquetes(etat: dict) -> bool:
    try:
        _ENQUETE_CODE_ETAT.parent.mkdir(parents=True, exist_ok=True)
        tmp = _ENQUETE_CODE_ETAT.with_suffix(".tmp")
        tmp.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, _ENQUETE_CODE_ETAT)
        return True
    except OSError as e:
        _journal("etat des enquetes de code NON ecrit (%s)" % type(e).__name__)
        return False


def _suivre_enquetes_code(maintenant: float | None = None) -> dict:
    """Un passage sur les enquetes deposees et non closes. Au plus UN redepot par passage, sous le budget du jour."""
    out = {"integrees": 0, "redeposees": 0, "echecs": 0}
    if not _enquete_code_active():
        return out
    t = time.time() if maintenant is None else maintenant
    try:
        etat = json.loads(_ENQUETE_CODE_ETAT.read_text(encoding="utf-8"))
        cles = list(etat["cles"].items())
    except FileNotFoundError:  # muet-ok : aucune enquete deposee jusqu'ici
        return out
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        _journal("suivi des enquetes de code IMPOSSIBLE : etat illisible (%s)" % type(e).__name__)
        return out
    for cle, e in cles:
        if e.get("statut") in _STATUTS_CLOS_ENQUETE:
            continue
        try:
            _suivre_une_enquete(cle, e, etat, t, out)
        except Exception as exc:  # noqa: BLE001 - une enquete illisible n'arrete pas les autres, et c'est DIT
            _journal("suivi de l'enquete %s IMPOSSIBLE (%s: %s)" % (cle, type(exc).__name__, str(exc)[:120]))
    return out


def _suivre_une_enquete(cle: str, e: dict, etat: dict, t: float, out: dict) -> None:
    tid = e.get("task_id")
    tache = _lire_tache(tid)
    if tache is None or tache["status"] not in _STATUTS_FINIS:
        return  # en vol, ou inconnue : on ne conclut rien
    cause = "statut=%s intent=%s" % (tache["status"], tache["intent"])
    deja = _rapport_dans_alpha(cle)
    if deja:
        # Rapport livre par une autre voie (relance, reconciliation a la main) : ni gate ni redepot.
        e.update(statut="INTEGREE", integre_sha=deja)
        e.pop("dernier_refus", None)
        _ecrire_etat_enquetes(etat)
        out["integrees"] += 1
        _journal("enquete de code %s : rapport deja dans alpha (%s) ; %s" % (cle, deja, cause))
        return
    if tache["status"] in ("completed", "done") and tache["intent"] == "OK_DONE" and tache["sha"]:
        r = _reconcilier(tache["sha"], ["docs/enquetes/%s.md" % cle], apply=True, agent=tache["agent"],
                         sujet="enquete de code %s" % cle, job_id=tid)
        decision = str(r.get("decision") or "")
        if decision.startswith(("INTEGRE", "DEJA DANS ALPHA")):
            e.update(statut="INTEGREE", integre_sha=r.get("commit") or tache["sha"])
            e.pop("dernier_refus", None)
            _ecrire_etat_enquetes(etat)
            out["integrees"] += 1
            _journal("enquete de code %s : %s (%s) ; hors consigne ecartes : %s"
                     % (cle, decision[:80], e["integre_sha"], (r.get("plan") or {}).get("hors_consigne") or []))
            return
        if not decision.startswith("RIEN A INTEGRER"):
            # Refus du gate (HEAD hors alpha, conflit...) : l'enquete reste ouverte, le motif est dit une fois.
            if e.get("dernier_refus") != decision:
                e["dernier_refus"] = decision
                _ecrire_etat_enquetes(etat)
                _journal("enquete de code %s NON integree : %s" % (cle, decision[:200]))
            return
        cause = "rapport absent de la livraison"
    elif tache["intent"] == "OK_DONE" and not tache["sha"]:
        cause += " sans commit"

    essayes = list(e.get("agents_essayes") or [])
    for a in [tache["agent"]] + tache["executants"]:
        if a not in essayes:
            essayes.append(a)
    suivant = None
    if not e.get("redepot_fait"):
        suivant = next((a for a in _EXECUTEURS_ENQUETE if a not in essayes and _executeur_joignable(a)), None)
    if suivant is None:
        e.update(statut="ECHEC_DIT", cause=cause, agents_essayes=essayes)
        _ecrire_etat_enquetes(etat)
        out["echecs"] += 1
        _journal("enquete de code %s : ECHEC_DIT (%s ; executeurs essayes : %s)" % (cle, cause, ", ".join(essayes)))
        return
    jour = time.strftime("%Y-%m-%d", time.localtime(t))
    jours = etat.setdefault("jours", {})
    if out["redeposees"] >= MAX_ENQUETES_CYCLE or int(jours.get(jour, 0)) >= MAX_ENQUETES_JOUR:
        return
    if ev.corps_sous_tension()[0]:
        return
    # La marque est ecrite AVANT le depot : un etat non inscriptible ne doit pas produire des redepots en serie.
    e.update(redepot_fait=True, cause=cause, agents_essayes=essayes)
    if not _ecrire_etat_enquetes(etat):
        return
    res = _deposer_enquete(tache["description"], agent=suivant)
    if not res.get("task_id"):
        e.pop("redepot_fait")
        _ecrire_etat_enquetes(etat)
        _journal("enquete de code %s NON redeposee : %s" % (cle, res.get("error")))
        return
    e.update(task_id=res["task_id"], ts=t, agents_essayes=essayes + [suivant])
    jours[jour] = int(jours.get(jour, 0)) + 1
    _ecrire_etat_enquetes(etat)
    out["redeposees"] += 1
    _journal("enquete de code %s redeposee (%s) : tache %s (%s)" % (cle, cause, res["task_id"], suivant))


def _deposer_enquete_code(description: str) -> dict:
    return _deposer_enquete(description, agent="OPENCODE_GLM")


def _deposer_enquete(description: str, agent: str = "ANTIGRAVITY") -> dict:
    """Depose la tache ANTIGRAVITY par le hub (meme voie que le repondeur GEMINI). {"task_id"} | {"error"}."""
    try:
        from nokido_agent.app.forge_hub_client import HubClient

        txt = HubClient(agent="EPISTEMIC", timeout=30.0).tool("task", {
            "action": "assign", "agent": agent, "intent": "HANDOFF_NEXT", "description": description})
    except Exception as e:  # noqa: BLE001 - rendu a l'effecteur, qui le classe BLOQUE_PAR_DEPENDANCE
        return {"error": "%s: %s" % (type(e).__name__, str(e)[:120])}
    try:
        d = json.loads(txt or "")
    except ValueError:
        return {"error": "reponse du hub illisible : %s" % (txt or "vide")[:120]}
    tid = d.get("task_id") if isinstance(d, dict) else None
    return {"task_id": tid} if tid else {"error": "pas de task_id : %s" % (txt or "")[:160]}


def effecteur_enquete(soin: list, maintenant: float | None = None, arme: bool | None = None,
                      deposer=None) -> dict:
    """Un passage de l'effecteur. Rend {"etat", "evenements", ...} ; ne leve pas sur un etat illisible."""
    t = time.time() if maintenant is None else maintenant
    arme = _effecteur_arme() if arme is None else arme
    etat = _lire_effecteur()
    if etat is None:
        return {"etat": "ETAT_ILLISIBLE", "evenements": [],
                "detail": "%s illisible : aucune enquete deposee" % _EFFECTEUR_ETAT.name}
    sigs = etat.setdefault("sigs", {})
    evenements = []

    # 1. Cloture par le CAPTEUR seul.
    presents = _presence_capteur()
    if presents is not None:
        presents |= {x.get("sig") for x in soin}
        for sig, e in sigs.items():
            if e.get("statut") == "CLOS_PAR_LE_CAPTEUR":
                continue
            if sig in presents:
                e["absent"] = 0
                continue
            e["absent"] = int(e.get("absent", 0)) + 1
            if e["absent"] >= _CLOTURE_CYCLES:
                e.update(statut="CLOS_PAR_LE_CAPTEUR", clos_ts=t)
                evenements.append("CLOS_PAR_LE_CAPTEUR %s (absent %d cycles)" % (sig, e["absent"]))

    # 2. Rapports rendus (ou absents au-dela du delai).
    for sig, e in sigs.items():
        if e.get("statut") != "ENQUETE_EN_COURS":
            continue
        v = _verdict_du_rapport(_WORKTREE_AGY / e.get("rapport", ""))
        if v:
            e.update(statut="RAPPORT_RENDU", verdict=v, rendu_ts=t)
            evenements.append("RAPPORT %s : %s" % (sig, v))
        elif t - float(e.get("depose_ts", t)) > _RAPPORT_DELAI_S:
            e.update(statut="RAPPORT_ABSENT", verdict=None)
            evenements.append("RAPPORT ABSENT %s apres %d h" % (sig, _RAPPORT_DELAI_S // 3600))

    # 3. Candidat : le plus grave d'abord (ordre de `soin`), chronique, hors recul et hors quarantaine.
    candidat, ecartes = None, {}
    for x in soin:
        sig = x.get("sig")
        if not sig or int(x.get("cycles") or 0) < _CHRONIC_AFTER:
            continue
        e = sigs.get(sig) or {}
        if e.get("statut") == "QUARANTAINE_EPISTEMIQUE" and t < float(e.get("quarantaine_jusqu_a", 0)):
            ecartes[sig] = "QUARANTAINE_EPISTEMIQUE"
            continue
        if e.get("statut") == "ENQUETE_EN_COURS":
            ecartes[sig] = "ENQUETE_EN_COURS"
            continue
        # Le recul AVANT le constat d'echec : la 3e enquete a droit, elle aussi, a sa fenetre (96 h)
        # pour que le capteur voie une guerison ; ce n'est qu'a son terme, douleur presente, qu'on conclut.
        if t < float(e.get("prochaine_ts", 0)):
            ecartes[sig] = "RECUL"
            continue
        if int(e.get("tentatives", 0)) >= _ENQUETE_MAX:
            e.update(statut="QUARANTAINE_EPISTEMIQUE", quarantaine_jusqu_a=t + _QUARANTAINE_S, tentatives=0)
            sigs[sig] = e
            evenements.append("QUARANTAINE_EPISTEMIQUE %s : %d enquetes sans guerison" % (sig, _ENQUETE_MAX))
            ecartes[sig] = "QUARANTAINE_EPISTEMIQUE"
            continue
        candidat = x
        break

    res = {"evenements": evenements, "ecartes": ecartes, "arme": arme}
    if candidat is None:
        res["etat"] = "RIEN_A_ENQUETER"
    elif t - float(etat.get("derniere_ts", 0)) < _ENQUETE_BUDGET_S:
        res.update(etat="BUDGET", aurait_confie=candidat.get("sig"))
    elif not arme:
        res.update(etat="DESARME", aurait_confie=candidat.get("sig"))
    else:
        sig = candidat["sig"]
        rapport = "sandbox/enquetes/%s_%s.md" % (sig, time.strftime("%Y%m%d", time.localtime(t)))
        r = (deposer or _deposer_enquete)(description_enquete(candidat, rapport))
        e = sigs.setdefault(sig, {})
        if r.get("task_id"):
            n = int(e.get("tentatives", 0)) + 1
            e.update(statut="ENQUETE_EN_COURS", task_id=r["task_id"], depose_ts=t, rapport=rapport,
                     tentatives=n, fault=str(candidat.get("fault"))[:180],
                     prochaine_ts=t + _ENQUETE_RECUL_S * 2 ** (n - 1), absent=0)
            etat["derniere_ts"] = t
            res.update(etat="DEPOSEE", sig=sig, task_id=r["task_id"], rapport=rapport)
            evenements.append("ENQUETE DEPOSEE %s -> %s (%d/%d)" % (sig, r["task_id"], n, _ENQUETE_MAX))
        else:
            e.update(statut="BLOQUE_PAR_DEPENDANCE", erreur=r.get("error"), prochaine_ts=t + 3600)
            res.update(etat="BLOQUE_PAR_DEPENDANCE", sig=sig, erreur=r.get("error"))
            evenements.append("ENQUETE NON DEPOSEE %s : %s" % (sig, r.get("error")))
    _ecrire_effecteur(etat)
    return res


# VETO DE SOMMEIL DE L'EXAMEN (owner 26/10, « veto borne ») : Hamilton reveillait la soif puis la
# rendormait ~50 s plus tard, avant la fin de l'examen (ordres du superviseur 17:44Z->17:45Z, 17:54Z
# ->17:55Z, 18:13Z->18:14Z). Le veto ne couvre que l'acte : pose juste avant le reveil des piliers,
# leve par `run` a la fin du cycle quoi qu'il arrive, expire seul sinon (borne du regulateur).
SERVICE_SOIF = "NokidoEpistemicSoif"
VETO_EXAMEN_S = 900.0
# 02/12 (P0 soif, NR test_soif_examen_bat_et_coupe_nr) : aucun examen n'aboutissait depuis le 24/11. L'examen ne battait
# pas pendant son travail -> le superviseur (relance a 600 s de pouls fige) tuait la soif en plein examen, a chaque
# reveil ; et une question dont l'embedder ne repondait pas coutait ~5 min. Regle 1 : battre apres CHAQUE question
# traitee (progression reelle ; une question qui bloque > 600 s laisse toujours le superviseur relever). Regle 2 : des
# piliers muets en serie COUPENT l'examen, dit INTERROMPU, au lieu de s'enliser une heure.
ABSTENTIONS_COUPE_EXAMEN = int(os.environ.get("LAFORGE_EPISTEMIC_ABSTENTIONS_COUPE", "3"))


def _battre_progres() -> None:
    """Remplace par `run()` (Cadence.battre) ; sans demon (once, tests), ne fait rien."""
    return None


def _reveiller_piliers_sous_veto(motif: str):
    try:
        from nokido_agent.app import forge_resource_manager as _rm  # nom du demon (lance depuis tools/)

        r = _rm.poser_veto_sommeil(SERVICE_SOIF, "examen de la soif (%s)" % motif, VETO_EXAMEN_S)
        if not (r or {}).get("ok"):
            _journal("veto de sommeil NON pose : %s" % (r or {}).get("erreur"))
    except Exception as e:  # noqa: BLE001 - sans veto l'examen tente quand meme, et le dit
        _journal("veto de sommeil NON pose (%s: %s)" % (type(e).__name__, e))
    return _reveiller_piliers()


def _lever_veto_examen() -> None:
    try:
        from nokido_agent.app import forge_resource_manager as _rm

        if not _rm.lever_veto_sommeil(SERVICE_SOIF):
            _journal("veto de sommeil non leve : il expirera seul")
    except Exception as e:  # noqa: BLE001
        _journal("veto de sommeil non leve (%s) : il expirera seul" % type(e).__name__)


def run_once(conn: sqlite3.Connection) -> dict:
    conn.executescript(_SCHEMA)
    seen = {r[0] for r in conn.execute("SELECT query_hash FROM epistemic_seen")}
    rows = conn.execute(
        "SELECT DISTINCT query_text FROM query_log "
        "WHERE query_text IS NOT NULL AND length(query_text) > 8 "
        "ORDER BY timestamp DESC LIMIT 200"
    ).fetchall()

    # L'intéroception S'AJOUTE à l'extéroception : le corps se pose aussi les
    # questions que ses propres douleurs soulèvent, et pas seulement celles qu'on
    # lui a posées. La déduplication par `epistemic_seen` reste en vigueur — une
    # même douleur ne relance donc pas une veille à chaque cycle (période
    # réfractaire : la cascade de re-tentatives identiques est une pathologie
    # nommée dans la grille, pas une vertu).
    _split = _interoceptive_split()
    _intention = _intentional_split()
    rows = list(rows) + [(q,) for q in _split["soif"]]
    for _item in _split["soin"]:
        _propose_care(_item)
    # Effecteur de soif : une douleur chronique devient une enquete (desarme par defaut).
    try:
        _effet = effecteur_enquete(_split["soin"])
    except Exception as _e:  # noqa: BLE001 - un effecteur qui casse ne tue pas le cycle, et le dit
        _effet = {"etat": "ERREUR", "evenements": ["effecteur KO %s: %s" % (type(_e).__name__, _e)]}
    for _ev in _effet.get("evenements") or ():
        _journal("effecteur : %s" % _ev)
    _redepots = 0
    try:
        _redepots = _suivre_enquetes_code().get("redeposees", 0)
    except Exception as _e:  # noqa: BLE001 - le suivi ne tue pas le cycle, et le dit
        _journal("suivi des enquetes de code KO %s: %s" % (type(_e).__name__, _e))

    # PORTE DE L'EXAMEN (owner 2026-09-30) : l'interoception ci-dessus a tourne ; ce qui
    # suit reveille ~4,6 Go de piliers et n'a lieu que sur declencheur.
    besoin = sum(1 for (qt,) in rows
                 if hashlib.sha256(_norm(qt).encode()).hexdigest()[:16] not in seen)
    motif = _decision_examen(besoin)
    _sans_examen = {"examinees": 0, "gaps": 0, "veilles": 0, "hors_variete_ignores": 0,
                    "soif_intero": len(_split["soif"]), "soif_intention": len(_intention),
                    "intention_gap": None, "soin": len(_split["soin"]), "abstentions": {}}
    if motif is None:
        return dict(_sans_examen, examen=f"EN_ATTENTE : {besoin}/{SEUIL_EXAMEN} question(s) "
                                          f"en attente, ni demande ni echeance")
    prets, detail = _reveiller_piliers_sous_veto(motif)
    if not prets:
        return dict(_sans_examen, examen=f"DIFFERE_PAR_REGULATION ({motif}) : {detail}")
    examen = f"FAIT ({motif})"

    examinees = gaps = veilles = hors_variete = 0
    enquetes_code = _redepots   # un redepot du suivi consomme le meme plafond de cycle
    # Abstentions PAR DEPENDANCE (2026-09-25) : un cycle qui n'examine rien parce qu'un
    # pilier est muet doit pouvoir le DIRE -- sinon il se confond avec un cycle sans
    # question, et l'organe passe pour mort (lecture fausse du 25/09 au matin).
    abstentions: dict = {}
    muets_de_suite = 0
    for (qt,) in rows:
        h = hashlib.sha256(_norm(qt).encode()).hexdigest()[:16]
        if h in seen:
            continue
        try:
            _battre_progres()
        except Exception:  # noqa: BLE001 - muet-ok : un pouls rate ne doit pas casser l'examen
            pass
        cov = ev.coverage_dense(qt)
        if not cov.get("ok"):
            _dep = cov.get("dependance") or "inconnue"
            abstentions[_dep] = abstentions.get(_dep, 0) + 1
            muets_de_suite += 1
            if muets_de_suite >= ABSTENTIONS_COUPE_EXAMEN:
                examen = (f"INTERROMPU ({motif}) : {muets_de_suite} question(s) de suite sans pilier "
                          f"({abstentions}) -- reprise au prochain cycle")
                break
            continue  # service muet -> on ne marque PAS vu (re-essai plus tard)
        muets_de_suite = 0
        examinees += 1
        conn.execute(
            "INSERT OR REPLACE INTO epistemic_seen VALUES (?,?,?,?,?)",
            (h, qt[:200], cov.get("verdict"), cov.get("score"), time.time()))
        conn.commit()
        if cov.get("gap") is True:
            # DESARME tant que le filtre hors-variete n'existe pas (AGY, 27-07,
            # et mesure concordante) : sur ces sources ARBITRAIRES, le seuil
            # absolu ne selectionne QUE du hors-sujet — blanquette -5.65 et
            # alpagas -8.68 franchissaient le plancher, System 3 etoile non.
            # Proposer ces "manques" polluerait le tableau noir de sujets qui ne
            # concernent pas Nokido. On COMPTE et on TRACE, on ne propose pas.
            hors_variete += 1
            continue
        if False:  # pragma: no cover — chemin conserve, re-arme avec le filtre PCA
            gaps += 1
            _propose_gap(qt, cov)
            if AUTO_VEILLE and veilles < MAX_VEILLES_CYCLE:
                try:
                    spec = _veille_par_organe(qt)
                    veilles += 1
                    print(f"[epistemic] VEILLE lancee sur gap: {qt[:60]} -> {str(spec)[:80]}", flush=True)
                except Exception as e:  # noqa: BLE001
                    print(f"[epistemic] veille KO: {e}", flush=True)
    # ── INTENTION : decision par RANG, pas par seuil absolu ────────────────────
    # MESURE 2026-07-27 qui impose cette separation, et qui INVERSE l'intuition :
    #   hors-sujet « blanquette de veau »   -> -5.65  gap_certain
    #   hors-sujet « elevage d alpagas »    -> -8.68  gap_certain
    #   on-domaine NON su  (System 3 etoile)-> -1.45  abstention
    #   on-domaine SU      (governed_edit)  -> -0.67  abstention
    # Le plancher absolu a -5 ne selectionne donc QUE du hors-sujet : arme tel
    # quel, l'organe serait parti en veille sur la blanquette. C'est la lecon
    # « distance != pertinence » verifiee a hauteur de seuil — le plus distant du
    # corpus, c'est ce qui n'a rien a y faire.
    # Pour les questions d'INTENTION, on-domaine PAR CONSTRUCTION, le seuil
    # absolu n'a aucun sens : toutes vivent dans la bande on-domaine. Ce qui
    # compte est RELATIF — la moins couverte de ce que le corps VISE est ce
    # qu'il lui manque. Une seule par cycle : c'est un choix, pas une liste.
    # Garde : une intention qui tomberait SOUS le plancher est suspecte (elle se
    # comporte comme du hors-sujet), on l'ecarte plutot que de la suivre.
    intention_gap = None
    if _intention:
        notes = []
        for q in _intention:
            c = ev.coverage_dense(q)
            if c.get("ok") and c.get("score") is not None:
                notes.append((float(c["score"]), q, c))
            elif not c.get("ok"):
                _dep = c.get("dependance") or "inconnue"
                abstentions[_dep] = abstentions.get(_dep, 0) + 1
        plancher = getattr(ev, "_COVERAGE_GAP_FLOOR", -5.0)
        notes = [t for t in notes if t[0] > plancher]
        if notes:
            notes.sort(key=lambda t: t[0])
            score, q, cov = notes[0]
            h = hashlib.sha256(_norm(q).encode()).hexdigest()[:16]
            # REFRACTAIRE A DUREE, pas blocage definitif (correction d'AGY, 27-07,
            # retenue) : ma premiere version dedupliquait pour toujours, donc un
            # manque JAMAIS comble ne pouvait plus jamais etre souleve. Un sujet
            # traite se tait 48 h, puis redevient exigible s'il est encore le
            # moins couvert — l'oubli calibre est ce qui distingue une periode
            # refractaire d'une amnesie.
            _row = conn.execute(
                "SELECT seen_at FROM epistemic_seen WHERE query_hash=?", (h,)).fetchone()
            _recent = bool(_row and (time.time() - float(_row[0] or 0)) < _INTENTION_TTL_S)
            conn.execute("INSERT OR REPLACE INTO epistemic_seen VALUES (?,?,?,?,?)",
                         (h, q[:200], "gap_intention_rang", score, time.time()))
            conn.commit()
            _internes = _manque_interne(q)
            intention_gap = {"query": q, "score": score,
                             "sur": len(notes), "deja_vu": _recent,
                             "traitement": "INTERNE" if _internes else "VEILLE"}
            if cov.get("verdict") in ev.AVEUGLES:
                # Lot B : l'instrument ne voyait pas tout le corpus. Le rang 1 peut n'etre
                # qu'un artefact des vecteurs manquants : ni lacune, ni veille -- le soin
                # revient a l'INSTRUMENT (vectorisation), et la fraction se dit.
                intention_gap.update(traitement="SOIN_INSTRUMENT", verdict=cov.get("verdict"),
                                     fraction_sans_vecteur=cov.get("fraction_sans_vecteur"))
                _journal("gap INTENTION NON traite : %s (fraction sans vecteur %s) -- soin de "
                         "l'instrument, pas de veille : %s" % (cov.get("verdict"),
                                                               cov.get("fraction_sans_vecteur"),
                                                               q[:100]))
            elif not _recent:
                gaps += 1
                _lac = _propose_gap(q, dict(cov, verdict="gap_intention_rang"),
                                    motif="rang_intention")
                intention_gap["lacune"] = _lac
                _journal(f"gap INTENTION (rang 1/{len(notes)}, score {score}): {q[:120]}")
                if _internes:
                    # Le diagnostic choisit le remede (cf. _manque_interne) : on NOMME le bon
                    # traitement au lieu d'appliquer le seul dont on dispose.
                    _journal("veille NON lancee : manque INTERNE (preuves : %s) -- le web "
                             "ne documente pas le code de Nokido ; traitement = enquete de code "
                             "(introspect / forge_deep_explore), pas une veille" % ", ".join(_internes[:6]))
                    try:
                        _enq = _enquete_code_interne((_lac or {}).get("cle"), q, _internes, enquetes_code)
                    except Exception as _e:  # noqa: BLE001
                        _enq = {"statut": "REFUSEE", "motif": "erreur %s" % type(_e).__name__}
                        _journal("enquete de code NON deposee (erreur %s: %s)" % (type(_e).__name__, _e))
                    if _enq.get("statut") == "DEPOSEE":
                        enquetes_code += 1
                    intention_gap["enquete_code"] = _enq.get("statut")
                elif AUTO_VEILLE and veilles < MAX_VEILLES_CYCLE:
                    try:
                        _spec = _veille_par_organe(q, (_lac or {}).get("cle"), critere=_critere_soif(_lac))
                        veilles += 1
                        _journal(f"veille lancee sur gap INTENTION: {q[:100]}")
                        _journal(f"veille ISSUE : {_issue_veille(_spec)}")
                    except Exception as e:  # noqa: BLE001
                        _journal(f"veille INTENTION KO: {type(e).__name__}: {e}")
            # PASSE A BLANC (decision owner 27-07, prealable a l'armement) : tant que la
            # veille auto n'est pas armee, on ECRIT ce qui SERAIT parti, avec de quoi en
            # juger — objectif exact, rang, score. Sans cette trace, decider d'armer
            # reviendrait a juger sur piece une veille que personne n'a jamais vue.
            # HORS du `if not _recent` (correction du meme jour, trouvee dans le LOG) :
            # imbriquee dedans, la trace se taisait des le 2e cycle, donc precisement
            # quand le manque PERSISTE — le cas qui merite le plus d'etre vu. On note
            # `deja_vu` au lieu de se taire. Le compteur `veilles` reste a zero : rien
            # n'est lance, rien n'est consomme.
            if not AUTO_VEILLE and not _internes:   # un manque interne ne SERAIT pas parti non plus
                _journal(
                    "veille A BLANC (NON lancee) — objectif: %s | domaine=reference "
                    "max_rounds=2 | rang 1/%d score %.3f | deja_vu=%s"
                    % (q[:160], len(notes), score, _recent))
            # REPLI RANG EXTERNE (nuit productive, owner 2026-12-03) : rang 1 interne ou refractaire
            # = 0 veille jusqu'ici. Pas sur un instrument AVEUGLE (le rang n'y veut rien dire).
            if (AUTO_VEILLE and veilles < MAX_VEILLES_CYCLE
                    and cov.get("verdict") not in ev.AVEUGLES and (_internes or _recent)):
                def _vu_recemment(q2):
                    _h2 = hashlib.sha256(_norm(q2).encode()).hexdigest()[:16]
                    _r2 = conn.execute("SELECT seen_at FROM epistemic_seen WHERE query_hash=?",
                                       (_h2,)).fetchone()
                    return bool(_r2 and (time.time() - float(_r2[0] or 0)) < _INTENTION_TTL_S)
                _choix = _rang_externe_suivant(notes[1:], deja_vu=_vu_recemment, interne=_manque_interne)
                if _choix is None:
                    _journal("repli externe : aucun rang EXTERNE hors refractaire (%d rang(s)) -- 0 veille"
                             % (len(notes) - 1))
                else:
                    score2, q2, cov2 = _choix
                    _h2 = hashlib.sha256(_norm(q2).encode()).hexdigest()[:16]
                    conn.execute("INSERT OR REPLACE INTO epistemic_seen VALUES (?,?,?,?,?)",
                                 (_h2, q2[:200], "gap_intention_rang_externe", score2, time.time()))
                    conn.commit()
                    gaps += 1
                    _lac2 = _propose_gap(q2, dict(cov2, verdict="gap_intention_rang"),
                                         motif="rang_intention_externe")
                    intention_gap["repli_externe"] = {"query": q2, "score": score2, "lacune": _lac2}
                    try:
                        _spec2 = _veille_par_organe(q2, (_lac2 or {}).get("cle"), critere=_critere_soif(_lac2))
                        veilles += 1
                        _journal(f"veille lancee sur rang EXTERNE (repli, score {score2}): {q2[:100]}")
                        _journal(f"veille ISSUE : {_issue_veille(_spec2)}")
                    except Exception as e:  # noqa: BLE001
                        _journal(f"veille rang EXTERNE KO: {type(e).__name__}: {e}")

    # Lot B : les lacunes ACTIVES sont remesurees par le MEME instrument, une fois leur
    # periode refractaire passee. C'est la seule porte de fermeture.
    _lacunes = _remesurer_lacunes(enquetes_deja=enquetes_code)   # un seul plafond par cycle pour les deux voies
    try:
        _physio = _mesurer_homologues()
    except Exception as e:  # noqa: BLE001 - une mesure physiologique en panne ne casse pas le cycle : DITE
        _journal("mesure physiologique KO: %s: %s" % (type(e).__name__, e))
        _physio = {"erreur": type(e).__name__}
    _res = {"examinees": examinees, "gaps": gaps, "veilles": veilles, "physiologie": _physio,
            "hors_variete_ignores": hors_variete, "lacunes": _lacunes,
            "soif_intero": len(_split["soif"]), "soif_intention": len(_intention),
            "intention_gap": intention_gap, "soin": len(_split["soin"]),
            "abstentions": abstentions, "examen": examen}
    # Examen tenu (piliers prets) : l'echeance repart de maintenant et la demande
    # manuelle est CONSOMMEE -- laissee, elle redeclencherait 4,6 Go a chaque cycle.
    # 02/12 : un examen INTERROMPU (piliers muets en serie) n'est PAS tenu -- ni marque, ni demande consommee : il est
    # retente au cycle suivant (et `_reveiller_piliers` rend DIFFERE vite si les piliers dorment encore).
    try:
        if not examen.startswith("INTERROMPU"):
            _m = _marque_dernier_examen()
            _m.parent.mkdir(parents=True, exist_ok=True)
            _m.write_text(str(time.time()), encoding="utf-8")
            _demande_manuelle().unlink(missing_ok=True)
    except OSError as e:
        _journal(f"examen FAIT mais marque non ecrite ({type(e).__name__}) -- "
                 f"l'echeance pourrait redeclencher trop tot")

    # ── SÉRIE PERSISTÉE (2026-07-29) ────────────────────────────────────────
    # Sans elle, « la boucle de curiosité APPREND-elle ? » est indécidable. Le cycle
    # était journalisé en TEXTE : lisible par un humain, mais ni requêtable ni
    # comparable — personne ne pouvait donc dire si les gaps se REFERMENT. Mesure du
    # jour qui l'a rendu criant : 98 watch_jobs, 2540 chunks ingérés pour 210 retenus
    # (8,3 %), dont 23 jobs à rétention NULLE après avoir ingéré un millier de chunks.
    # Le compte de jobs ne dit pas si le manque diminue ; seule une série le dit.
    #
    # On réutilise l'appareil FEP déjà en place (`active_inference_signals`, Welford
    # incrémental + surprise) plutôt que d'ouvrir une n-ième table : `observe_signal`
    # répond exactement à « cette valeur est-elle normale ICI, MAINTENANT ».
    #
    # Ce qui devient enfin lisible :
    #   epistemic_gaps qui BAISSE       -> les veilles referment ce qu'elles ouvrent
    #   top_gap_score qui remonte vers 0 -> le manque de rang 1 se comble
    #   un z élevé                       -> dérive, SANS avoir eu à fixer un seuil
    #
    # Le score du gap de rang 1 est resté à -3.914 sur tous les cycles observés, avec
    # `deja_vu: True` : le corps redit le même manque sans que rien ne bouge. C'est
    # précisément ce qu'une série rend visible au lieu de le laisser dans un log.
    try:
        from nokido_agent.app.forge_active_inference import observe_signal

        observe_signal("epistemic_gaps", "global", float(gaps))
        observe_signal("epistemic_veilles", "global", float(veilles))
        _sc = (intention_gap or {}).get("score") if isinstance(intention_gap, dict) else None
        if isinstance(_sc, (int, float)):
            observe_signal("epistemic_top_gap_score", "global", float(_sc))
    except Exception as _e:  # noqa: BLE001 — la mesure ne casse JAMAIS le cycle
        _journal(f"serie non persistee: {type(_e).__name__}: {str(_e)[:80]}")

    return _res


MAX_REMESURES_CYCLE = int(os.environ.get("LAFORGE_SOIF_MAX_REMESURES", "5"))
REMESURE_DELAI_S = float(os.environ.get("LAFORGE_SOIF_REMESURE_DELAI_S", _INTENTION_TTL_S))


def _traiter_lacune_stagnante(cle, lac, maintenant, enquetes_cycle, creer=None) -> dict:
    """Voie d'une lacune ACTIVE (owner 3/11). Une lacune de couverture dont la question est INTERNE (critere existant
    `_manque_interne` : interne par defaut, externe seulement sur demande explicite) prend l'ENQUETE DE CODE existante,
    une seule fois -- jamais une veille web (4 veilles de bruit le 3/11). Ces lacunes, ouvertes avant l'armement de
    l'enquete (26/10), ne la recevaient jamais : le demon ne la deposait qu'a la PREMIERE detection. Une lacune qui ne
    stagne pas attend ; le reste garde les pistes de methode (lancer_pistes)."""
    lac = lac or {}
    if int(lac.get("remesures_sans_effet") or 0) < ev.PISTES_SEUIL_STAGNATION:
        return {"voie": "attente"}
    base = str(lac.get("instrument") or "").split("|", 1)[0]
    q = str(lac.get("question") or "")
    internes = _manque_interne(q) if (base == "coverage_dense" and q.strip()) else []
    if internes:
        try:
            deja = json.loads(_ENQUETE_CODE_ETAT.read_text(encoding="utf-8")).get("cles") or {}
        except (OSError, ValueError, AttributeError):
            deja = {}
        if cle in deja:
            _journal("lacune INTERNE %s : DEJA_DEPOSEE (tache %s, %s)"
                     % (cle, (deja[cle] or {}).get("task_id"), (deja[cle] or {}).get("statut") or "en suivi"))
            return {"voie": "enquete_code", "statut": "DEJA_DEPOSEE"}
        return dict(_enquete_code_interne(cle, q, internes, enquetes_cycle, maintenant), voie="enquete_code")
    if creer is None:
        _crit = _critere_soif(lac, cle)
        creer = (lambda theme, urls=None: _creer_veille_soif(theme, urls=urls, critere=_crit)) if _crit \
            else _creer_veille_soif
    return dict(ev.lancer_pistes(cle, creer=creer, maintenant=maintenant), voie="pistes")


_HOMOLOGUES_MAX_CYCLE = 10


def _mesurer_homologues(maintenant: float | None = None, chemin=None) -> dict:
    """Owner 3/11 (debat Claude x AGY) : la soif mesure la couverture physiologique de chaque homologue DECLARE
    (census -> sandbox/workspace/homologues.json). Trou mesure -> lacune EXTERNE (instrument physiologie_fts,
    remesurable) dont la piste est la veille, sous budget et arbitre de saillance (lancer_pistes). Registre absent ou
    illisible : DIT, rien d'ouvert (UNKNOWN n'est pas NO)."""
    from pathlib import Path as _P

    p = _P(chemin) if chemin else _P(__file__).resolve().parent.parent / "sandbox" / "workspace" / "homologues.json"
    try:
        homs = (json.loads(p.read_text(encoding="utf-8")) or {}).get("homologues") or []
    except (OSError, ValueError, AttributeError) as e:
        _journal("homologues illisibles (%s) : aucune mesure physiologique ce cycle" % type(e).__name__)
        return {"ouvertes": 0, "illisible": type(e).__name__}
    r = {"mesures": 0, "ouvertes": 0, "couverts": 0, "illisibles": 0}
    for h in homs[:_HOMOLOGUES_MAX_CYCLE]:
        termes = " ".join(str((h or {}).get("termes") or "").split())
        if not termes:
            continue
        cov = ev.mesurer_physiologie(termes, h.get("fts"), cle=h.get("mecanisme"), nature=h.get("nature"))
        r["mesures"] += 1
        if not cov.get("ok"):
            r["illisibles"] += 1
            continue
        if cov.get("gap") is False:
            r["couverts"] += 1
            continue
        o = ev.ouvrir_lacune(termes, cov, motif="gap_certain", pistes=[termes],
                             critere={"termes": termes, "fts": h.get("fts"), "module": h.get("module"),
                                      "nature": h.get("nature")})
        if o.get("ok") and not o.get("deja"):
            r["ouvertes"] += 1
            _journal("lacune PHYSIOLOGIQUE ouverte : %s (%s, %s source(s))" % (termes[:80], h.get("module"),
                                                                           cov.get("sources_distinctes")))
    return r


def router_soin_banc(cle: str, lac: dict, mesure: dict, *, proposer_soin=None) -> bool:
    """Lot 1 (soif a couches) : si l'oracle d'un banc est douteux (`SOIN`), route vers le SOIN
    et interdit a la soif d'emettre quoi que ce soit sur cette lacune tant que le soin est ouvert."""
    if not isinstance(mesure, dict):
        return False
    if mesure.get("transition") != "SOIN" and mesure.get("route_soin") is not True:
        return False
    cible = str(mesure.get("cible") or (lac or {}).get("instrument") or cle)
    motif = str(mesure.get("motif") or "oracle de banc douteux")
    # 30/11 (frontiere SOIN/SOIF) : la gravite suit la classe -- seul ORACLE_DRIFT prend la voie algedonique,
    # un emetteur absent ou perime (tuyauterie) passe par la voie lente du tableau noir.
    classe = str(mesure.get("classe_soin") or "ORACLE_DRIFT")
    gravite = mesure.get("gravite") if mesure.get("gravite") in ("low", "medium", "high", "critical") else "high"
    fault = f"SOIN {classe} banc {cible} ({motif})"[:180]
    sig = hashlib.sha256(f"soin_banc:{cible}:{cle}".encode("utf-8")).hexdigest()[:12]
    # 30/11 (NR test_soin_banc_escalade_une_seule_fois) : `sev_emise` LU dans l'etat du soin, comme les autres
    # douleurs. Avec None a chaque cycle, `_propose_care` voyait une douleur high NEUVE a chaque remesure et
    # rejouait l'escalade algedonique (regression du correctif 2026-10-01, seul le plafond par fenetre freinait).
    prec = _lire_etat_soin().get(sig) or {}
    item = {"fault": fault, "cycles": int(prec.get("n", 0) or 0) + 1, "sig": sig, "severity": gravite,
            "sev_emise": prec.get("sev_emise")}
    try:
        (proposer_soin or _propose_care)(item)
    except Exception as e:  # noqa: BLE001 - ne tue pas le daemon, et c'est DIT
        _journal("routage SOIN banc IMPOSSIBLE pour %s (%s)" % (cle, type(e).__name__))
    _journal("SOIN oracle banc (%s) : soif bloquee -- %s" % (cle, motif[:140]))
    return True


def _remesurer_lacunes(maintenant: float | None = None, enquetes_deja: int = 0) -> dict:
    """Remesure les lacunes ACTIVES dont le dernier evenement a passe le delai refractaire.

    Ne FERME rien elle-meme : `ev.remesurer_lacune` porte la regle (meme instrument, couvert).
    Ne declare JAMAIS une lacune IRRESOLUE : elle releve seulement les propositions a l'owner."""
    t = time.time() if maintenant is None else float(maintenant)
    out = {"remesurees": 0, "fermees": 0, "refus": 0, "aveugles": 0, "soin_bancs": [], "irresolution_proposee": []}
    # 2/11 (owner) : la soif se NOURRIT des manques constates dans tout Nokido (bancs, dettes a NR rouge), par liste
    # blanche : rien n'entre sans instrument qui sache le fermer. Periodes propres a chaque source.
    try:
        out["collecte"] = ev.collecter_sources(t, charger_bancs=_bancs_declares, charger_dettes=_dettes_ouvertes)
        _journal("collecte des manques : %s" % {k: (v if isinstance(v, str) else
                                                    {kk: len(vv) for kk, vv in v.items() if isinstance(vv, list)})
                                                for k, v in out["collecte"].items()})
    except Exception as e:  # noqa: BLE001 - le collecteur ne bloque jamais la remesure, et c'est DIT
        _journal("collecte des manques IMPOSSIBLE (%s)" % type(e).__name__)
    try:
        lacunes = ev.lire_lacunes()
    except Exception as e:  # noqa: BLE001 - registre illisible : rien remesure, et DIT
        _journal("lacunes ILLISIBLES (%s) : aucune remesure" % type(e).__name__)
        out["illisible"] = type(e).__name__
        return out

    def _dernier(lac):
        h = lac.get("historique") or [{}]
        try:
            return time.mktime(time.strptime(str(h[-1].get("ts"))[:19], "%Y-%m-%dT%H:%M:%S"))
        except (ValueError, TypeError):
            return 0.0  # date illisible : la lacune est remesurable (rien ne justifie l'attente)

    actives = sorted(((k, lac) for k, lac in lacunes.items() if lac.get("etat") in ev.ACTIVES),
                     key=lambda kv: _dernier(kv[1]))
    soin_bancs: set[str] = set()
    for cle, lac in actives:
        if out["remesurees"] >= MAX_REMESURES_CYCLE:
            break
        if t - _dernier(lac) < REMESURE_DELAI_S:
            continue
        # instrument DE LA LACUNE (27/10) : coverage_dense pour tout ce qui n'est pas enregistre ailleurs
        mesure = ev.mesurer_selon_instrument(lac)
        if router_soin_banc(cle, lac, mesure):
            soin_bancs.add(cle)
            out["soin_bancs"].append(cle)
            out["remesurees"] += 1
            continue
        r = ev.remesurer_lacune(cle, mesure)
        out["remesurees"] += 1
        if r.get("etat") == ev.FERMEE_PAR_REMESURE:
            out["fermees"] += 1
            _journal("lacune FERMEE par remesure (score %s -> %s) : %s"
                     % (r.get("avant"), r.get("apres"), lac.get("question", "")[:100]))
        elif not r.get("ok"):
            out["refus"] += 1
        elif r.get("aveugle"):
            out["aveugles"] += 1
        if r.get("irresolution_proposee"):
            out["irresolution_proposee"].append(cle)
    if out["irresolution_proposee"]:
        _journal("IRRESOLUTION PROPOSEE a l'owner (jamais prononcee ici) : %s"
                 % ", ".join(out["irresolution_proposee"][:6]))
    # 2/11 (owner) : une lacune qui STAGNE derive des pistes de METHODE de son diagnostic et les lance par le workflow
    # officiel (create_job) -- la soif nourrit les investigations au lieu de seulement remesurer.
    out["pistes"] = 0
    out["enquetes_code"] = 0
    for cle, _lac in actives:
        if cle in soin_bancs:
            continue
        try:
            r = _traiter_lacune_stagnante(cle, _lac, t, enquetes_deja + out["enquetes_code"])
        except Exception as e:  # noqa: BLE001 - une lacune illisible n'arrete pas les autres, et c'est DIT
            _journal("pistes IMPOSSIBLES pour %s (%s)" % (cle, type(e).__name__))
            continue
        if r.get("voie") == "enquete_code":
            if r.get("statut") == "DEPOSEE":
                out["enquetes_code"] += 1

            continue
        if r.get("lancees"):
            out["pistes"] += r["lancees"]
            _journal("PISTES lancees (%d) pour lacune %s : %s" % (r["lancees"], cle, r.get("chaines")))
        for ref in r.get("refusees") or ():
            _journal("piste REFUSEE (%s) : %s" % (ref.get("motif"), ref.get("theme")))
    return out


def _bancs_declares() -> dict:
    """Bancs d'amelioration VALIDES (config/bancs_amelioration.json via forge_banc_amelioration)."""
    try:
        import forge_banc_amelioration as B
    except ImportError:  # muet-ok : bancs prives (config/sujets_prives.txt), absents de la distribution publique
        return {}
    return B.charger_bancs()[0]


def _dettes_ouvertes() -> list:
    """Dettes ouvertes du tableau noir (zone des dettes), texte integral, closes exclues (memes regles que l'affichage)."""
    from nokido_agent.app import forge_memoire_active as M
    from nokido_agent.app.forge_swarm_blackboard import read_zone
    faits = M._faits(read_zone(M.ZONE_DETTES)) or []
    closes = M._cles_closes_ailleurs(read_zone)
    return [{"cle": str(f.get("key") or ""), "texte": str(f.get("value") or "")} for f in faits
            if not M._est_close(str(f.get("key") or ""), str(f.get("value") or ""))
            and str(f.get("key") or "") not in closes]


def _critere_soif(lac, cle=None):
    """Critere de lacune transmis a la veille (06/12, NR test_soif_veille_porte_critere_lacune_nr) : les MEMES termes
    que lit l'instrument aval (lac["critere"]["termes"]), pour que l'ingestion ecarte ce qui ne peut pas fermer la
    lacune. Termes en chaine (« torpor AND metabolic ») : mots, operateurs retires. Aucun terme -> None."""
    termes = ((lac or {}).get("critere") or {}).get("termes")
    if isinstance(termes, str):
        termes = [t for t in re.split(r"[^\w-]+", termes) if t and t.upper() not in ("AND", "OR", "NOT", "NEAR")]
    termes = [str(t).strip() for t in (termes or []) if str(t).strip()]
    if not termes:
        return None
    return {"termes": termes, "source": "lacune:%s" % (cle or (lac or {}).get("cle") or "?")}


def _creer_veille_soif(theme: str, urls=None, critere=None, besoin_ref=None) -> str:
    """Workflow officiel des veilles (SearXNG + crawl4ai + ingestion), signe par la soif. `urls` (3/11, textes
    integraux EuropePMC) -> chaine courte crawl -> ingest -> store du meme workflow. `critere` (06/12) : critere de
    la lacune, filtre l'ingestion (titre + resume). `besoin_ref` (06/12) : la lacune, durable dans la chaine."""
    from nokido_agent.app.forge_watch_agent import create_job
    extra = {"critere": critere} if critere else {}
    if besoin_ref:
        extra["besoin_ref"] = besoin_ref
    if urls:
        return create_job(theme=theme, idea_id="soif_pistes", agent="SOIF_EPISTEMIQUE", urls=list(urls), **extra)
    return create_job(theme=theme, idea_id="soif_pistes", agent="SOIF_EPISTEMIQUE", **extra)


def _journal(msg: str) -> None:
    """Trace sur DISQUE. Sans elle, la mort de l'organe ne laisse RIEN.

    Mesure 2026-07-27 : le service etait `stopped`, heartbeat vieux de 1h51, et
    AUCUN fichier de journal n'existait dans logs/ — impossible de savoir de quoi
    il etait mort. La sortie standard d'un service supervise ne suffit pas : elle
    n'est pas conservee. Un organe qui meurt doit pouvoir dire pourquoi.
    """
    # 02/12 (NR test_soif_journal_isole_des_tests_nr) : sous pytest, aucune ecriture. Un NR qui simulait des pistes
    # (« ['wj_x' x4] ») avait laisse la DERNIERE ligne du journal reel le 30/11 : lue comme un cycle vivant. Interrupteur
    # lu a CHAQUE appel (pytest le pose par test), jamais une destination figee a l'import.
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    ligne = "%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), msg)
    # DEUX destinations, dans cet ordre. Le depot appartient au compte du
    # service ; un autre compte s'y voit REFUSER l'ecriture (mesure 2026-07-27 :
    # depuis le bac a sable, rien n'etait ecrit et le `except` avalait le refus
    # — l'instrumentation aurait ete aveugle la ou elle doit voir). C:/tmp est le
    # terrain commun lisible et inscriptible par tous les comptes : la trace y
    # survit quel que soit celui qui fait tourner l'organe.
    for p in (ROOT / "logs" / "epistemic_daemon.log", Path(r"C:/tmp/epistemic_daemon.log")):
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8", errors="replace") as fh:
                fh.write(ligne)
            return
        except OSError:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_epistemic_daemon.py', 1097, exc_info=True)
            continue  # journal indisponible ne doit JAMAIS tuer l'organe


def _veille_par_organe(q: str, cle=None, critere=None) -> dict:
    """06/12 (5e critique ChatGPT ; NR test_soif_veille_par_organe_nr) : une veille de la soif passe par le workflow
    officiel (create_job : dedup, gate de digestion, chaine durable reprise par le worker), jamais par
    veille_on_gap -> research_agent, qui cherchait HORS de l'organe (AUTO_VEILLE arme le 05/12 : 19 veilles sans job).
    `besoin_ref` = cle de la lacune, ecrite dans l'issue (journal) et dans l'enquete de la lacune."""
    # NR test_besoin_ref_durable_nr (item 4 ChatGPT) : la cle part DANS la chaine, le job revient a la lacune
    ref = {"besoin_ref": "lacune:%s" % cle} if cle else {}
    try:
        jid = _creer_veille_soif(q, critere=critere, **ref) if critere else _creer_veille_soif(q, **ref)
    except Exception as e:  # noqa: BLE001 - refus du gate ou panne : DIT par l'issue, la lacune reste ouverte
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e), "besoin_ref": cle}
    if cle:
        ev.debuter_enquete(cle, "veille", job_id=jid)
    return {"ok": True, "job_id": jid, "besoin_ref": cle}


def _issue_veille(spec) -> str:
    """Une ligne qui dit l'ISSUE d'une veille, pas son lancement : REUSSIE / SANS EFFET / ECHEC.

    MESURE 2026-09-25 16:01 : le journal disait « veille lancee » et le resultat de veille_on_gap
    etait ignore -- impossible de savoir si le traitement avait agi (REQUESTED != ACHIEVED)."""
    if not isinstance(spec, dict):
        return "ECHEC -- retour illisible (%s)" % type(spec).__name__
    if not spec.get("ok"):
        return "ECHEC -- %s" % str(spec.get("error") or "sans motif")[:160]
    if spec.get("job_id"):  # 06/12 : chaine deposee dans l'organe ; son effet se mesure a la remesure de la lacune
        return "DEPOSEE (REQUESTED, pas ACHIEVED) -- job %s, besoin %s" % (spec["job_id"], spec.get("besoin_ref"))
    r = spec.get("result") or {}
    faits = "trouvees %s, ingerees %s, synthese %s, fournisseur %s" % (
        r.get("found"), r.get("ingested"), "OK" if r.get("synthesis_ok") else "KO", r.get("llm_provider"))
    erreurs = "; ".join(str(e)[:60] for e in (r.get("search_errors") or [])[:3])
    if not r.get("ingested") and not r.get("synthesis_ok"):
        return "SANS EFFET -- %s%s" % (faits, (" | erreurs : " + erreurs) if erreurs else "")
    return "REUSSIE -- %s%s" % (faits, (" | erreurs : " + erreurs) if erreurs else "")


def _transition_blocage(etat, res):
    """(nouvel_etat, ligne|None) : le journal dit les TRANSITIONS de blocage, sans bruit.

    Un cycle qui n'examine rien parce qu'un pilier est muet ne se taisait pas moins qu'un
    cycle sans question : l'organe passait pour mort (25/09). On ecrit a l'ENTREE dans un
    blocage (ou quand la dependance en cause change), puis a la SORTIE -- rien tant que
    l'etat tient, pour ne pas noyer le journal d'une ligne toutes les 15 min."""
    if not str(res.get("examen") or "FAIT").startswith("FAIT"):
        # Cycle SANS examen (en attente, ou differe par la regulation) : il ne dit rien
        # des dependances -- ni blocage, ni deblocage. Sans ce garde, le premier cycle
        # en attente ecrivait « DEBLOQUE -- examen repris » alors qu'aucun examen
        # n'avait lieu.
        return etat, None
    ab = res.get("abstentions") or {}
    sig = ", ".join(sorted(ab)) if (not res.get("examinees") and ab) else None
    if sig == etat:
        return etat, None
    if sig:
        return sig, ("BLOQUE_PAR_DEPENDANCE %s (%d abstention(s) ce cycle) -- l'organe VIT, "
                     "il ne peut pas examiner" % (sig, sum(ab.values())))
    return None, "DEBLOQUE (etait : %s) -- examen repris" % etat


def run(interval: int, once: bool) -> int:
    conn = sqlite3.connect(db_path(), timeout=60)
    print(f"[epistemic] soif de connaissance — auto_veille={AUTO_VEILLE} cap={MAX_VEILLES_CYCLE}", flush=True)
    _journal(f"demarrage — auto_veille={AUTO_VEILLE} cap={MAX_VEILLES_CYCLE} interval={interval}")
    echecs = 0
    etat_blocage = None
    etat_examen = None
    # POULS = TICK DU COEUR (owner 18/11, « un battement de coeur n'est jamais aussi lent »). Avant : le demon battait
    # en dormant par tranches de 60 s et JAMAIS pendant un cycle -- pouls a 536 s apres un redemarrage, « lent » et
    # « mort » indiscernables. Cadence (owner 03/09) : chaque tick bat sur la periode du coeur (15-45 s) ; le travail
    # est du tous les `interval` ; l'entree en travail, la progression et l'echec sont publies a part.
    from nokido_agent.app import forge_heartbeat as _hb

    cad = _hb.Cadence("epistemic_daemon", cycle_s=max(60, interval))
    global _battre_progres
    # 02/12 : l'examen bat par question traitee (relance a 600 s sinon). Une Cadence sans `battre` (doublure de test,
    # NR test_epistemic_pouls_sur_le_coeur_nr) garde le comportement d'avant : aucun pouls intermediaire.
    _battre_progres = getattr(cad, "battre", None) or (lambda: None)
    recul_jusqu_a = 0.0   # recul croissant apres echec : ne pas marteler une dependance endormie

    while True:
        if time.time() < recul_jusqu_a or not cad.tour():
            cad.dormir()
            continue
        # GARDE DE BOUCLE : la moindre exception d'un cycle sortait de `while` et
        # TUAIT le processus — definitivement, et en silence. Or les dependances
        # de cet organe (embedder 8099, reranker 8100, Qdrant 6333) sont
        # on-demand et s'endorment sous pression RAM PAR CONCEPTION : la
        # regulation du corps pouvait donc tuer sa propre soif d'apprendre.
        # Un cycle rate est un incident, pas une raison de mourir.
        try:
            try:
                r = run_once(conn)
            finally:
                _lever_veto_examen()
            if echecs:
                _journal(f"retabli apres {echecs} cycle(s) en echec")
            echecs = 0
        except Exception as exc:  # noqa: BLE001
            import traceback as _tb

            echecs += 1
            _journal(f"cycle KO #{echecs} {type(exc).__name__}: {exc}\n{_tb.format_exc()}")
            cad.cycle_termine(ok=False, note=f"cycle KO #{echecs} ({type(exc).__name__}) — organe vivant, reprise au prochain tour")
            try:  # la connexion peut etre la victime : on la renouvelle
                conn.close()
            except Exception:  # noqa: BLE001
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'tools/forge_epistemic_daemon.py', 1183, exc_info=True)
            conn = sqlite3.connect(db_path(), timeout=60)
            if once:
                return 4
            # Recul croissant plafonne : le POULS continue de battre sur le coeur pendant le recul.
            recul_jusqu_a = time.time() + min(max(60, interval) * min(echecs, 4), 3600)
            cad.dormir()
            continue
        etat_blocage, _ligne_blocage = _transition_blocage(etat_blocage, r)
        if _ligne_blocage:
            _journal(_ligne_blocage)
        # Le journal dit chaque examen FAIT et chaque ENTREE en attente ou en report,
        # pas la repetition d'une attente toutes les 15 min.
        _ex = str(r.get("examen") or "")
        _genre = _ex.split(" ", 1)[0]
        if _ex and (_genre == "FAIT" or _genre != etat_examen):
            _journal(f"examen {_ex}")
        etat_examen = _genre or etat_examen
        cad.cycle_termine(ok=True, note=(
            f"examinees {r['examinees']} (soif intero {r.get('soif_intero', 0)}), "
            f"gaps {r['gaps']}, veilles {r['veilles']}, soin {r.get('soin', 0)}"
            + (f", BLOQUE {etat_blocage}" if etat_blocage else "")
            + (f", examen {_genre}" if _genre else "")))
        if r["examinees"] or r["gaps"]:
            print(f"[epistemic] cycle: {r}", flush=True)
            _journal(f"cycle: {r}")
        if once:
            conn.close()
            print(f"[epistemic] once: {r}", flush=True)
            return 0
        cad.dormir()


def main() -> int:
    ap = argparse.ArgumentParser(description="Soif de connaissance : detecte les gaps RAG et propose/veille")
    ap.add_argument("--interval", type=int, default=900)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--examiner", action="store_true",
                    help="demande MANUELLE d'un examen exteroceptif : pose "
                         "sandbox/soif_examen.wanted (valable 6 h) et rend la main ; "
                         "le demon l'execute a son prochain cycle")
    ap.add_argument("--irresolue", metavar="CLE", default=None,
                    help="DECISION OWNER : declarer IRRESOLUE la lacune CLE (exige --motif)")
    ap.add_argument("--motif", default="", help="motif de l'irresolution")
    ap.add_argument("--enquete-a-blanc", action="store_true",
                    help="calcule l'enquete que l'effecteur de soif confierait, l'IMPRIME (douleur, "
                         "consignes) sans rien deposer ni ecrire")
    a = ap.parse_args()
    if a.enquete_a_blanc:
        # A BLANC : aucun compteur de soin avance, aucun etat d'effecteur ecrit, rien n'est depose.
        split = _interoceptive_split(ecrire=False)
        candidats = [x for x in split["soin"] if int(x.get("cycles") or 0) >= _CHRONIC_AFTER]
        if not candidats:
            print("[epistemic] aucune douleur chronique : rien a enqueter", flush=True)
            return 0
        x = candidats[0]
        rapport = "sandbox/enquetes/%s_%s.md" % (x["sig"], time.strftime("%Y%m%d"))
        print(json.dumps({"douleur": x, "rapport": rapport, "armement": _effecteur_arme(),
                          "description": description_enquete(x, rapport)}, ensure_ascii=False, indent=1))
        return 0
    if a.irresolue:
        r = ev.declarer_irresolue(a.irresolue, par=ev.OWNER, motif=a.motif)
        print(f"[epistemic] {r}", flush=True)
        return 0 if r.get("ok") else 2
    if a.examiner:
        p = _demande_manuelle()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(time.time()), encoding="utf-8")
        print(f"[epistemic] examen demande : {p} (valable {DEMANDE_TTL_S // 3600} h, "
              f"execute au prochain cycle du demon)", flush=True)
        return 0
    return run(a.interval, a.once)


if __name__ == "__main__":
    sys.exit(main())

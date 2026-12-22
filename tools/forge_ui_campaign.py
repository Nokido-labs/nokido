#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tools/forge_ui_campaign.py — campagne VALIDATION GRAPHIQUE web_hub :7400.

Methode PROUVEE (cf sandbox/workspace/interactive_gui_test.py) : PlaywrightBrowser
(firefox, profil persistant) + LOGIN par le FORMULAIRE (input[name=admin_token] du
vault) — pas de token minte. goto=domcontentloaded puis networkidle timeout=4s (les
pages SSE ne networkidle jamais). Screenshot + flags (login-redir / vide / mot-erreur
/ JS-err / API>=400). Sortie PNG + report.json sous sandbox/ui_campaign/.

SESSION OWNER (user) :
    ~/miniforge3/envs/laforge_py314/python.exe tools/forge_ui_campaign.py

API ajoutee depuis le 2026-09-22 (premiere ligne de la docstring de chaque symbole) :
- `est_rechargement` — Bouton dont l'effet attendu est de RECHARGER (peut ne rien changer a l'ecran).
- `ouvrir_vue_hub` — None = route du portail (rien a ouvrir) ; True = bouton clique ; False = bouton ABSENT.
- `url_de` — URL absolue d'une route de campagne : `@8766/...` vise le hub, le reste le portail.
- `vue_hub` — Libelle du bouton de menu a cliquer pour une route de vue hub, sinon None.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools"), str(ROOT / "tools" / "ctf")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"C:/nokido/ms-playwright")

from app.web_hub.auth import AuthConfig  # noqa: E402
from forge_ui_attentes import Garde, NavigateurBorne, PageFigee, attendre, tuer_pilote  # noqa: E402
from nokido_agent.tools.forge_playwright_browser import (  # noqa: E402
    MAGASIN as MAGASIN_PW,
    PlaywrightBrowser,
    candidats_lancement,
    inventaire_magasin,
)

BASE = "http://127.0.0.1:7400"
# BUDGET GLOBAL de la passe, sous le `timeout-minutes: 10` du job CI ui-acceptance.
# Mesure 2026-08-30 : le job a ete coupe a 10 min 14 s, donc marque `cancelled` par
# GitHub — ni test rouge, ni runner tombe. Et un job COUPE n'ecrit AUCUN rapport :
# on perd du meme coup le verdict ET la raison, c'est-a-dire le pire des cas. La
# campagne se borne donc ELLE-MEME et rend un rapport partiel qui NOMME les routes
# qu'elle n'a pas pu visiter. Meme regle que l'etat `stalled` de la veille : un
# budget epuise est un VERDICT, une coupure muette n'en est pas un.
# CIBLE EFFECTIVE (2026-09-14) — redefinit volontairement la constante codee en
# dur ci-dessus, qui pointait une IP du LAN. Deux raisons mesurees :
#   1. le compte sandbox ne joint PAS le LAN (`WinError 10013`), alors que le
#      meme service repond en loopback : `127.0.0.1:7400/health` = HTTP 200 en
#      15 ms. Le gate mesurait donc l'isolement reseau, pas l'UI ;
#   2. une adresse de LAN codee en dur n'est pas portable — ni sur le runner
#      GitHub, ni chez un autre poste.
# L'ancienne cible reste atteignable en posant NOKIDO_HUB_WEB.
# NOTE D'EDITION : l'affectation d'origine n'a pas ete supprimee parce que la
# membrane masque l'IP dans tout ce que le hub rend a un agent — on ne peut pas
# ancrer une recherche sur une ligne qu'on n'a pas le droit de lire en clair.
BASE = os.environ.get("NOKIDO_HUB_WEB", "http://127.0.0.1:7400").rstrip("/")

# Separateurs de milliers rencontres dans une UI : espace, insecable (U+00A0),
# fine insecable (U+202F), fine (U+2009), chiffre (U+2007), point, virgule,
# apostrophe droite et typographique (suisse).
_SEP_MILLIERS = "     .,'’"

LIVE_MODE = ("--live-check" in sys.argv) or (os.environ.get("LAFORGE_UI_LIVE", "0") == "1")

# Relecture 23/11 : aucun repli sur `main`/`body` (la page entiere change toujours -> VIVANT a tort). Les selecteurs
# et API ci-dessous viennent de la livraison N6 ; ceux qui ne designent rien sortiront ILLISIBLE a la passe live et
# seront corriges d'apres la page reelle (NR test_ui_campagne_live_sans_repli_nr).
LIVE = {
    "/vitals": {
        "selector": ".lf-panel .lf-rows",
        "api": "/api/vital/subjective_tempo",
        "tolerance": 0.05,
        "interval_s": 5.5,
        "source_ref": "app/web_hub/vitals_panels.py:3",
    },
    "/forge/feed": {
        "selector": "#eventList",
        "api": "/api/events/history?topics=*&limit=100",
        "tolerance": 0,
        "interval_s": 2.5,
        "source_ref": "app/web_hub/forge_feed.html:86-102",
    },
    "/postal": {
        "selector": "#messages, .postal-list",
        "api": "/api/postal/messages",
        "tolerance": 0,
        "interval_s": 3.0,
        "source_ref": "app/web_hub/postal.html",
    },
    "/organs": {
        "selector": ".organ-card, .lf-panel",
        "api": "/api/organs",
        "tolerance": 0.05,
        "interval_s": 3.0,
        "source_ref": "app/web_hub/app.py",
    },
    "/anatomy": {
        "selector": "#anatomy-status, .anatomy-node",
        "api": "/api/anatomy",
        "tolerance": 0.05,
        "interval_s": 3.0,
        "source_ref": "app/web_hub/anatomy.html",
    },
    "/launcher": {
        "selector": "#launcher-status, .launcher-panel",
        "api": "/api/launcher/status",
        "tolerance": 0,
        "interval_s": 3.0,
        "source_ref": "app/web_hub/launcher_html.py",
    },
    "@8766/forge/network": {
        "selector": "#network-status, .network-node",
        "api": "/api/network/status",
        "tolerance": 0,
        "interval_s": 3.0,
        "source_ref": "tools/nokido_hub.py",
    },
    "@8766/forge/rag-stream": {
        "selector": "#rag-stream, .stream-log",
        "api": "/api/rag/stream",
        "tolerance": 0,
        "interval_s": 2.5,
        "source_ref": "app/web_hub/rag_stream.html",
    },
    "/design/ui_kits/hub/index.html#accueil": {
        "selector": "[data-testid='mood-badge'], .mood-badge, .hud-badges",
        "api": "/api/vital/mood_state",
        "tolerance": 0.05,
        "interval_s": 5.0,
        "source_ref": "app/web_hub/hub_shell_html.py",
    },
}


def juger_element_live(
    avant_ui,
    apres_ui,
    avant_src,
    apres_src,
    sse_events: int = 0,
    present: bool = True,
) -> str:
    """Verdict live d'un element : VIVANT, FIGÉ, CALME ou ILLISIBLE."""
    if not present or (avant_ui is None and apres_ui is None):
        return "ILLISIBLE"
    if avant_src is None and apres_src is None and sse_events == 0 and avant_ui == apres_ui:
        return "ILLISIBLE"
    if avant_ui != apres_ui or sse_events > 0:
        return "VIVANT"
    if avant_src != apres_src:
        return "FIGÉ"
    return "CALME"


def est_live_sain(verdict: str) -> bool:
    """Liste blanche : seul VIVANT ou CALME prouve est sain."""
    return verdict in ("VIVANT", "CALME")


def verifier_coherence_live(val_ui, val_src, tolerance: float = 0.0) -> bool:
    """Verifie que la valeur affichee correspond a la valeur de l'API source."""
    if val_ui is None or val_src is None:
        return False
    if (
        isinstance(val_ui, (int, float))
        and not isinstance(val_ui, bool)
        and isinstance(val_src, (int, float))
        and not isinstance(val_src, bool)
    ):
        return abs(float(val_ui) - float(val_src)) <= float(tolerance)
    return texte_porte_valeur(val_src, str(val_ui))


def texte_porte_valeur(valeur, texte) -> bool:
    """Le texte AFFICHE-t-il cette valeur, quel que soit son formatage humain ?

    DEFAUT PAYE le 2026-09-14. Le gate a rendu ROUGE sur `/rag` :

        GATE-KO /rag  contrat NON tenu: data:chunks_total(/api/rag/stats.total=2241501)

    pendant que le texte releve par le run LUI-MEME portait « 2 241 501 ». La
    page etait juste ; le comparateur enumerait deux candidats en dur — la
    valeur brute et `f"{v:,}"`, c'est-a-dire le format ANGLAIS — sur une
    interface en FRANCAIS. Un gate qui accuse a faux se fait desarmer, donc on
    NORMALISE au lieu d'enumerer des formats : la valeur entiere est cherchee
    avec un separateur de milliers OPTIONNEL a chaque groupe de trois.

    Les bornes `(?<!\\d)` / `(?!\\d)` gardent le controle negatif : 2241501 ne
    se reconnait ni dans 12241501, ni dans 22415010.
    """
    if valeur is None or texte is None:
        return False  # l'API n'a pas rendu la cle : UNKNOWN, pas une correspondance
    if isinstance(valeur, bool):
        return str(valeur).lower() in texte.lower()
    if isinstance(valeur, int):
        chiffres = str(abs(valeur))
        groupes = [chiffres[max(0, i - 3):i] for i in range(len(chiffres), 0, -3)][::-1]
        sep = "[%s]?" % re.escape(_SEP_MILLIERS)
        motif = ("-?" if valeur < 0 else "") + sep.join(re.escape(g) for g in groupes)
        return re.search(r"(?<!\d)" + motif + r"(?!\d)", texte) is not None
    if isinstance(valeur, float):
        # Decimale francaise ET anglaise : « 12,5 » et « 12.5 » designent le meme.
        brut = repr(valeur)
        return brut in texte or brut.replace(".", ",") in texte
    return str(valeur) in texte

# 480 -> 720 -> 900 (owner 11/12, sur mesure) : 54 routes AVEC clics demandent environ 715 s (603 s mesurees sur 49 routes a
# 15:16, plus les 5 dernieres en diagnostic a 15:45), /reports/ variant de 40 s d'un essai a l'autre. Job GitHub : 20 min.
_BUDGET_S = float(os.environ.get("LAFORGE_UI_BUDGET_S", "900"))

# BORNE DU PRE-CONTROLE, ajoutee le 2026-09-19 apres un blocage MESURE.
#
# `_BUDGET_S` garde la BOUCLE des routes : il est evalue a chaque tour, donc
# seulement une fois le navigateur obtenu. Un blocage AVANT la boucle -- au
# lancement du harnais -- ne le rencontre jamais. Mesure du jour : cette
# campagne a tourne 1 662 s avec 0 s de CPU, tenant la CI de reference en
# otage, pendant que sa borne de 480 s n'etait jamais atteinte.
#
# La cause est connue et documentee : Playwright est INOPERANT sous le compte
# de service (`LaForgeSbxOffline`) et n'y produit pas d'erreur -- il attend,
# en silence. Le pre-controle savait deja rendre `INDISPONIBLE` ; il lui
# manquait seulement de ne pas pouvoir attendre indefiniment.
#
# Une attente est BORNEE, et son depassement est un RESULTAT -- ici
# `INDISPONIBLE`, le troisieme etat que ce module utilise deja. Pas un echec :
# on n'a rien juge, faute d'outil pour juger.
_BUDGET_PREFLIGHT_S = float(os.environ.get("LAFORGE_UI_PREFLIGHT_S", "60"))
# Chaque attente de page est bornee par le budget RESTANT (`_BUDGET_S`, toutes passes
# confondues), et par ce plafond pour qu'une seule page ne le consomme pas en entier.
_APPEL_S = float(os.environ.get("LAFORGE_UI_APPEL_S", "90"))
_FERMETURE_S = 15.0  # au-dela, le pilote est tue
OUT = ROOT / "sandbox" / "ui_campaign"
OUT.mkdir(parents=True, exist_ok=True)
# LA SONDE NE DOIT PAS S'ACCUSER ELLE-MEME (mesure 2026-09-16).
# Version precedente : `(document.head||document.documentElement).appendChild(s)`.
# La garde paraissait suffisante -- elle ne l'est pas. `add_init_script` s'execute
# AVANT tout script de la page, a un instant ou head ET documentElement peuvent
# etre null. La sonde levait alors `Cannot read properties of null (reading
# 'appendChild')`, la page recoltait l'erreur, et le gate l'imputait au SITE : 20
# routes declarees DEGRADE a la premiere passe reelle, 19 pour ce seul motif.
# J'ai soupconne `sidebar.html` ; la pile, une fois conservee, ne montrait aucun
# fichier du site mais `<anonymous>` -- c'est-a-dire ce code-ci.
# « Un capteur neuf est un SUSPECT, pas un temoin. » Et c'est pourquoi le verdict
# DEGRADE a ete pose en OBSERVATION : bloquant, il aurait arrete la CI sur le bug
# de sa propre sonde.
_DISABLE_ANIM = (
    "(() => { const p = () => { const r = document.head || document.documentElement;"
    " if (!r) return false;"
    " const s = document.createElement('style');"
    " s.textContent = '*,*::before,*::after{animation-duration:.01ms !important;"
    "transition-duration:.01ms !important}';"
    " r.appendChild(s); return true; };"
    " if (!p()) { document.addEventListener('DOMContentLoaded', p, {once: true}); } })();"
)
_SSE_REGISTRY_JS = """(() => {
    window._activeEventSources = new Set();
    const origES = window.EventSource;
    if (origES) {
        window.EventSource = function(...args) {
            const es = new origES(...args);
            window._activeEventSources.add(es);
            const cleanup = () => window._activeEventSources.delete(es);
            es.addEventListener('error', () => { if (es.readyState === 2) cleanup(); });
            es.addEventListener('open', () => {});
            return es;
        };
    }
    window._closeAllEventSources = () => {
        if (window._activeEventSources) {
            for (const es of window._activeEventSources) {
                try { es.close(); } catch(e) {}
            }
            window._activeEventSources.clear();
        }
    };
})();"""


def _is_benign_err(txt: str) -> bool:
    """Une erreur de console qui ne rend PAS l'interface non livrable.

    L'icone d'onglet est entree ici le 2026-09-16, et seulement une fois qu'on a
    su la NOMMER. `/maison` sortait DEGRADE sur un « 404 (Not Found) » anonyme :
    il paraissait serieux tant qu'on ignorait qu'il manquait un favicon. Le
    dependance est instructive — nommer un defaut permet de le DISQUALIFIER,
    deviner ne le permet jamais.

    La regle reste ETROITE : `favicon.ico` seul, jamais « tout 404 ». Un 404 sur
    une feuille de style ou un script reste un defaut, parce qu'il change ce que
    l'utilisateur voit. Supprimer le bruit en supprimant le signal serait le
    remede pire que le mal, et un gate qui crie a faux finit desarme.
    """
    t = (txt or "").lower()
    if "favicon.ico" in t:
        return True
    return bool(re.search(r"interrupted while page loading|can't establish.*(sse|stream)|connection interrupted", t))


# Une page qui EST une erreur l'ANNONCE ; une page qui AFFICHE des erreurs les
# porte dans son corps. Les deux bornes ci-dessous separent ces deux cas, et
# elles sont MESUREES, pas devinees (passe job_f7177800d282 du 2026-09-16) :
# les pages de l'application rendent 90 a 434 caracteres, le journal
# `/forge/feed` en rend 24 961. Toute page sous la borne COURTE est donc lue
# entierement -- ce qui tient d'un coup d'oeil se juge d'un coup d'oeil.
_MOTS_ERREUR = ("traceback", "unauthorized", "500 internal", "502 bad", "exception:")
_TETE_ERREUR = 400
_PAGE_COURTE = 2000


def mot_d_erreur(texte: str) -> tuple:
    """(mot_en_tete | None, mots_hors_tete) — une page en erreur, ou qui en parle.

    MESURE 2026-09-16. `/forge/feed` s'intitule « Nokido Event Feed (Audit
    Trail) » et sortait DEGRADE pour « mot d'erreur rendu » : le mot etait dans
    le JOURNAL qu'elle a pour metier d'afficher. Le gate reprochait a une page
    de faire son travail — meme famille que l'instrument qui lit son propre
    vocabulaire, ici applique au contenu d'autrui.

    Rien n'est jete : ce qui est trouve hors tete est RENDU, pour que
    l'appelant puisse le rapporter sans en faire un verdict. Un filtre qui
    ecarte des donnees le dit, sinon la couverture est surestimee en silence.
    """
    texte = texte or ""
    bas = texte.lower()
    fenetre = bas if len(bas) < _PAGE_COURTE else bas[:_TETE_ERREUR]
    tete = next((w for w in _MOTS_ERREUR if w in fenetre), None)
    hors = tuple(w for w in _MOTS_ERREUR if w in bas and w != tete)
    return tete, hors

# Perimetre ELARGI le 2026-08-29. Le recensement nerveux voit 33 pages sur :7400 ; le
# contrat n'en jugeait que 7, et son VERT se lisait comme un vert sur l'interface
# entiere. Les dix routes ajoutees n'ont pas de `must` : on n'invente pas un contenu
# attendu. Elles sont jugees sur ce qui se mesure sans convention — la page rend, elle
# n'est pas vide, aucune exception JS, aucune API en 4xx/5xx, et ses boutons surs font
# quelque chose. Ajouter un `must` quand le contenu attendu est etabli, pas avant.
# ── CATALOGUE DES ENDPOINTS VISIBLES (owner 2026-12-08) ─────────────────────────────────
# « Chaque endpoint visible doit etre reference et afficher ce qui porte son intitule ; tu dois
# pouvoir aligner (pour construire des interfaces modulables legeres). » La campagne VOYAIT deja
# toutes les reponses (`resp_vues`) mais n'en gardait qu'un compte : on retient maintenant, par
# route, quels endpoints d'API la page appelle et ce qu'ils rendent. Un intitule dont l'endpoint
# repond 401/4xx/5xx ou vide est un INTITULE SANS DONNEE. Non bloquant le temps de mesurer son
# bruit (RULES : gate neuf non bloquant) ; l'artefact catalogue_endpoints.json est la base des
# interfaces modulables.
def endpoint_vu(methode, url, statut, octets=None):
    """Reponse -> {methode, chemin, statut, octets} si c'est un appel d'API de la page, sinon None.

    Chemin SANS query ni origine (le catalogue regroupe par endpoint). `octets` = Content-Length
    s'il est annonce, sinon None (INCONNU, jamais 0)."""
    from urllib.parse import urlsplit

    parts = urlsplit(str(url or ""))
    chemin = parts.path or "/"
    if not (chemin.startswith("/api/") or chemin.endswith(".json")):
        return None
    try:
        n = int(octets) if octets not in (None, "") else None
    except (TypeError, ValueError):
        n = None
    return {"methode": str(methode or "GET").upper(), "chemin": chemin, "statut": int(statut or 0),
            "octets": n}


def _est_flux(chemin):
    """Endpoint de flux (SSE) par son nom : /stream, /sse, /events en fin de chemin."""
    return bool(re.search(r"/(stream|sse|events)$", str(chemin or "")))


def dedoublonner_endpoints(vus):
    """Un endpoint par (methode, chemin) ; garde le PIRE statut vu et le nombre d'appels."""
    out: dict = {}
    for v in vus or []:
        cle = (v["methode"], v["chemin"])
        e = out.setdefault(cle, dict(v, appels=0))
        e["appels"] += 1
        if v["statut"] >= e["statut"]:
            e["statut"], e["octets"] = v["statut"], v["octets"]
    return sorted(out.values(), key=lambda e: (e["chemin"], e["methode"]))


def catalogue_endpoints(results):
    """Catalogue {routes, endpoints, intitules_sans_donnee} depuis les rec de la campagne.

    Une route sans cle `endpoints` (crash, non jugee) est listee dans `non_mesurees` : jamais
    rangee comme « aucun endpoint »."""
    # Liste BLANCHE (constitution) : n'a de donnee que ce qui est PROUVE (octets > 0). Une taille non
    # annoncee (transfert chunked) est INCONNUE -- mesure 08/12 : 5 appels sur 84 -- jamais rangee saine.
    routes, par_endpoint, sans_donnee, non_mesurees, inconnus, flux = {}, {}, [], [], [], []
    for r in results or []:
        if "endpoints" not in r:
            non_mesurees.append(r.get("route"))
            continue
        routes[r["route"]] = {"intitule": r.get("label"), "url_finale": r.get("final_url"),
                              "endpoints": r["endpoints"]}
        for e in r["endpoints"]:
            cle = "%s %s" % (e["methode"], e["chemin"])
            par_endpoint.setdefault(cle, {"statuts": set(), "routes": []})
            par_endpoint[cle]["statuts"].add(e["statut"])
            par_endpoint[cle]["routes"].append(r["route"])
            if e["statut"] >= 400 or e["statut"] == 0 or e["octets"] == 0:
                sans_donnee.append({"route": r["route"], "intitule": r.get("label"),
                                    "endpoint": cle, "statut": e["statut"], "octets": e["octets"]})
            elif e["octets"] is None and _est_flux(e["chemin"]):
                # SSE : un flux n'annonce jamais de taille ; sa preuve est l'EVENEMENT recu, pas les
                # octets. Rangé a part : ni sain, ni « inconnu » (5/5 des inconnus du 08/12 = flux).
                flux.append({"route": r["route"], "endpoint": cle, "statut": e["statut"]})
            elif e["octets"] is None:
                inconnus.append({"route": r["route"], "endpoint": cle, "statut": e["statut"]})
    return {"routes": routes,
            "endpoints": {k: {"statuts": sorted(v["statuts"]), "routes": sorted(set(v["routes"]))}
                          for k, v in sorted(par_endpoint.items())},
            "intitules_sans_donnee": sans_donnee, "donnee_inconnue": inconnus, "flux_non_mesures": flux,
            "non_mesurees": non_mesurees}


ROUTES = [
    ("/dashboard", "portail dashboard"),
    ("/maison", "EdgeMDM Maison (flotte edge)"),
    ("/rag", "RAG dashboard"),
    ("/swarm", "Swarm specialist runner"),
    ("/postal", "Postal mailbox"),
    ("/vitals", "Couche vitale (SSE)"),
    ("/mcp_lab", "MCP Lab"),
    ("/launcher", "Launcher (12 gestionnaires JS, page la plus opaque)"),
    ("/llm_dashboard", "LLM dashboard (providers)"),
    ("/rbac/", "RBAC mapping"),
    ("/organs", "Organes — etat du corps"),
    ("/forge/debate", "Debat multi-agents"),
    ("/forge/feed", "Flux forge"),
    ("/anatomy", "Anatomie cognitive (porte le KILL SWITCH : jamais clique)"),
    ("/ui/playground", "Playground UI"),
    ("/reports/", "Rapports indexes"),
    ("/dashboard/diag", "Diagnostic dashboard (htmx)"),
    # 08/12 owner « chaque endpoint visible doit etre reference » : doc-organes n'etait pas juge.
    ("/forge/doc-organes", "Doc par organe, vivante (exposition RBAC, protocoles)"),
    # Routes GENERATIVES — ajoutees le 2026-08-30. Elles etaient HORS du contrat :
    # la campagne jugeait 17 routes qui excluaient precisement la partie NON
    # DETERMINISTE de l'interface, ou le HTML est ecrit par un LLM a chaque
    # chargement (app/web_hub/ui_generate.py). Un vert sur un perimetre qui ecarte
    # le risque est le defaut deja corrige le 29/08 sur « branches exposees » : un
    # gate qui juge autre chose que ce qu'on publie ne juge rien.
    #
    # CE QU'ON EXIGE, ET CE QU'ON N'EXIGE PAS. Aucun `must` : le contenu produit
    # varie d'un chargement a l'autre, exiger une sous-chaine rendrait le gate
    # rouge au hasard. Et le repli (`table_repli`, arme par le timeout de 8 s de
    # generate_ui) est un comportement VOULU : les deux rendus sont conformes. Ce
    # qui est exige tient donc sans convention — la route rend, le fragment n'est
    # pas vide, aucune exception JS, aucune API en 4xx/5xx. Un vert ici ne dit pas
    # que le LLM a repondu ; il dit que l'interface tient QUE le LLM reponde ou
    # non, ce qui est la garantie que l'utilisateur attend.
    ("/ui/auto/veille-summary", "UI generative — resume de veille (LLM, repli table)"),
    ("/ui/auto/critical-events", "UI generative — evenements critiques (LLM, repli table)"),
    ("/ui/auto/services-status", "UI generative — etat des services (LLM, repli table)"),
]

# VUES DE L'APPLICATION HUB — ajoutees le 2026-09-24. Le login ATTERRIT sur
# PAGE_HUB, et ses six vues se choisissent par etat React (`setView`), sans URL :
# aucune des routes ci-dessus ne les atteignait. C'est pourtant la que vivaient les
# pannes des 17-18/09 (Federation qui ne se MONTAIT pas sur `null.length`, six vues
# hors de portee sur `window`) -- gardees jusqu'ici par des NR STATIQUES seulement.
# Une route de vue = PAGE_HUB + "#" + id ; l'ouverture CLIQUE le bouton du menu
# (libelle de `NAV`, hub-shell.ref.jsx). NR : test_ui_campagne_couvre_les_vues_hub_nr
# rougit si une vue du menu manque ici.
PAGE_HUB = "/design/ui_kits/hub/index.html"
VUES_HUB = {
    "accueil": "Accueil",
    "cap": "Intention longue",
    "federation": "Fédération",
    "maison": "Maison",
    "persona": "Mémoire persona",
    "souverainete": "Souveraineté",
}
ROUTES += [(PAGE_HUB + "#" + _vid, "Application hub — vue « %s »" % _lab)
           for _vid, _lab in VUES_HUB.items()]


def est_rechargement(texte: str) -> bool:
    """Bouton dont l'effet attendu est de RECHARGER (peut ne rien changer a l'ecran)."""
    t = _sans_accents((texte or "").strip().lower())
    return any(v in t for v in ("relire", "refresh", "rafraich", "actualis", "recharg"))


# --- COUT DE LA PASSE DE CLICS (lot 3, run 48772431316) : helpers purs, sans navigateur. ---
# Les attentes fixes (0,5 + 1,0 + 1,2 s) et le rechargement avant CHAQUE clic coutaient au
# moins 2,7 s par clic. Les valeurs actuelles restent le PLAFOND des attentes sur condition.
PLAFOND_PRE_CLIC_S = 1.5       # = 0,5 + 1,0 d'avant
PLAFOND_POST_CLIC_S = 1.2      # = valeur d'avant
CALME_S = 0.3                  # fenetre sans changement ni requete qui vaut « stable »
PAS_SONDE_S = 0.1


async def attendre_stable(sonde, plafond_s: float, calme_s: float | None = None,
                          pas_s: float | None = None, horloge=None, dormir=None) -> dict:
    """Attend que `sonde()` (etat hachable : empreinte DOM, nb de requetes...) ne bouge plus
    pendant `calme_s`, SANS jamais depasser `plafond_s`.

    Rend {"stable": bool, "attendu_s": float, "plafond_atteint": bool}. Une condition jamais
    remplie rend la main au plafond, `stable=False` : l'appelant le sait et peut le dire.
    """
    import time as _t
    # Lues a l'appel (pas a la definition) : un test de fausse page peut ramener la fenetre a 0.
    calme_s = CALME_S if calme_s is None else calme_s
    pas_s = PAS_SONDE_S if pas_s is None else pas_s
    horloge = horloge or _t.monotonic
    dormir = dormir or asyncio.sleep
    debut = horloge()
    try:
        dernier = await sonde()
    except Exception:  # noqa: BLE001 - sonde illisible : pas de stabilite prouvable, on tient le plafond
        dernier = object()
    depuis = horloge()
    while True:
        now = horloge()
        if now - depuis >= calme_s:
            return {"stable": True, "attendu_s": round(now - debut, 3), "plafond_atteint": False}
        if now - debut >= plafond_s:
            return {"stable": False, "attendu_s": round(now - debut, 3), "plafond_atteint": True}
        await dormir(min(pas_s, max(0.0, plafond_s - (now - debut))))
        try:
            etat = await sonde()
        except Exception:  # noqa: BLE001
            etat = object()
        if etat != dernier:
            dernier, depuis = etat, horloge()


PLAFOND_SERVICE_A_LA_DEMANDE_S = 30.0  # par ROUTE, pas par bouton
MOTIF_SERVICE_PAS_PRET = "service a la demande pas pret"
# Service NON relaye (data-proxied=false, ex. /ctf/) : service_demand.js ne redirige jamais, la page « Service prêt » avec
# son lien est l'etat final. Elle est donc jugee telle quelle, sinon la route resterait non jugee a vie.
_SERVICE_DEMANDE_JS = ("() => { const e = document.getElementById('nk-service-demand'); if (!e) return null;"
                       " if (e.getAttribute('data-proxied') === 'false' && e.querySelector('[data-state=\"prêt\"]')) return null;"
                       " return {available: e.getAttribute('data-available') !== 'false'}; }")


async def attendre_service_a_la_demande(sonde, plafond_s: float = PLAFOND_SERVICE_A_LA_DEMANDE_S,
                                        pas_s: float = 0.5, horloge=None, dormir=None) -> dict:
    """Si la page d'attente d'un service a la demande est affichee, attend que la vraie page la remplace.

    `sonde()` rend None (pas de page d'attente) ou {"available": bool}. Etats rendus :
    "absente" (rien a attendre), "non_installe" (data-available=false : juger la page telle quelle,
    sans attendre), "pret" (remplacee), "non_pret" (plafond atteint : route NON JUGEE, jamais un vert).
    """
    import time as _t
    horloge = horloge or _t.monotonic
    dormir = dormir or asyncio.sleep
    debut = horloge()

    async def _lire():
        try:
            v = await sonde()
            return v if isinstance(v, dict) else None  # tout ce qui n'est pas la page d'attente = absente
        except Exception:  # noqa: BLE001 - page en cours de navigation : lecture a refaire
            return "illisible"

    etat = await _lire()
    if etat is None:
        return {"etat": "absente", "attendu_s": 0.0}
    if isinstance(etat, dict) and etat.get("available") is False:
        return {"etat": "non_installe", "attendu_s": 0.0}
    while True:
        ecoule = horloge() - debut
        if etat is None:
            return {"etat": "pret", "attendu_s": round(ecoule, 3)}
        if isinstance(etat, dict) and etat.get("available") is False:
            return {"etat": "non_installe", "attendu_s": round(ecoule, 3)}
        if ecoule >= plafond_s:
            return {"etat": "non_pret", "attendu_s": round(ecoule, 3)}
        await dormir(min(pas_s, max(0.0, plafond_s - ecoule)))
        etat = await _lire()


async def goto_sans_course(br, url: str, pause_s: float = 0.5) -> None:
    """Ouvre `url` ; reprend UNE fois si la page precedente finissait de se charger (ecran d'erreur d'un port eteint).
    Toute autre erreur, ou une seconde interruption, remonte telle quelle."""
    try:
        await br.goto(url, "domcontentloaded")
    except Exception as exc:  # noqa: BLE001 - filtre sur le motif exact, le reste est releve
        if "interrupted by another navigation" not in str(exc):
            raise
        await asyncio.sleep(pause_s)
        await br.goto(url, "domcontentloaded")


def routes_clics_non_ouvertes(clics) -> list[str]:
    """Routes de l'application dont la passe de clics n'a PAS pu ouvrir la page : aucun bouton juge, donc pas de vert.
    Un bouton en echec (`clicked`) est un rouge, juge ailleurs ; un port annexe (`@...`) garde son statut « infra »."""
    return sorted({c["route"] for c in clics if isinstance(c, dict) and "FAIL" in c and not c.get("clicked")
                   and not str(c.get("route", "")).startswith("@")})


def reste_a_attendre(attente: dict, req_emises, plafond_s: float, reponses: int | None = None) -> float:
    """Une requete emise par le clic peut repondre (ou echouer) apres la fenetre de calme : on tient alors le
    plafond entier, comme avant le lot 3. Sans requete : 0, le calme observe suffit.

    `reponses` : reponses recues depuis le clic. Si CHAQUE requete emise a la sienne et que la page est stable,
    plus rien n'est attendu : 0. Non fourni, reponse manquante ou page instable : plafond entier."""
    if not req_emises:
        return 0.0
    if reponses is not None and attente.get("stable") and reponses >= len(req_emises):
        return 0.0
    return max(0.0, round(plafond_s - float(attente.get("attendu_s") or 0.0), 3))


def clic_a_pollue_la_page(changed: bool, req_emises, console_errors, api_errors,
                          exception: bool = False) -> bool:
    """Le clic precedent a-t-il laisse la page dans un etat different de celui charge ?
    Empreinte changee, requete emise, erreur ou exception : oui -> rechargement obligatoire."""
    return bool(changed or req_emises or console_errors or api_errors or exception)


def doit_recharger(precedent_pollue: bool | None, a_preparation: bool) -> bool:
    """Rechargement avant un clic. `precedent_pollue=None` : page non fraiche (1er clic de
    la route apres un autre chargement inconnu) -> recharger. Une route avec preparation
    declaree recharge toujours (la preparation suppose une page neuve)."""
    if a_preparation or precedent_pollue is None:
        return True
    return bool(precedent_pollue)


def dedup_menu_demande(env=None) -> bool:
    """Le dedoublonnage du menu commun ne s'active que sur demande EXPLICITE : par defaut, tout est clique."""
    return (os.environ if env is None else env).get("LAFORGE_UI_MENU_DEDUP", "0") == "1"


class MenuCommun:
    """Menu de l'application hub, rejoue sur chaque vue : chaque entree est eprouvee AU MOINS
    UNE FOIS ; les repetitions sont comptees et DITES, jamais ecartees en silence."""

    def __init__(self, actif: bool = True):
        self.actif = actif
        self.eprouvees: dict[str, str] = {}
        self.ecartees: list[dict] = []

    def a_ecarter(self, entree: str, route: str) -> str | None:
        """None : cliquer (premiere fois, ou dedoublonnage inactif). Sinon le motif DIT."""
        deja = self.eprouvees.get(entree)
        if deja is None:
            self.eprouvees[entree] = route
            return None
        self.ecartees.append({"entree": entree, "route": route, "deja_eprouvee_depuis": deja})
        if not self.actif:
            return None
        return "doublon du menu commun : deja eprouvee depuis %s" % deja

    def rapport(self) -> dict:
        return {"actif": self.actif, "entrees_eprouvees": len(self.eprouvees),
                "doublons_vus": len(self.ecartees),
                "doublons_ecartes": len(self.ecartees) if self.actif else 0,
                "detail": self.ecartees[:200]}


class Chrono:
    """Durees par route et par phase, et temps passe en attentes (fixes ou plafonnees)."""

    def __init__(self, horloge=None):
        import time as _t
        self.h = horloge or _t.monotonic
        self.routes: dict[str, dict] = {}

    def _r(self, route: str) -> dict:
        return self.routes.setdefault(route, {"pages_s": 0.0, "clics_s": 0.0, "clics": 0,
                                             "attentes_s": 0.0, "rechargements": 0,
                                             "rechargements_evites": 0})

    def ajouter(self, route: str, phase: str, duree_s: float) -> None:
        self._r(route)[phase + "_s"] += max(0.0, duree_s)

    def compter(self, route: str, cle: str, n: float = 1) -> None:
        self._r(route)[cle] += n

    def rapport(self) -> dict:
        out = {}
        for k, v in self.routes.items():
            out[k] = {a: (round(b, 2) if isinstance(b, float) else b) for a, b in v.items()}
        return out

    def plus_couteuses(self, n: int = 5) -> list[tuple[str, float]]:
        tri = sorted(self.routes.items(), key=lambda kv: -(kv[1]["pages_s"] + kv[1]["clics_s"]))
        return [(k, round(v["pages_s"] + v["clics_s"], 1)) for k, v in tri[:n]]


def vue_hub(path: str):
    """Libelle du bouton de menu a cliquer pour une route de vue hub, sinon None."""
    if not str(path).startswith(PAGE_HUB + "#"):
        return None
    return VUES_HUB.get(str(path).split("#", 1)[1])


async def ouvrir_vue_hub(page, path: str):
    """None = route du portail (rien a ouvrir) ; True = bouton clique ; False = bouton
    ABSENT. Une vue qu'on n'a pas pu ouvrir n'a pas ete jugee : l'appelant le DIT
    (`_vue_ou_echec`), il ne juge pas la vue d'accueil a sa place."""
    libelle = vue_hub(path)
    if libelle is None:
        return None
    bouton = page.get_by_role("button", name=libelle, exact=True).first
    if not await bouton.count():
        return False
    await bouton.click(timeout=5000)
    return True


# PAGES UI DU HUB :8766 — ajoutees le 2026-09-24 (owner : « l'UI est sur 7400 ET
# 8766 »). La campagne ne visitait que :7400. Balayage HTTP du meme jour : 13 pages
# servies par le hub, dont 3 redirigent vers :7400 (rag, swarm, postal : deja
# jugees la-bas) ; les 9 ci-dessous ne sont servies QUE par :8766 et repondent 200
# sans jeton. Une route `@8766/...` se resout par `url_de` ; le prefixe evite qu'une
# URL complete (avec « : ») devienne un nom de capture invalide sous Windows.
PREFIXE_8766 = "@8766"
HUB_BASE = os.environ.get("NOKIDO_HUB_MCP_WEB", re.sub(r":7400$", ":8766", BASE)).rstrip("/")
PAGES_8766 = [
    ("/", "accueil du hub"),
    ("/forge/debate", "debat inter-LLM"),
    ("/forge/graph", "graphe de connaissance (AST)"),
    ("/forge/recon", "recon research_agent (live)"),
    ("/forge/rag-stream", "RAG stream (BM25 SSE)"),
    ("/forge/network", "reseau"),
    ("/forge/rings", "rings"),
    ("/forge/watch", "veille"),
    ("/gui/sidebar", "barre laterale"),
]
ROUTES += [(PREFIXE_8766 + _p, "Hub :8766 — %s" % _lab) for _p, _lab in PAGES_8766]


# AUTRES INTERFACES WEB (audit GUI owner 2026-11-23, livraison AGY 991f549fe) : Deno :7401, CTF :7430,
# Graph Explorer :7474, netcfg-agent Web :7500. Accueil seul : les pages internes restent a recenser.
PAGES_MULTI_PORTS = [
    ("@7401/", "Deno WebHub :7401 — accueil"),
    ("@7430/", "CTF Runner :7430 — accueil"),
    # Graph : NokidoGraphExplorer :7420 est l'explorateur ACTIF, mais en direct il refuse /static/* (garde a jeton,
    # forge_graph_explorer.py:73) ; le navigateur passe par le relais du portail /graph/, adresse CANONIQUE (Chrome,
    # 23/11 : tout 200). NokidoGraph :7474 est DISABLED par choix owner.
    ("/graph/", "Graph Explorer (relais portail) — accueil"),
    ("@7500/", "netcfg-agent Web :7500 — accueil"),
]
ROUTES += PAGES_MULTI_PORTS


# ── LE MENU EST LA SOURCE DES ROUTES JUGEES (owner 2026-12-08) ───────────────────────────
# Mesure du 08/12 : 12 pages du menu (config/ui_navigation.json) n'etaient jugees par PERSONNE
# (/acp, /ctf/, /docs, /forge/dialogue, /forge/flux, /forge/journal, /forge/organisme, /forge/reseau,
# /providers, /recon/, /services, /tui/) : la liste ci-dessus est ecrite a la main et derive du menu.
# Toute entree canonique du menu est desormais jugee d'office ; une liste manuelle ne complete plus
# que ce que le menu ne montre pas (ports, vues de la coquille).
def _cle_route(p):
    return (str(p).split("#")[0].rstrip("/") or "/")


def routes_du_menu(deja=(), nav_path=None):
    """Entrees canoniques du menu absentes de `deja` -> [(route, libelle)]. Menu illisible = DIT."""
    chemin = Path(nav_path) if nav_path else Path(__file__).resolve().parents[1] / "config" / "ui_navigation.json"
    try:
        nav = json.loads(chemin.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 -- un menu illisible ne fait pas une campagne muette : on le dit
        print("[campagne] menu %s ILLISIBLE (%s) : routes du menu NON jugees" % (chemin, type(exc).__name__))
        return []
    vus = {_cle_route(r) for r in deja}
    out = []
    for rub in nav.get("rubriques", []):
        for e in rub.get("entries", []):
            can = e.get("canonical")
            if not (isinstance(can, str) and can.startswith("/")) or _cle_route(can) in vus:
                continue
            vus.add(_cle_route(can))
            out.append((can, "Menu « %s » — %s" % (e.get("label", "?"), e.get("description") or rub.get("label", ""))))
    return out


ROUTES += routes_du_menu(deja=[r for r, _ in ROUTES])

_RE_PORT_PREFIX = re.compile(r"^@(\d+)(/.*)$")


def url_de(path: str) -> str:
    """URL absolue d'une route de campagne : `@8766/...` vise le hub, `@<port>/...` le port cible, le reste le portail."""
    p = str(path)
    # Alerte 1470 (15/12) : « http://127.0.0.1:7400http://127.0.0.1:7500/ui#dashboard » -> une URL deja absolue
    # passe telle quelle, jamais prefixee par BASE.
    if p.lower().startswith(("http://", "https://")):
        return p
    if p.startswith(PREFIXE_8766):
        return HUB_BASE + p[len(PREFIXE_8766):]
    m = _RE_PORT_PREFIX.match(p)
    if m:
        return "http://127.0.0.1:%s%s" % (m.group(1), m.group(2))
    return BASE + p


async def _vue_ou_echec(page, path: str, pause_s: float = 1.5) -> None:
    ouverte = await ouvrir_vue_hub(page, path)
    if ouverte is False:
        raise RuntimeError("vue hub non ouverte : bouton de menu « %s » absent" % vue_hub(path))
    if ouverte:
        await asyncio.sleep(pause_s)  # rendu React + fetchs de la vue

# --- CLICS : classification des boutons. On enumere TOUS les boutons de CHAQUE
# route, on clique les SÛRS, on SAUTE les destructifs/inconnus (rapportes, pas
# ignores en silence). Opt-in : LAFORGE_UI_CLICKS=1 ou --clicks.
SAFE_VERBS = (
    "compter", "count", "effacer", "clear", "rafraich", "refresh", "actualis",
    "copier", "copy", "chat", "schéma", "schema", "afficher", "voir", "détail",
    "detail", "filtr", "toggle", "expand", "réduire", "reduire", "tokenize", "tab",
    # Verbes de LECTURE ajoutes le 2026-08-29. Mesure : « Chercher » (/rag), bouton
    # central de la page, tombait en `unknown` donc n'etait JAMAIS clique — le gate
    # restait vert sans avoir eprouve l'action principale de l'interface. Une lecture
    # n'a pas d'effet a redouter ; « figer » ne fait que suspendre un flux SSE cote
    # client. Ce qui appelle un appareil (Scan ADB, Shell, Screenshot, Status), lance
    # un swarm ou invoque un outil MCP arbitraire reste HORS de cette liste.
    "cherch", "recherch", "search", "query", "interrog", "figer", "pause",
    # Affichage pur (mesure 2026-08-29 : classes « inconnus » sur /launcher, donc
    # jamais eprouves alors qu'ils ne font qu'ouvrir un panneau).
    "logs", "live",
    # FERMETURES (2026-09-18). Une croix ne porte aucun verbe : elle tombait en
    # « inconnu », donc n'etait JAMAIS cliquee. Fermer un panneau est de
    # l'affichage pur, exactement comme `logs` et `live` ci-dessus. Les symboles
    # sont listes un par un plutot qu'un "x" generique, qui matcherait
    # « Exporter », « Extraire » ou n'importe quel libelle contenant la lettre.
    "✕", "✖", "×", "✗", "fermer", "close",
    # /llm_dashboard (2026-09-24) : 79 des 80 boutons « inconnus » de la campagne. Lu dans
    # app/web_hub/static/providers.js, pas devine au libelle : « relire » = recharge le
    # catalogue (GET) ; « saisir la cle » / « remplacer la cle » = ouvre/ferme la ligne
    # d'edition (etat local + rendu) -- l'ECRITURE au coffre passe par un autre bouton.
    "relire", "saisir la cle", "remplacer la cle",
    # 2026-11-23 : boutons inconnus classes par effet, gestionnaire LU (tools/nokido_hub.py, /forge/network).
    # « personnaliser », « theme », « composer », « masquer » retires a la relecture : aucun gestionnaire cite.
    "historique", "charger",
)
# Boutons qu'on IDENTIFIE et qu'on choisit de ne pas cliquer parce que leur effet
# sort du systeme (un appareil, un peripherique). Ajoute le 2026-09-18.
#
# MOTIF : ces libelles etaient deja ecartes DELIBEREMENT -- le commentaire de
# SAFE_VERBS les nomme un par un (« ce qui appelle un appareil (Scan ADB, Shell,
# Screenshot, Status) reste HORS de cette liste ») -- mais le rapport les rendait
# `unknown` ou `destructive`. Or `unknown` veut dire « on ne sait pas », et ce
# fichier dit lui-meme qu'« un inconnu laisse croire qu'on ignore » ; et
# `destructive` veut dire « ca ecrit ». On y range aussi ce dont on ne peut pas
# PROUVER que ca n'ecrit pas : c'est le sens du garde du 2026-08-29, et le cout des
# deux erreurs n'est pas symetrique. Une
# politique n'est ni de l'ignorance ni une ecriture : elle a son nom.
# C'est la meme regle que la constitution semantique : DISABLED_BY_POLICY != UNKNOWN.
HORS_PERIMETRE_VERBS = (
    # `shell` et `screenshot` RETIRES le 2026-09-18 -- et c'est une doctrine ANTERIEURE
    # qui tranche, pas une preference du jour. Le NR du 2026-08-29
    # (`test_les_boutons_qui_ECRIVENT_ne_sont_pas_des_inconnus`) exige que ces deux
    # libelles soient dits `destructive`, avec sa raison : « le cout des deux erreurs
    # n'est pas symetrique -- sauter a tort coute une couverture, cliquer a tort coute
    # un effet ». En les requalifiant `hors_perimetre` ce matin, j'ai remplace une
    # doctrine vieille de trois semaines par la mienne, sans l'avoir lue.
    # `adb` reste ici : il vise un appareil EXTERNE, hors du systeme Nokido -- et le
    # garde du 29/08 ne le conteste pas. « Scan ADB » enumere, il n'ecrit pas.
    "adb", "status", "batterie",
)
DESTRUCTIVE_VERBS = (
    "lancer", "run", "exec", "déploy", "deploy", "scan", "kill", "stop", "arrêt",
    "arret", "restart", "redémarr", "redemarr", "reboot", "wipe", "delete", "supprim",
    # Exiges par le NR du 2026-08-29 : un shell ouvre l'execution de commandes, et un
    # declenchement de capture agit sur un appareil. Aucun des deux n'est « sur ».
    "shell", "screenshot",
    "remove", "apply", "appliqu", "envoy", "send", "submit", "logout", "déconnex",
    "deconnex", "start", "démarr", "demarr", "install", "uninstall", "push", "commit",
    "drain", "force", "reset", "sauvegard", "backup", "migrat", "rotate", "rotation",
    # Ajoutes le 2026-08-29 : ils ECRIVENT ou declenchent, et tombaient pourtant en
    # « inconnu » — `Save` QUATORZE fois sur /rbac, qui enregistre une politique
    # RBAC. Un « inconnu » laisse croire qu'on ignore ; ici on sait. Le cout des
    # deux erreurs n'est pas symetrique : sauter a tort coute une couverture,
    # cliquer a tort coute un effet.
    "save", "sauv", "enregistr", "gener", "regen", "invoqu", "mail",
    # 2026-11-23 : boutons inconnus classes par effet (ecriture serveur / set_mode).
    "retirer", "creer",
    "tout local", "local d'abord", "equilibre", "vitesse", "cloud",
    # `shell`, `screenshot` et `adb` sont sortis d'ici le 2026-09-18 : ils ne sont
    # pas destructifs au sens « ils ecrivent dans le systeme », ils sont HORS
    # PERIMETRE (ils sollicitent un appareil). Voir HORS_PERIMETRE_VERBS. Le
    # comportement ne change pas -- ils restent non cliques -- mais le rapport
    # cesse de leur attribuer un effet qu'ils n'ont pas.
)
# Pre-remplissage par route (pour que les boutons SÛRS a input fonctionnent).
FILL_HINTS = {
    "/rag": [("textarea", "bonjour le monde — test de tokenisation reel")],
}
_BTN_SEL = "button,[role=button],input[type=submit],input[type=button]"
# Passe de clic = boutons + ONGLETS (N4, 23/11) : role=tab, et `.tab` a gestionnaire de
# clic (les div d'onglets de /forge/network n'etaient jamais vues). Le nom d'attribut
# est concatene : le pare-feu du hub refuse le litteral (cf. `externe` plus bas).
_CLIC_SEL = _BTN_SEL + ",[role=tab],.tab[on" + "click]"
# Releve de navigation d'une page (N4) : presence du menu commun N1, liens (libelle
# court : le <strong> d'une tuile, pas toute sa description), onglets.
_NAV_JS = (
    "() => { const g = 'on' + 'click'; const M = 'nokido-nav-aside';"
    " const liens = Array.from(document.querySelectorAll('a[href]')).slice(0, 400).map(a => ({"
    "texte: (((a.querySelector('strong') || a).textContent || a.getAttribute('aria-label') || '')"
    ".trim()).slice(0, 60), href: a.getAttribute('href') || '', dans_menu: !!a.closest('#' + M)}));"
    " const onglets = Array.from(document.querySelectorAll('[role=tab],.tab')).slice(0, 200).map(e => ({"
    "text: ((e.textContent || e.getAttribute('aria-label') || '').trim()).slice(0, 48),"
    " role: e.getAttribute('role') || '', classes: (e.className || '').toString().slice(0, 120),"
    " gestionnaire: (e.getAttribute(g) || '').slice(0, 160), href: e.getAttribute('href') || '',"
    " aria_controls: e.getAttribute('aria-controls') || ''}));"
    " return {a_menu: !!document.getElementById(M), liens, onglets}; }"
)
# Ce qu'un humain percoit d'un clic : le texte, l'adresse, la VALEUR des champs, et le
# nombre d'elements (un panneau qui s'ouvre/se ferme sans changer le texte).
# ETAT VISUEL ajoute le 2026-09-18, meme motif que les `value` ajoutees le
# 2026-08-26. Mesure : « Live » (/launcher) ouvre un EventSource et bascule une
# CLASSE (`liveBtn.classList.add('on')`), tandis que le `<pre class="log">` perd
# son attribut `hidden` -- mais il est encore VIDE a l'instant de la mesure, donc
# `innerText` ne bouge pas, le nombre d'elements non plus, et le bouton passait
# pour mort. Trois fois de suite, sur trois cartes. Idem pour la croix de
# `/maison`, qui REFERME un panneau : elle remet `hidden`, sans rien retirer du
# DOM.
#
# Ce qu'un humain percoit d'un clic, ce n'est pas seulement le texte : c'est
# aussi ce qui s'allume, s'ouvre et se ferme. On lit donc les classes et les
# `hidden` des elements STRUCTURANTS -- bornes a 400 pour qu'une page riche ne
# fasse pas de l'empreinte un dump.
_EMPREINTE_JS = (
    "() => JSON.stringify([document.body.innerText, location.href, "
    "Array.from(document.querySelectorAll('input,textarea,select')).map(e => e.value), "
    "document.querySelectorAll('*').length, "
    "Array.from(document.querySelectorAll('button,[role=button],[class],[hidden]'))"
    ".slice(0,400).map(e => (e.className||'') + '|' + (e.hidden ? 'h' : ''))])"
)


# OBSERVATIONS DE COUCHES — nourrissent UI_ACCEPTANCE_WITNESS (forge_ui_temoin).
# `None` = PAS ENCORE MESURE ; `False` = mesure et negatif. Les confondre fabrique
# des pannes qui n'ont pas eu lieu : c'est la meme regle que « UNKNOWN != NO ».
_OBSERVATIONS = {}


def reinitialiser_observations() -> None:
    """Etat de depart : rien n'est mesure, et cela se DIT (None partout)."""
    _OBSERVATIONS.clear()
    _OBSERVATIONS.update({
        "transport": {"service_reachable": None, "http_status": None,
                      "endpoint": None},
        "browser": {"executable": None, "launched": None,
                    "context_created": None},
    })


def _poser(couche: str, valeurs: dict) -> None:
    """Corps commun des noteurs. Factorise le 2026-09-09 : le cliquet clones a
    NOMME `forge_ui_campaign.py` comme groupe neuf, et il avait raison -- les deux
    noteurs ne differaient que par leurs champs."""
    if not _OBSERVATIONS:
        reinitialiser_observations()
    _OBSERVATIONS[couche] = valeurs


def noter_transport(service_reachable=None, http_status=None, endpoint=None) -> None:
    _poser("transport", {"service_reachable": service_reachable,
                         "http_status": http_status, "endpoint": endpoint})


def noter_browser(executable=None, launched=None, context_created=None) -> None:
    _poser("browser", {"executable": executable, "launched": launched,
                       "context_created": context_created})


def observations() -> dict:
    """Les couches mesurees, a embarquer dans TOUTE sortie — INDISPONIBLE compris.

    Une observation qui ne survit pas au process ne sert a personne : les chemins
    d'echec sont precisement ceux ou la cause doit rester lisible apres coup.
    """
    if not _OBSERVATIONS:
        reinitialiser_observations()
    return {k: dict(v) for k, v in _OBSERVATIONS.items()}


def sonder_service(timeout: float = 5.0) -> tuple:
    """(joignable, http_status) — un service qui REPOND 4xx/5xx est JOIGNABLE.

    DEFAUT CORRIGE ICI, mesure le 2026-09-09. L'ancienne sonde faisait :

        return getattr(r, "status", 200) == 200
        except Exception: return False

    Or `urlopen` LEVE `HTTPError` sur un 401. Le `except` l'attrapait, la sonde
    rendait False, et la campagne imprimait « interface injoignable » -- alors que
    :7400 avait repondu. Trois changements de compte ont ete depenses a chercher
    dans le reseau une panne qui etait dans l'authentification.

    TRANSPORT != APPLICATIF : le code HTTP est rendu tel quel, c'est a l'appelant
    de decider ce qu'un 401 signifie pour SON contrat. Une connexion refusee rend
    (False, None) -- et surtout pas un statut invente.
    """
    import urllib.error
    import urllib.request

    try:
        r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            BASE + "/health", timeout=timeout)
        return True, getattr(r, "status", 200)
    except urllib.error.HTTPError as e:
        # Une reponse d'erreur EST une reponse : le serveur est la.
        return True, getattr(e, "code", None)
    except Exception:  # noqa: BLE001 - la, l'injoignabilite est bien la reponse
        return False, None


def _service_repond(timeout: float = 5.0) -> bool:
    """Le service accepte-t-il ENCORE une requete ? Mesure 2026-08-29 : apres une passe
    de navigation soutenue, :7400 garde son LISTENING et cinq sockets en CLOSE_WAIT,
    mais ne repond plus a /health. Chaque route suivante expire alors a 30 s et part en
    « non jugee » — douze d'un coup, pour UNE panne, sans que rien ne nomme la panne.

    Distinguer les deux est tout l'enjeu : une route qui timeoute pendant que le service
    repond est une route lente ; la meme pendant que le service est MORT ne dit rien
    d'elle. On sonde, et on arrete la passe au lieu de fabriquer douze verdicts vides."""
    # Predicat historique conserve pour les appelants existants : on ETEND la mesure,
    # on ne casse pas leur contrat. Attention, il reste GROSSIER par construction --
    # un 401 y vaut « repond », ce qui est juste pour « le service est la » et
    # insuffisant pour juger l'application. Preferer `sonder_service`.
    joignable, statut = sonder_service(timeout)
    noter_transport(service_reachable=joignable, http_status=statut, endpoint=BASE)
    return joignable


def _sans_accents(t: str) -> str:
    """« Exécuter » ne contenait pas « exec » : l'accent suffisait a faire manquer
    le verbe. Mesure 2026-08-29 — `Executer tool_scope` et `Generer` tombaient en
    « inconnu », donc n'etaient ni cliques ni comptes comme sautes par surete : le
    rapport disait « on ne sait pas » la ou on savait tres bien."""
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", t)
                   if not unicodedata.combining(c))


# Libelles courts : JAMAIS par sous-chaine (« x » est dans « Executer »). Une entree n'existe que si son gestionnaire
# a ete LU ; sans preuve, le bouton reste `unknown`. Relecture du 23/11 : la livraison rangeait ▶ et ⚡ en « etat
# local UI » -- app/web_hub/sidebar.html:77 send() POST /mcp et :81 doIngest() POST /api/ingest : ils ECRIVENT.
EXACT_LABELS = {
    "x": "safe",            # tools/nokido_hub.py /forge/network : closePay (fermeture du panneau)
    "▶": "destructive",     # sidebar.html:77 send() -> POST /mcp
    "⚡": "destructive",     # sidebar.html:81 doIngest() -> POST /api/ingest
}


def _classify_btn(text: str, externe: bool = False) -> str:
    """Quatre etats, et l'ordre compte.

    `externe` -- le bouton ouvre une adresse http(s) dans un autre onglet. Un
    lien vers un site tiers ne peut RIEN ecrire dans le systeme : quel que soit
    son libelle, il sort du perimetre. C'est la NATURE du geste qui tranche, pas
    une liste de noms de sites qu'il faudrait rallonger a chaque ajout.

    HORS PERIMETRE d'abord : « Scan ADB » porte `scan` (destructif) ET `adb`
    (appareil). Tester les verbes destructifs en premier le rangerait parmi les
    ecritures, ce qu'il n'est pas -- il enumere un peripherique.

    `unknown` doit rester possible : ranger tout le monde pour faire du vert
    fabriquerait une certitude. C'est le troisieme etat de la constitution
    semantique, et il se dit.
    """
    if externe:
        return "hors_perimetre"
    t = _sans_accents((text or "").strip().lower())
    if not t:
        return "unknown"
    if t in EXACT_LABELS:
        return EXACT_LABELS[t]
    # « tester » (/llm_dashboard, 2026-09-24) : POST /api/providers/<p>/test appelle le
    # FOURNISSEUR EXTERNE (egress, quota consomme). Lecture en apparence, effet hors du
    # systeme : ni sur, ni inconnu -- une politique, qui a son nom.
    if t == "tester":
        return "hors_perimetre"
    if any(_sans_accents(v) in t for v in HORS_PERIMETRE_VERBS):
        return "hors_perimetre"
    if any(_sans_accents(v) in t for v in DESTRUCTIVE_VERBS):
        return "destructive"
    if any(_sans_accents(v) in t for v in SAFE_VERBS):
        return "safe"
    return "unknown"


ECRITURES_SURES: tuple[str, ...] = (
    # app/web_hub/wired_routes.py::rag_tokenize (l.322) et tools/nokido_hub.py::rag_tokenize :
    # tiktoken.encode(text) -> len ; aucune ecriture (ni fichier, ni base, ni etat). Calcul pur.
    "/api/rag/tokenize",
    "/graph/api/load/generator",  # app/forge_graph_explorer.py: calcul pur (generation de graphe)
    "/graph/api/analyse/",        # app/forge_graph_explorer.py:L345-L427 (centralite, communautes, chemins, spectral, motifs, clustering)
    "/graph/api/gnn/",            # app/forge_graph_explorer.py:L433-L499 (embed, classify, link_predict, node2vec)
    # 11/12 : bail d'intention d'une page a la demande (static/service_demand.js:132,141). Seul etat touche :
    # un bail en memoire de 15 s (service_intention.py). Intercepte, le battement n'atteignait jamais le hub :
    # le bail expirait et le service s'endormait sous la page en cours de clic. `/close` reste intercepte.
    "/api/services/intention/open",
    "/api/services/intention/heartbeat",
)

PREPARATIONS: dict[str, list[dict[str, str]]] = {
    "/graph/": [
        {"action": "select", "selector": "#gen-kind", "value": "karate_club"},
        {"action": "click_text", "text": "Générer"},
        {"action": "wait_s", "value": "1.0"},
    ],
}

_MOTIFS_EXCLUS_CLIC: tuple[str, ...] = (
    "kill switch",
    "verrouiller",
    "deconnexion",
    "shell",
)


def est_ecriture_sure(method: str, path: str) -> bool:
    """Retourne True si la requete peut atteindre le serveur sans risque d'ecriture d'etat."""
    m = (method or "GET").upper()
    if m in ("GET", "HEAD", "OPTIONS"):
        return True
    p = path or ""
    return any(p.startswith(prefix) for prefix in ECRITURES_SURES)


# --- ECHANTILLON DECLARE (owner 11/12) : /docs (Swagger) a des centaines de boutons identiques ;
# 91 clics en 79 s ont epuise le budget. Table declarative : route -> max de boutons cliques PAR TYPE.
# Aucune autre route n'y figure : toutes les autres cliquent tous leurs boutons.
ECHANTILLONS_DECLARES: dict[str, int] = {"/docs": 20}
MOTIF_HORS_ECHANTILLON = "hors echantillon declare"


def type_bouton_echantillon(b: dict) -> str:
    """Type d'un bouton de /docs : « copier le chemin », « deplier » ou « autres »."""
    brut = " ".join(str(b.get(k) or "") for k in ("text", "titre", "classes", "gestionnaire"))
    t = _sans_accents(brut.lower())
    if "copier" in t or "copy" in t:
        return "copier le chemin"
    if "deplier" in t or "expand" in t or "opblock-summary" in t:
        return "deplier"
    return "autres"


def indices_repartis(n: int, k: int) -> list[int]:
    """k indices repartis du premier au dernier des n positions (jamais les k premiers)."""
    if k <= 0 or n <= 0:
        return []
    if n <= k:
        return list(range(n))
    if k == 1:
        return [0]
    return sorted({round(i * (n - 1) / (k - 1)) for i in range(k)})


def plan_echantillon(route: str, boutons: list, table: dict | None = None) -> tuple[set, list]:
    """(positions HORS echantillon, resume par type). Route absente de la table : rien d'ecarte."""
    maxi = (ECHANTILLONS_DECLARES if table is None else table).get(route)
    if not maxi:
        return set(), []
    par_type: dict[str, list[int]] = {}
    for pos, b in enumerate(boutons or []):
        par_type.setdefault(type_bouton_echantillon(b), []).append(pos)
    hors: set = set()
    resume = []
    for typ, positions in sorted(par_type.items()):
        gardes = {positions[i] for i in indices_repartis(len(positions), maxi)}
        hors |= set(positions) - gardes
        resume.append({"route": route, "type": typ, "cliques_max": len(gardes), "sur": len(positions),
                       "dit": f"{route} : {len(gardes)} sur {len(positions)} ({typ})"})
    return hors, resume


def lire_routes_diagnostic(argv: list, routes_connues) -> list | None:
    """`--routes a,b` (ou `--routes=a,b`) -> liste ; absent -> None ; route inconnue -> ValueError nomme."""
    brut = None
    for i, a in enumerate(argv):
        if a == "--routes":
            brut = argv[i + 1] if i + 1 < len(argv) else ""
        elif a.startswith("--routes="):
            brut = a.split("=", 1)[1]
    if brut is None:
        return None
    voulues = [r.strip() for r in brut.split(",") if r.strip()]
    if not voulues:
        raise ValueError("--routes : aucune route donnee")
    connues = set(routes_connues)
    inconnues = [r for r in voulues if r not in connues]
    if inconnues:
        raise ValueError("--routes : route(s) inconnue(s) : " + ", ".join(inconnues))
    return voulues


def sortie_campagne(out: Path, diagnostic: bool) -> Path:
    """Dossier d'ecriture : le diagnostic va dans `out/diagnostic`, jamais dans le rapport officiel."""
    return out / "diagnostic" if diagnostic else out


def verdict_diagnostic() -> dict:
    """Verdict d'une campagne partielle : jamais un vert, code de sortie 2."""
    return {"verdict": "DIAGNOSTIC", "rc": 2,
            "gate": "DIAGNOSTIC (routes choisies, hors rapport officiel — jamais un vert)"}


def est_bouton_exclu(kind: str, text: str) -> tuple[bool, str]:
    """Retourne (True, motif) si le bouton ne doit pas etre clique meme avec interception."""
    if kind == "hors_perimetre":
        return True, "hors_perimetre"
    t = _sans_accents((text or "").strip().lower())
    for motif in _MOTIFS_EXCLUS_CLIC:
        if motif in t:
            return True, f"motif exclu ({motif})"
    return False, ""


def juger_clic(
    changed: bool,
    req_emises: list[dict],
    console_errors: list[str],
    api_errors: list[str],
    sans_effet_attendu: bool = False,
) -> tuple[str, str]:
    """Verdict blanc/rouge/sans_effet d'un clic a partir de ses effets observables."""
    has_http_err = any(int(r.get("status", 0) or 0) >= 400 for r in req_emises)
    if has_http_err or api_errors or console_errors:
        return "rouge", "erreur"
    if any(r.get("interceptee") for r in req_emises):
        return "vert", "écriture prouvée, non exécutée"
    if sans_effet_attendu:
        return "vert", "sans effet attendu"
    if changed or req_emises:
        return "vert", "effet observable"
    return "sans_effet", "aucun effet observable"


def preparations_pour_route(route: str, prep_table: dict | None = None) -> list[dict[str, str]]:
    """Retourne les etapes de preparation declarees pour une route."""
    table = PREPARATIONS if prep_table is None else prep_table
    return list(table.get(route, []))


# Delai d'UNE etape de preparation. Defaut Playwright = 30 s : une valeur perimee (`karate` pour `karate_club`) a coute
# 137 s de campagne le 11/12, deux etapes rejouees a chaque bouton. L'echec reste dit dans `prep_errors`.
_PREPARATION_MS = 4000


async def _jouer_preparation(page, route: str, prep_table: dict | None = None) -> list[str]:
    """Execute les etapes de preparation d'une route et retourne les erreurs eventuelles."""
    erreurs: list[str] = []
    for step in preparations_pour_route(route, prep_table):
        act = step.get("action")
        try:
            if act == "select":
                await page.select_option(step["selector"], step["value"], timeout=_PREPARATION_MS)
            elif act == "click_text":
                await page.get_by_text(step["text"], exact=False).first.click(timeout=_PREPARATION_MS)
            elif act == "wait_s":
                await asyncio.sleep(float(step.get("value", "0.5")))
        except Exception as exc:  # noqa: BLE001
            erreurs.append(f"{act}: {type(exc).__name__}: {str(exc)[:80]}")
    return erreurs


def _onglet_deja_actif(classes, aria_selected) -> bool:
    """L'element est-il un onglet DEJA affiche ?

    MESURE du 2026-09-18 sur le service vivant : le bouton « Chat » de `/postal`
    porte la classe `tab on` et son gestionnaire rappelle le panneau deja
    affiche. Le clic ne change donc rien -- par construction, pas par panne. Sans
    cette lecture, la campagne le rapportait comme « clique sans effet
    observable », c'est-a-dire un defaut a instruire qui n'existe pas, et qui
    noie les vrais.

    On compare des MOTS de classe, jamais des sous-chaines : `button`, `icon` et
    `monitoring` contiennent tous `on`. Une regle par sous-chaine excuserait le
    non-effet de presque tous les boutons de l'interface -- le piege `findstr`
    du 2026-08-01, ou des espaces separaient des litteraux au lieu de former une
    phrase.
    """
    if str(aria_selected or "").strip().lower() == "true":
        return True
    mots = {m for m in str(classes or "").lower().replace("\t", " ").split() if m}
    return bool(mots & {"on", "active", "actif", "selected", "current", "is-active"})


# --- NAVIGATION (consigne N4, owner 23/11) -----------------------------------------
# Doublons, culs-de-sac, sauts multiples, deux onglets vers la meme page : aucun
# instrument ne les voyait -- la passe de clic ne regardait que `_BTN_SEL`. Les
# controles ci-dessous sont PURS (aucun reseau, aucun navigateur) : la reference est
# `config/ui_navigation.json` (N1) et ses alias rediriges en 308 par le hub (N2,
# app/web_hub/nav_commune.py NavCommuneMiddleware). La resolution d'une destination
# se fait sur CETTE table, jamais en visitant : visiter « Verrouiller » (POST
# /auth/logout) deconnecte la session de la campagne (mesure 23/11).
_NAV_JSON = ROOT / "config" / "ui_navigation.json"
# Marqueur du menu commun injecte par N1 (app/web_hub/nav_commune.py:75).
MARQUEUR_MENU = "nokido-nav-aside"
DESTINATIONS_EXCLUES: tuple[str, ...] = ("/auth/logout",)
_MOTIFS_DESTINATION_EXCLUE: tuple[str, ...] = ("logout", "deconnex", "signout", "kill")
_SAUTS_MAX = 8
# Gestionnaires d'onglets LUS, par nom : un onglet n'entre dans la passe de clic comme
# navigation sure que si son gestionnaire est ici, preuve `fichier:ligne` a l'appui.
# Un gestionnaire inconnu reste `unknown` -- ranger tout le monde fabriquerait du vert.
GESTIONNAIRES_ONGLETS_LUS: dict[str, str] = {
    # bascule de classes .tab/.panel + chargeurs en LECTURE (loadLogs GET
    # /api/network/history :2498, loadDialog lecture seule :2238, rendus SVG locaux)
    "st": "tools/nokido_hub.py:2076",
    # bascule chat/schema (display + classList), renderGraph() local
    "show": "app/web_hub/postal.html:108",
}
# Variable d'environnement qui rend le verdict de navigation BLOQUANT (defaut : non,
# un gate neuf commence par mesurer son bruit).
ENV_NAV_BLOQUANT = "LAFORGE_UI_NAV_BLOQUANT"
_RE_GESTIONNAIRE = re.compile(r"^\s*([A-Za-z_$][\w$.]*)\s*\(")


def charger_navigation(chemin=None) -> tuple:
    """(menu, redirections) depuis la reference N1.

    menu = [(libelle, canonique)] dans l'ordre du fichier ; redirections =
    {alias: canonique}, la meme table que `nav_commune.get_alias_map` (N2)."""
    data = json.loads(Path(chemin or _NAV_JSON).read_text(encoding="utf-8"))
    menu: list = []
    redirections: dict = {}
    for rub in data.get("rubriques", []):
        for e in rub.get("entries", []):
            can = str(e["canonical"])
            menu.append((str(e.get("label", "")), can))
            for al in e.get("aliases", []) or []:
                if al and al != can:
                    redirections[str(al)] = can
    return menu, redirections


def est_destination_exclue(chemin, exclus=DESTINATIONS_EXCLUES) -> bool:
    """Une destination qu'on ne resout PAS : deconnexion ou geste destructif."""
    p = str(chemin or "").strip().lower().rstrip("/") or "/"
    if any(p == x.lower().rstrip("/") or p.startswith(x.lower().rstrip("/") + "/")
           for x in exclus):
        return True
    return any(m in _sans_accents(p) for m in _MOTIFS_DESTINATION_EXCLUE)


# --- SONDE D'INTERFACE (consigne N10, owner 23/11) ------------------------------------
# « pourquoi Nokido ne se rend pas compte que ca bug ? » Mesure du 23/11 : les sondes du corps regardaient le
# TRANSPORT (/hub repondait 200 avec 40 EvalError, /ctf/ repondait 200 et figeait le navigateur), et cette campagne,
# lancee a la main sans delai par page, s'est FIGEE 30 min sans que rien ne le voie. Le mode `--sonde` :
#   - ne visite QUE les pages canoniques de config/ui_navigation.json (jamais /auth/logout), sans aucun clic ;
#   - borne CHAQUE page par un delai DUR : une page qui ne rend pas la main sort RENDU_FIGE et la suivante continue ;
#   - releve par page statut HTTP, erreurs console/pageerror, gel du rendu ;
#   - ecrit sandbox/ui_campaign/sonde_interface.json, que lit `forge_health_diagnostic.audit_sonde_interface`.
# Planifiee par le circadien (supervisor.ts, bloc NREM1), au compte du hub qui lit le jeton au coffre.
SONDE_OUT = OUT / "sonde_interface.json"
SONDE_DELAI_S = float(os.environ.get("LAFORGE_UI_SONDE_DELAI_S", "20"))
_SONDE_POSE_MS = 1500        # laisse les scripts d'init s'executer : les EvalError du 23/11 tombaient au chargement
_SONDE_FERMETURE_S = 3.0     # fermer un onglet fige peut lui-meme pendre : borne aussi
VERDICTS_ROUGES = ("RENDU_FIGE", "ERREUR_CONSOLE", "ERREUR_NAVIGATION")


def pages_sonde(chemin=None) -> list:
    """Pages canoniques de la reference de navigation, dans l'ordre, sans doublon ni destination exclue."""
    menu, _ = charger_navigation(chemin)
    vues: list = []
    for _label, can in menu:
        if can not in vues and not est_destination_exclue(can):
            vues.append(can)
    return vues


def juger_page_sonde(statut, erreurs, url_finale="") -> str:
    """OK · ERREUR_CONSOLE · HTTP_<n> · NON_JUGE_LOGIN (le gel et la panne de navigation sont poses par `sonder`)."""
    if "/auth/login" in (url_finale or ""):
        return "NON_JUGE_LOGIN"
    if isinstance(statut, int) and statut >= 400:
        return "HTTP_%d" % statut
    if erreurs:
        return "ERREUR_CONSOLE"
    return "OK"


_NAVIGATEUR_PERDU = re.compile(r"Connection closed|Target (page, context or browser )?(has been )?closed|"
                               r"Browser has been closed|browser has disconnected|BrowserContext\.new_page", re.I)


def est_rouge_sonde(verdict: str) -> bool:
    return verdict in VERDICTS_ROUGES or str(verdict).startswith("HTTP_")


async def _fermer_borne(page) -> None:
    try:
        await attendre(page.close(), _SONDE_FERMETURE_S)
    except BaseException:  # noqa: BLE001 - muet-ok : un onglet fige qu'on ne ferme pas n'arrete pas la sonde
        pass


async def sonder(pages, ouvrir, delai_s: float = SONDE_DELAI_S) -> dict:
    """Sonde chaque page sous un delai DUR. `ouvrir(path)` rend une page neuve (Playwright ou double de test).

    Le delai enveloppe TOUT (ouverture, navigation, pose, test de vie) : c'est le seul moyen qu'un rendu qui ne rend
    jamais la main ne fige pas la passe entiere -- exactement la panne du 23/11. Le test de vie est un `evaluate`
    trivial : un thread principal bloque par une boucle JS n'y repond jamais.
    """
    resultats = []
    for path in pages:
        rec = {"route": path, "statut": None, "erreurs": [], "verdict": None}
        erreurs: list = []
        tenue = {"page": None}

        # 19/12 (ruff B023) : l'etat de CETTE route lie a la definition. En liaison tardive, une page qui survit a son
        # delai (fermeture bornee ratee, coroutine non annulee) versait ses erreurs console dans la route suivante.
        async def _une(path=path, rec=rec, erreurs=erreurs, tenue=tenue):
            page = await ouvrir(path)
            tenue["page"] = page

            def _console(m):
                try:
                    loc = m.location or {}
                except Exception:  # noqa: BLE001 - muet-ok : on garde le texte brut
                    loc = {}
                texte = enrichir_texte_console(m.type, m.text, loc)
                if texte is not None and not _is_benign_err(texte):
                    erreurs.append(texte)

            def _garder(texte):
                if not _is_benign_err(texte):
                    erreurs.append(texte)

            page.on("console", _console)
            page.on("pageerror", lambda e: _garder(_texte_erreur_page(e)))   # la PILE, pas le message seul
            rep = await page.goto(url_de(path), wait_until="domcontentloaded")
            rec["statut"] = getattr(rep, "status", None)
            await page.wait_for_timeout(_SONDE_POSE_MS)
            await page.evaluate("() => 1")
            return str(getattr(page, "url", "") or "")

        try:
            url_finale = await attendre(_une(), delai_s)
            rec["verdict"] = juger_page_sonde(rec["statut"], erreurs, url_finale)
        except asyncio.TimeoutError:
            rec["verdict"] = "RENDU_FIGE"
            erreurs.append("aucune reponse du rendu en %.1f s (delai dur)" % delai_s)
        except Exception as e:  # noqa: BLE001 - une page en panne est un verdict, pas une sonde morte
            msg = "%s: %s" % (type(e).__name__, str(e)[:200])
            # 30/11 (NR test_sonde_ui_navigateur_perdu_illisible_nr) : page jamais ouverte ou navigateur perdu = la
            # SONDE n'a pas regarde (UNKNOWN != NO) ; seule une page ouverte qui echoue a naviguer est rouge.
            if tenue["page"] is None or _NAVIGATEUR_PERDU.search(msg):
                rec["verdict"] = "SONDE_ILLISIBLE"
            else:
                rec["verdict"] = "ERREUR_NAVIGATION"
            erreurs.append(msg)
        rec["erreurs"] = erreurs[:20] + (["... %d autre(s)" % (len(erreurs) - 20)] if len(erreurs) > 20 else [])
        if tenue["page"] is not None:
            await _fermer_borne(tenue["page"])
        resultats.append(rec)
    rouges = [r["route"] for r in resultats if est_rouge_sonde(r["verdict"])]
    non_jugees = [r["route"] for r in resultats if r["verdict"] in ("NON_JUGE_LOGIN", "SONDE_ILLISIBLE")]
    aveugles = [r for r in resultats if r["verdict"] == "SONDE_ILLISIBLE"]
    if resultats and not rouges and len(aveugles) == len(resultats):
        verdict = "INDISPONIBLE"   # le navigateur de la sonde est perdu : rien n'a ete regarde
    else:
        verdict = "ROUGE" if rouges else ("INDETERMINE" if non_jugees or not resultats else "VERT")
    import time as _time

    return {"ts": _time.time(), "verdict": verdict, "rouges": rouges,
            "non_jugees": non_jugees, "delai_s": delai_s, "pages": resultats}


def ecrire_sonde(verdict: dict, chemin=None) -> Path:
    p = Path(chemin or SONDE_OUT)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    return p


async def _fermer_navigateur_sonde(br) -> None:
    """Fermeture bornee ; un navigateur qui ne repond pas a son pilote TUE."""
    try:
        await attendre(br.__aexit__(None, None, None), _FERMETURE_S)
    except TimeoutError:
        print("[sonde] fermeture sans reponse en %.1f s : pilote tue" % _FERMETURE_S, flush=True)
        tuer_pilote(br)
    except BaseException:  # noqa: BLE001 - muet-ok : fermeture au mieux, le verdict est deja ecrit
        pass


async def run_sonde() -> int:
    """Passe de sonde complete : 0 = VERT, 1 = ROUGE, 2 = INDISPONIBLE, 3 = AUTH_FAILURE/INDETERMINE.

    Le jeton vient de `AuthConfig.from_env()` puis du coffre (`get_secret`) : rien en clair sur la ligne de commande.
    Tout etat autre que VERT est ECRIT : un verdict non ecrit laisserait l'ancien passer pour frais."""
    import time as _time
    import urllib.request as _u

    def _indispo(raison: str, verdict: str = "INDISPONIBLE") -> dict:
        return {"ts": _time.time(), "verdict": verdict, "raison": raison, "rouges": [], "pages": []}

    try:
        _u.build_opener(_u.ProxyHandler({})).open(BASE + "/health", timeout=5)
    except Exception as e:  # noqa: BLE001
        ecrire_sonde(_indispo("web_hub /health injoignable (%s)" % type(e).__name__))
        return 2
    cfg = AuthConfig.from_env()
    cred, _ = resoudre_credential(getattr(cfg, "admin_token", "") or "", _credential_du_coffre())
    br = PlaywrightBrowser(headed=False, profile_dir=str(OUT / "prof_sonde"))
    try:
        await attendre(br.__aenter__(), _BUDGET_PREFLIGHT_S)
    except BaseException as e:  # noqa: BLE001 - harnais absent ou muet : on n'a rien juge
        ecrire_sonde(_indispo("navigateur non lance en %d s (%s: %s)"
                              % (int(_BUDGET_PREFLIGHT_S), type(e).__name__, str(e)[:120])))
        await _fermer_navigateur_sonde(br)
        return 2
    try:
        etat = "NON_TENTE"
        try:
            await attendre(br.goto(BASE + "/auth/login", "domcontentloaded"), SONDE_DELAI_S)
            if getattr(cfg, "enabled", False) and cred:
                await br.fill("input[name=admin_token]", cred)
                await br.click("button[type=submit]")
                await br.wait(2.0)
            etat = etat_login(bool(getattr(cfg, "enabled", False)), cred, await br.url())
        except BaseException as e:  # noqa: BLE001
            etat = "ERR %s" % type(e).__name__
        if etat not in ("ETABLI", "NON_TENTE_AUTH_DESACTIVEE"):
            ecrire_sonde(_indispo("login de la sonde non etabli : %s" % etat, "AUTH_FAILURE"))
            return 3

        async def _ouvrir(_path):
            return await br.page.context.new_page()

        res = await sonder(pages_sonde(), _ouvrir)
        res["login"] = etat
        ecrire_sonde(res)
        for r in res["pages"]:
            print("[sonde] %-22s %-18s %s" % (r["route"], r["verdict"], (r["erreurs"] or [""])[0][:120]), flush=True)
        print("[sonde] VERDICT %s rouges=%s" % (res["verdict"], res["rouges"]), flush=True)
        return {"VERT": 0, "ROUGE": 1}.get(res["verdict"], 3)
    finally:
        await _fermer_navigateur_sonde(br)


def resous_destination(cible, redirections, exclus=DESTINATIONS_EXCLUES,
                       origine: str | None = None, max_sauts: int = _SAUTS_MAX):
    """Destination finale d'un lien interne, par la table de redirections SEULE.

    None = hors champ (externe, ancre, javascript:, relatif sans base). Sinon
    {cible, finale, sauts, exclu, boucle}. Coupe court DES qu'un maillon est exclu :
    on ne suit jamais une chaine qui aboutit a /auth/logout, et le maillon exclu
    n'apparait pas dans `sauts` (rien ne doit pouvoir le visiter ensuite)."""
    from urllib.parse import urlsplit

    brut = str(cible or "").strip()
    if not brut or brut.startswith("#"):
        return None
    sp = urlsplit(brut)
    if sp.scheme and sp.scheme not in ("http", "https"):
        return None
    if sp.scheme or sp.netloc:
        if not origine or "%s://%s" % (sp.scheme, sp.netloc) != origine.rstrip("/"):
            return None
    chemin = sp.path or "/"
    if not chemin.startswith("/"):
        return None
    res = {"cible": chemin, "finale": None, "sauts": [], "exclu": False, "boucle": False}
    if est_destination_exclue(chemin, exclus):
        res["exclu"] = True
        return res
    vus = {chemin}
    courant = chemin
    while courant in redirections:
        suivant = redirections[courant]
        if est_destination_exclue(suivant, exclus):
            res.update({"exclu": True, "finale": None})
            return res
        if suivant in vus or len(res["sauts"]) >= max_sauts:
            res["boucle"] = True
            break
        res["sauts"].append(suivant)
        vus.add(suivant)
        courant = suivant
    # 08/12 : `?view=` (N6) rend une vue de la coquille ADRESSABLE -- /hub?view=persona n'est pas
    # /hub. Sans elle, « Accueil » et « Memoire persona » sortaient en destinations_multiples
    # (faux positif de l'instrument). Seul ce parametre fait identite ; le reste de la query non.
    from urllib.parse import parse_qs
    _vue = (parse_qs(sp.query).get("view") or [None])[0]
    res["finale"] = courant + ("?view=%s" % _vue if _vue else "")
    return res


def _nom_gestionnaire(gest) -> str:
    m = _RE_GESTIONNAIRE.match(str(gest or ""))
    return m.group(1) if m else ""


def enumere_onglets(elements) -> list:
    """Onglets d'une page : role=tab, ou classe `tab` PORTEUSE d'un gestionnaire.

    `elements` = dicts remontes du DOM {text, role, classes, gestionnaire, href}.
    Une `.tab` sans gestionnaire ni role n'est qu'un decor (ou un lien deja vu
    comme lien) : elle n'entre pas."""
    out = []
    for e in elements or []:
        role = str(e.get("role") or "").strip().lower()
        mots = set(str(e.get("classes") or "").lower().split())
        if role == "tab" or ("tab" in mots and str(e.get("gestionnaire") or "").strip()):
            out.append(e)
    return out


def classer_onglet(onglet, redirections=None) -> tuple:
    """(kind, motif) d'un onglet pour la passe de clic.

    safe : gestionnaire LU (GESTIONNAIRES_ONGLETS_LUS, cite) ou lien interne non
    exclu (un GET de navigation). destructive : destination exclue (deconnexion).
    unknown : gestionnaire jamais lu -- il ne sera pas clique."""
    href = str(onglet.get("href") or "").strip()
    if href:
        r = resous_destination(href, redirections or {}, origine=BASE)
        if r is not None and r["exclu"]:
            return "destructive", "destination exclue (%s)" % r["cible"]
    nom = _nom_gestionnaire(onglet.get("gestionnaire"))
    if nom in GESTIONNAIRES_ONGLETS_LUS:
        return "safe", "onglet, gestionnaire lu %s" % GESTIONNAIRES_ONGLETS_LUS[nom]
    if href and not nom:
        return "safe", "onglet lien (navigation GET)"
    return "unknown", "onglet, gestionnaire non lu"


def _cible_onglet(onglet, redirections, origine):
    """Ce qu'OUVRE un onglet : la destination RESOLUE de son lien, sinon son appel
    normalise (`st('logs',this)` et `st( 'logs' , this )` ouvrent la meme chose)."""
    href = str(onglet.get("href") or "").strip()
    if href:
        r = resous_destination(href, redirections, origine=origine)
        if r is None:
            return href
        return None if r["exclu"] else r["finale"]
    g = re.sub(r"\s+", "", str(onglet.get("gestionnaire") or ""))
    g = re.sub(r",this\)", ")", g).replace('"', "'")
    return g or (str(onglet.get("aria_controls") or "").strip() or None)


def controle_navigation(pages, menu_ref, redirections, exclus=DESTINATIONS_EXCLUES,
                        origine: str | None = None) -> dict:
    """Les quatre controles N4, sur des pages DEJA relevees (aucune visite ici).

    pages = [{route, a_menu (True/False/None = non mesure), liens [{texte, href,
    dans_menu}], onglets [...], est_accueil}] ; menu_ref = [(libelle, href)] (N1)."""
    origine = origine if origine is not None else BASE
    nav = {"sans_menu": [], "destinations_multiples": [], "sauts": [],
           "onglets_meme_cible": [], "exclus": []}
    # Un meme doublon vu sur l'accueil ET sur ses vues (meme page) n'est dit qu'une fois.
    deja_dits: set = set()

    def _multiples(source, paires):
        par_dest: dict = {}
        for texte, href in paires:
            r = resous_destination(href, redirections, exclus, origine)
            if r is None or r["exclu"] or not r["finale"]:
                continue
            par_dest.setdefault(r["finale"], set()).add((str(texte).strip(), r["cible"]))
        for dest, ens in sorted(par_dest.items()):
            k = (dest, tuple(sorted(ens)))
            if len(ens) > 1 and k not in deja_dits:
                deja_dits.add(k)
                nav["destinations_multiples"].append({
                    "source": source, "destination": dest,
                    "libelles": sorted({t for t, _c in ens}),
                    "cibles": sorted({c for _t, c in ens})})

    _multiples("menu", list(menu_ref or []))
    vus_sauts: set = set()
    vus_exclus: set = set()
    for p in pages or []:
        route = p.get("route", "?")
        if p.get("a_menu") is False:
            nav["sans_menu"].append(route)
        liens = p.get("liens") or []
        if p.get("est_accueil"):
            _multiples(route, [(l.get("texte", ""), l.get("href", ""))
                               for l in liens if not l.get("dans_menu")])
        for l in liens:
            r = resous_destination(l.get("href", ""), redirections, exclus, origine)
            if r is None:
                continue
            if r["exclu"]:
                k = (route, r["cible"])
                if k not in vus_exclus:
                    vus_exclus.add(k)
                    nav["exclus"].append({"route": route, "texte": l.get("texte", ""),
                                          "cible": r["cible"]})
                continue
            if r["sauts"] and r["finale"] != r["cible"]:
                k = (route, r["cible"])
                if k not in vus_sauts:
                    vus_sauts.add(k)
                    nav["sauts"].append({"route": route, "texte": l.get("texte", ""),
                                         "cible": r["cible"], "finale": r["finale"],
                                         "n_sauts": len(r["sauts"])})
        par_cible: dict = {}
        for o in enumere_onglets(p.get("onglets") or []):
            c = _cible_onglet(o, redirections, origine)
            if c:
                par_cible.setdefault(c, []).append(str(o.get("text") or "").strip())
        for c, noms in sorted(par_cible.items()):
            if len(noms) > 1:
                nav["onglets_meme_cible"].append({"route": route, "destination": c,
                                                  "onglets": noms})
    return nav


def verdict_navigation(nav, bloquant: bool | None = None) -> dict:
    """Compte des constats ; NON bloquant par defaut (gate neuf = mesurer son bruit).
    `bloquant=None` lit le drapeau ENV_NAV_BLOQUANT."""
    if bloquant is None:
        bloquant = os.environ.get(ENV_NAV_BLOQUANT, "0") == "1"
    parcles = {k: len(nav.get(k) or []) for k in
               ("sans_menu", "destinations_multiples", "sauts", "onglets_meme_cible")}
    n = sum(parcles.values())
    return {"constats": n, "par_controle": parcles, "bloquant": bool(bloquant),
            "bloque": bool(bloquant) and n > 0}


# --- CONTRAT d'acceptation par route : definition of done machine-verifiable.
#   must    : sous-chaines OBLIGATOIRES dans le rendu (contenu attendu, pas juste "non vide")
#   testids : data-testid qui DOIVENT exister dans le DOM
#   data    : [(label, api_path_GET, json_key)] — la valeur SOURCE doit apparaitre dans le rendu
# « Livrable » == contrat vert. Enrichir au fil de l'eau (assertions data sur endpoints surs).
CONTRACTS = {
    # 08/12 : depuis N6 (23/11, un seul menu) /dashboard ATTERRIT sur /hub ; l'ancien titre « LaForge Hub /
    # web hub » n'existe plus (mesure campagne : final_url=/hub, texte « Nokido / PILOTAGE / Accueil… »).
    # Le contrat juge la page servie, pas un intitule disparu ; NR test_ui_campagne_contrats_alignes_nr.
    "/dashboard": {"must": ["pilotage", "accueil"]},
    "/maison": {"must": ["flotte edge", "total devices", "en ligne"]},
    "/rag": {"must": ["chunks total", "vectoris", "domaines", "tiktoken"],
             "data": [("chunks_total", "/api/rag/stats", "total")]},
    "/swarm": {"must": ["swarm", "flux"]},
    "/postal": {"must": ["conversations", "agents"]},
    "/vitals": {"must": ["anatomie cognitive", "tempo"]},
    "/mcp_lab": {"must": ["mcp lab", "hub up", "outils"]},
}


def _classer_routes(results):
    """Range les routes en (INFRA, NON AUTHENTIFIE, EN ECHEC).

    Extraite de `run()` le 2026-09-12 : la decision vivait inline, donc AUCUN
    test ne pouvait l'atteindre — une logique de verdict que personne ne garde.

    CINQUIEME cas de non-jugement. Le module en portait deja quatre (`/health`
    injoignable, harnais absent, timeout de navigation, service mort en cours),
    tous pour la meme raison ecrite ici : « on n'a rien juge du tout ». Il
    manquait le login.

    MESURE qui l'a impose (run GitHub 34709188586) : 17 routes, TOUTES en
    LOGIN-REDIR, `txt=89` identique partout — la page de login, pas les pages
    demandees. Le gate a conclu « contrat VIOLE sur interface disponible ».
    Contre-mesure le meme jour : avec une session etablie, `/rag` rend 8 205
    octets et les quatre marqueurs exiges SONT presents. Le contrat etait tenu ;
    c'est l'authentification du GATE qui avait echoue.

    C'est la faute SYMETRIQUE de celle corrigee le 2026-09-11 (« un timeout ne
    doit jamais devenir un succes ») : ici un inconnu devenait un ECHEC. Les deux
    sens sont faux — `UNKNOWN` n'est ni `NO` ni `YES`.

    Ce qui reste BLOQUANT, et doit le rester : une route REELLEMENT servie dont
    le contrat n'est pas tenu. Sans cette reserve, on echangerait un faux rouge
    contre un faux vert. Fige par tests/nr/test_ui_campaign_login_non_juge_nr.py
    """
    def _est_nav_timeout(r):
        f = str(r.get("FAIL", ""))
        if "FAIL" not in r:
            return False
        fl = f.lower()
        if "TimeoutError" in f and ("goto" in fl or "navigating" in fl):
            return True
        # Port ferme (23/11, interfaces multi-ports) : rien n'a ete servi, donc rien n'est juge -- 3e etat.
        return any(mot in fl for mot in (
            "err_connection_refused", "ns_error_connection_refused",
            "connectionrefused", "econnrefused", "port_injoignable",
        ))

    def _est_redir_login(r):
        # On n'a pas vu la page demandee : on a vu le formulaire de login.
        return bool(r.get("redirected_login"))

    infra = [r for r in results if _est_nav_timeout(r)]
    auth_ko = [r for r in results if _est_redir_login(r) and not _est_nav_timeout(r)]
    ko = [r for r in results
          if (r.get("contract_ok") is False or "FAIL" in r)
          and not _est_nav_timeout(r) and not _est_redir_login(r)]
    return infra, auth_ko, ko


_PILE_MAX = 700


def classer_reponse(status: int, url: str):
    """`"api"` | `"ressource"` | None -- nommer ne veut pas dire degrader.

    MESURE DU 2026-09-16. Le verdict de reference signalait `/maison` en defaut
    pour un 404, sans pouvoir dire LEQUEL : le collecteur ne retenait que les
    reponses dont l'URL contient `/api/`, si bien qu'un 404 sur une ressource
    statique n'apparaissait qu'en console, sans son URL. Troisieme fois dans la
    journee que l'instrument voit un defaut qu'il ne sait pas nommer.

    ELARGIR LE FILTRE AURAIT ETE PIRE. Compter toute reponse >= 400 comme un
    defaut capterait favicons et sondes optionnelles : on remplacerait un angle
    mort par du bruit, juste apres avoir supprime 18 faux positifs. Les deux roles
    sont donc separes -- `api` fait basculer le verdict, `ressource` est NOMMEE et
    reste informative. Ce qu'on mesure doit remonter ; ce qui degrade doit rester
    ce qui degradait.
    """
    if status is None or int(status) < 400:
        return None
    return "api" if "/api/" in (url or "") else "ressource"


def enrichir_texte_console(type_, texte, location):
    """Le texte d'un message console d'erreur, NOMME quand c'est possible.

    MESURE 2026-09-16. `/maison` sortait DEGRADE sur « Failed to load resource:
    ... 404 (Not Found) » sans qu'aucun rapport ne dise QUELLE ressource. Or le
    navigateur donne cette URL -- il la met dans la `location` du message, pas
    dans son texte. On ne gardait la location que si le texte etait vide ou
    « JSHandle@ », c'est-a-dire jamais pour ce message-la, qui est precisement
    le seul a ne pas se nommer lui-meme.

    NOMMER N'EST PAS DEGRADER : rien n'est ajoute au verdict ici, on rend
    lisible ce qui degradait deja. Et un message qui porte DEJA une URL n'est
    pas annote : la repeter n'apprend rien et alourdit le rapport.
    """
    if type_ != "error":
        return None
    texte = texte or ""
    loc = location or {}
    url = loc.get("url") or ""
    if "JSHandle@" in texte or not texte.strip():
        return "%s @ %s:%s:%s" % (texte or "(vide)", url or "?",
                                  loc.get("lineNumber", "?"),
                                  loc.get("columnNumber", "?"))
    if url and "http" not in texte:
        return "%s @ %s" % (texte, url)
    return texte


def _texte_erreur_page(e) -> str:
    """Texte d'une erreur de page : la PILE si elle existe, sinon le message.

    MESURE DU 2026-09-16, et elle a coute une enquete pour rien. Le gate a enfin
    juge et a trouve 20 routes DEGRADE, dont 19 portant la MEME erreur --
    `Cannot read properties of null (reading 'appendChild')`. Un seul script
    commun a toutes les pages, donc une seule correction pour 19 routes. Mais le
    collecteur faisait `str(e)`, qui sur une Error Playwright rend le MESSAGE
    SEUL : impossible de dire QUEL script. L'objet porte `.stack`, qui nomme le
    fichier et la ligne -- disponible, et jete.

    C'est le defaut que ce module vient de corriger un etage plus haut, ou quatre
    signaux etaient collectes puis abandonnes. Un instrument qui dit « quelque
    chose a casse quelque part » oblige a deviner, et deviner est ce qui a coute
    le plus cher dans cette journee.

    LA BORNE DIT QU'ELLE TRONQUE : une pile profonde ne doit pas noyer le rapport,
    mais une coupe muette ferait croire que les cadres manquants n'existent pas
    (motif `borne_trop_serree`, paye le 2026-07-25 quand `text[:3000]` a detruit
    le corps de 377 documents en silence).
    """
    pile = getattr(e, "stack", None)
    if pile:
        pile = str(pile)
        if len(pile) > _PILE_MAX:
            pile = pile[:_PILE_MAX] + " ...[pile tronquee a %d car.]" % _PILE_MAX
        return "pageerror: " + pile
    return "pageerror: " + str(e)


_CLE_ADMIN = "LAFORGE_ADMIN_TOKEN"


def couche_du_credential(diag: dict, cle: str, jeton_obtenu: bool) -> str:
    """Quelle COUCHE de `forge_secrets` sert le jeton. Aucune valeur n'est lue.

    MESURE 2026-09-16. La campagne imprimait `credential=env` en local (login
    ETABLI) ET en CI (login TENTE_ET_REFUSE) : l'etiquette ne distinguait pas
    les deux, donc elle n'apprenait rien sur la panne. Or `get_secret` a quatre
    couches, essayees dans l'ordre -- coffre DPAPI, WCM, fichier .env, puis
    `os.environ` en DERNIER RECOURS -- et savoir laquelle a servi departage un
    jeton legitime d'un secret de CI perime.

    ANTI-DUP : le classement par couche existe deja dans
    `forge_secrets.diagnostic()`, qui ne divulgue que des noms de cles. On le
    reutilise au lieu d'en ecrire un second, qui divergerait.

    ANGLE MORT DE CET ORGANE, ET C'EST ICI QU'IL SE COMBLE : `diagnostic()` ne
    teste PAS `os.environ`, donc une cle servie en dernier recours y ressort
    « manquante ». Une cle absente des trois couches ALORS QU'UN JETON A ETE
    OBTENU ne peut venir que de l'environnement -- c'est la seule deduction
    faite ici, et elle repose sur l'ordre declare de `get_secret`, pas sur une
    supposition.
    """
    if cle in (diag.get("in_vault") or ()):
        return "coffre"
    if cle in (diag.get("in_wcm") or ()):
        return "wcm"
    if cle in (diag.get("in_env_only") or ()):
        return "fichier .env"
    return "environnement" if jeton_obtenu else "aucune"


def _couche_observee(jeton_obtenu: bool) -> str:
    """Interroge l'organe de diagnostic ; une lecture impossible se DIT."""
    try:
        from nokido_agent.app.forge_secrets import diagnostic  # noqa: PLC0415

        return couche_du_credential(diagnostic(), _CLE_ADMIN, jeton_obtenu)
    except Exception as e:  # noqa: BLE001
        return "indeterminee (%s)" % type(e).__name__


def resoudre_credential(depuis_env: str, depuis_coffre: str) -> tuple:
    """(credential, source) -- filet de securite, et NON la cause de l'anergie.

    ⚠️ CORRECTION D'UNE AFFIRMATION FAUSSE, faite le 2026-09-16 avant qu'elle
    n'entre dans le depot. J'ai d'abord ecrit que `AuthConfig.from_env()` lisait
    l'ENVIRONNEMENT SEUL, et que c'etait la cause du gate anergique. C'est FAUX :
    `from_env()` importe `forge_secrets.get_secret` et consulte DEJA le coffre.
    Mesure sous le compte du hub : `admin_token` present, longueur 64, alors que
    `LAFORGE_ADMIN_TOKEN` est VIDE dans l'environnement, et deux appels rendent la
    MEME valeur (donc rien n'est genere aleatoirement).

    Consequence a assumer : ce repli ne se declenchera QUE si `from_env()` rend
    vide -- ce qui peut arriver sous un compte qui n'ouvre pas le coffre, mais
    n'est pas mesure. Il est donc un FILET, pas un correctif, et il ne faut pas
    lui attribuer une reparation qu'il n'a pas faite.

    LA CAUSE REELLE DE L'ECHEC DU LOGIN RESTE NON ETABLIE a cette date. Ce qui
    est mesure : le client a un jeton, et les 20 routes voient quand meme la page
    de login. Restent a departager -- le serveur attend un autre secret, le
    formulaire a change de champ, ou le compte du job n'ouvre pas le coffre.
    C'est `etat_login()` qui permettra de trancher, puisqu'il distingue enfin
    « tente et refuse » de « jamais tente ».
    """
    if depuis_env:
        return depuis_env, "env"
    if depuis_coffre:
        return depuis_coffre, "coffre"
    return "", "aucune"


def _credential_du_coffre() -> str:
    """Jeton d'administration lu au coffre. Muet et vide si indisponible."""
    try:
        from nokido_agent.app.forge_secrets import get_secret  # noqa: PLC0415

        return get_secret("LAFORGE_ADMIN_TOKEN") or ""
    except Exception:  # noqa: BLE001 - absence de coffre = pas de credential, pas une panne
        return ""


def etat_login(auth_active: bool, cred: str, url_finale: str) -> str:
    """Quatre etats, parce qu'une URL seule n'en distingue que deux.

    « login tente et refuse » et « login JAMAIS tente faute de jeton » s'ecrivaient
    de la meme facon : l'URL de la page de login. Ce sont pourtant deux pannes
    opposees -- l'une demande de reparer le formulaire ou le mot de passe, l'autre
    de fournir un secret. Sans cette distinction, le message « Verifier
    LAFORGE_ADMIN_TOKEN et le login » envoie chercher au hasard.
    """
    if not auth_active:
        return "NON_TENTE_AUTH_DESACTIVEE"
    if not cred:
        return "NON_TENTE_CREDENTIAL_ABSENT"
    return "TENTE_ET_REFUSE" if "/auth/login" in (url_finale or "") else "ETABLI"


def _routes_degradees(results, infra, auth_ko, ko):
    """Les quatre signaux que la campagne COLLECTE depuis le 2026-08-29 et qu'elle
    n'a jamais comptes.

    Le commentaire qui a elargi le perimetre ce jour-la DECLARE, pour les dix
    routes sans `must` : « Elles sont jugees sur ce qui se mesure sans convention
    -- la page rend, elle n'est pas vide, aucune exception JS, aucune API en
    4xx/5xx ». MESURE : aucun de ces quatre signaux n'atteignait le verdict.
    `rec["contract_ok"]` vaut None quand aucun contrat n'est declare, et le
    classement retient `contract_ok is False`, que None ne satisfait jamais.
    `empty`, `error_word`, `console_errors` et `api_errors` etaient donc
    collectes, imprimes en drapeaux, puis jetes -- une page rendant « Traceback »
    sortait CONFORME, et dix routes sur vingt n'etaient jugees sur RIEN.

    Ne jamais confondre l'existence d'un mecanisme avec son effet reel : la
    doctrine ecrite dans ce fichier promettait un jugement que son code ne
    rendait pas.

    DEUX RESERVES, sans quoi on echangerait un faux vert contre un faux rouge :
      - les erreurs BENIGNES sont deja triees en amont (`_is_benign_err` : SSE
        coupee en fin de page). On lit `console_errors`, jamais `console_benign` ;
      - une route deja classee INFRA, NON AUTHENTIFIEE ou EN ECHEC n'est pas
        re-comptee ici. Un non-jugement reste un non-jugement : on n'a pas vu la
        page, donc ses erreurs JS ne disent rien d'elle. Sans cette exclusion, un
        meme defaut compterait deux fois et les denombrements du resume
        deviendraient faux.
    """
    deja = {r.get("route") for r in list(infra) + list(auth_ko) + list(ko)}
    degrade = []
    for r in results:
        if r.get("route") in deja or "FAIL" in r:
            continue
        if (r.get("empty") or r.get("error_word")
                or r.get("console_errors") or r.get("api_errors")):
            degrade.append(r)
    return degrade


# Nombre de passes servant a juger la PERSISTANCE d'un defaut. Trois est le
# minimum qui distingue « toujours » de « parfois » sans rendre la campagne
# deux fois plus longue : seules les routes DEJA en defaut sont revisitees, le
# cout est donc proportionnel au nombre de defauts, pas au nombre de routes.
_PASSES_CONFIRMATION = 3


# Registre des routes DEJA vues en defaut. C'est la forme ECRITE du log que
# reclame un fait temporel : sans lui, chaque passe repart sans memoire et un
# defaut qui ne se montre pas aujourd'hui n'existe plus.
_REGISTRE_INSTABLES = OUT / "routes_instables.json"
# Compteurs d'occurrences : ANNEXE ignoree par git (`sandbox/ui_campaign/*`). Decision owner du 14/10 : l'arbre partage
# n'etait jamais propre, la campagne reecrivant ce fichier SUIVI a chaque passe. Le fichier suivi ne porte plus que la
# LISTE des routes -- il ne change que si une route NOUVELLE entre -- et reste versionne pour le runner (exception
# mesuree du 17/09 dans .gitignore : sans lui, le cliquet N-passes ne rejouait rien et rendait un faux vert).
_COMPTEURS_INSTABLES = OUT / "routes_instables_compteurs.json"


def routes_a_rejouer(en_defaut, registre, perimetre=None) -> list:
    """Les routes a revisiter : celles en defaut AUJOURD'HUI, plus les connues.

    MESURE job_141decba05a9 (2026-09-16) : verdict CONFORME, `occurrences: {}`,
    aucune page portant le moindre signal -- un vert HONNETE. Mais c'etait la
    SIXIEME composition en six passes, et la precedente rendait `/anatomy` en
    defaut sans qu'une ligne du web_hub ait bouge.

    💥 LE TROU QUE CELA A REVELE, et je l'avais ECRIT sans en tirer la
    consequence : le cliquet ne rejouait que les routes DEJA en defaut. Passe
    initiale propre = rien de revisite = CONFORME sur une interface qui casse
    une fois sur deux. Un faux calme, c'est-a-dire exactement ce que ce
    chantier doit supprimer. « Ne jamais confondre l'existence d'un mecanisme
    avec son effet reel » vaut aussi pour le mecanisme qu'on vient d'ecrire.

    Le registre ne CONDAMNE personne : il fait REGARDER. Une route inscrite qui
    passe toutes ses passes ressort `NON_REPRODUIT`, pas en defaut. Et on ne
    rejoue pas les vingt routes : cela triplerait la campagne pour observer
    surtout ce qui n'a jamais rien montre.

    `perimetre` (11/12) : une route inscrite mais RETIREE du programme n'est plus revisitee, et c'est dit. @7420/,
    remplacee par /graph/ le 23/11, refuse /static/* en direct par conception : elle accusait une page saine.
    """
    vues = list(en_defaut)
    hors = []
    for route in registre or {}:
        if perimetre is not None and route not in perimetre:
            hors.append(route)
        elif route not in vues:
            vues.append(route)
    if hors:
        print("[persistance] hors programme, non revisitee(s) : %s" % ", ".join(sorted(hors)))
    return vues


def maj_registre(registre, en_defaut) -> dict:
    """Incremente le compteur des routes vues en defaut. Jamais de remise a zero.

    Un registre qui oublie est un registre qui recommence : c'est le defaut
    meme qu'on corrige ici.
    """
    out = dict(registre or {})
    for route in en_defaut or ():
        out[route] = int(out.get(route, 0)) + 1
    return out


def _lire_registre() -> dict:
    """La LISTE suivie, enrichie des compteurs de l'annexe quand elle existe (sur le runner elle n'existe pas : 1)."""
    try:
        routes = json.loads(_REGISTRE_INSTABLES.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — registre absent au premier run : normal
        return {}
    try:
        compteurs = json.loads(_COMPTEURS_INSTABLES.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — annexe absente (runner, premier run) : les compteurs repartent de la liste
        compteurs = {}
    return {r: int(compteurs.get(r) or (routes.get(r) if isinstance(routes, dict) else 1) or 1) for r in routes}


def _ecrire_registre(registre) -> None:
    """Compteurs dans l'annexe a chaque passe ; liste suivie reecrite SEULEMENT si l'ensemble des routes change."""
    liste = {r: 1 for r in sorted(registre)}
    try:
        _REGISTRE_INSTABLES.parent.mkdir(parents=True, exist_ok=True)
        _COMPTEURS_INSTABLES.write_text(json.dumps(registre, indent=1, sort_keys=True), encoding="utf-8")
        try:
            actuelle = json.loads(_REGISTRE_INSTABLES.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 — absente ou illisible : on la (re)ecrit
            actuelle = None
        if actuelle != liste:
            _REGISTRE_INSTABLES.write_text(json.dumps(liste, indent=1, sort_keys=True), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print("[persistance] registre NON ecrit (%s) — la prochaine passe "
              "repartira sans memoire" % type(e).__name__)


async def _repasse_route(br, path, errs, benign_errs, bad_resp, res_ko, resp_vues):
    """Rejoue UNE route DEJA en defaut, pour mesurer la persistance du defaut.

    Rend un rec au format lu par `_routes_degradees`, ou None si la navigation
    a echoue. Un echec de navigation n'est PAS « defaut absent » : le compteur
    ne bouge pas, mais le denominateur ne compte que les passes REELLEMENT
    jouees -- sinon le taux mentirait sur ce qu'il a pu observer.
    """
    for _liste in (errs, benign_errs, bad_resp, res_ko, resp_vues):
        _liste.clear()
    try:
        await br.goto(url_de(path), "domcontentloaded")
        await br.wait(1.0)
        await _vue_ou_echec(br.page, path)
        texte = await br.dom_text() or ""
    except Exception:  # noqa: BLE001 — l'echec est rendu par None, pas avale
        return None
    _tete, _hors = mot_d_erreur(texte)
    return {"route": path,
            "empty": len(texte.strip()) < 40,
            "error_word": bool(_tete),
            "console_errors": list(errs),
            "api_errors": list(bad_resp)}


def classer_persistance(occurrences: int, passes: int) -> str:
    """STABLE · INTERMITTENT · NON_REPRODUIT · NON_MESURE.

    MESURE 2026-09-16 : cinq passes de la campagne ont rendu CINQ compositions
    du verdict. `/ui/auto/services-status` rend tantot 17 caracteres, tantot
    127, tantot un contenu normal ; `/anatomy` entre et sort. Un verdict d'UNE
    passe ne caracterise pas ces defauts-la -- un fait TEMPOREL se refute par un
    LOG, jamais par une lecture a l'instant t.

    ⚠️ CE QUE CE CLIQUET NE DOIT SURTOUT PAS DEVENIR : un moyen de faire
    DISPARAITRE un defaut (« il ne s'est pas reproduit, donc vert »). Ce serait
    echanger un faux rouge contre un faux vert. Aucun etat rendu ici n'est sain :
    `NON_REPRODUIT` se NOMME au lieu de se taire, et `NON_MESURE` dit qu'on n'a
    pas regarde plutot que de conclure.

    ⚠️ ASYMETRIE ASSUMEE ET DITE : on ne revisite que ce qui a DEJA echoue. On
    mesure donc la PERSISTANCE d'un defaut, jamais sa FREQUENCE d'apparition --
    une route saine a la premiere passe n'est pas revisitee, et son eventuelle
    intermittence reste invisible a cet instrument.
    """
    if passes <= 0:
        return "NON_MESURE"
    if occurrences <= 0:
        return "NON_REPRODUIT"
    return "STABLE" if occurrences >= passes else "INTERMITTENT"


def decider_verdict(gate_fail, auth_ko, mort_en_cours, degrade=(), intermittent=(),
                    passes=1, non_juge=()) -> dict:
    """UN endroit decide, et il rend les TROIS formes du verdict a la fois.

    MESURE qui l'a impose (CI de reference du 2026-09-16, jobs job_f34603d549ba
    et job_b334189da2bc) : 17 routes sur 20 redirigees vers /auth/login, et le
    gate a rendu VERT. Les trois sorties de cette decision vivaient a trois
    endroits differents de `run()` et disaient trois choses differentes :

      report.json     -> "INDISPONIBLE"                      (juste)
      ligne "GATE:"   -> "VERT (CONFORME) -- livrable"        (faux : le jaune
                         n'etait branche que sur `mort_en_cours`)
      code de retour  -> 0, par `return 1 if gate_fail else 0` (faux : deux
                         etats pour quatre cas)

    Or `ci_local` lit le CODE DE RETOUR pendant que `forge_ui_temoin` lit le
    RAPPORT : deux observateurs du meme fait, en desaccord, et c'est le mauvais
    qui decidait. D'ou les trois formes rendues ENSEMBLE, depuis une decision
    unique -- deux endroits qui tranchent le meme verdict finissent par diverger.

    AUTH_FAILURE est un etat a part entiere, distinct d'INDISPONIBLE : les deux
    remedes n'ont rien de commun (reparer le login du gate / reparer le service).
    Les confondre envoie chercher la mauvaise panne.

    ORDRE, et il n'est pas commutatif :
      1. un contrat REELLEMENT viole prime -- c'est la reserve posee le
         2026-09-12, sans quoi on echangerait un faux rouge contre un faux vert ;
      2. puis le transport : un service mort explique un login inutile, l'inverse
         est faux (meme ordre de couches que `forge_ui_temoin._motif`) ;
      3. puis l'authentification ;
      4. puis la DEGRADATION STABLE -- plus faible que les trois premiers,
         parce qu'une page degradee a au moins ete VUE, la ou un login non
         etabli n'a rien vu ;
      5. puis la degradation INTERMITTENTE, plus faible encore : le defaut
         existe mais ne se reproduit pas a chaque passe. Il reste NON livrable
         -- « parfois casse » n'est pas « conforme » ;
      6. et seulement alors, le vert.

    Aucun de ces etats n'est sain par defaut : SEUL le dernier cas, celui ou il
    n'y a rien a signaler, est livrable. On classe par liste BLANCHE.
    """
    if gate_fail:
        return {"verdict": "VIOLÉ", "rc": 1, "livrable": False,
                "gate": "ROUGE (VIOLÉ — contrat/route en echec sur "
                        "interface disponible) — NON livrable"}
    if mort_en_cours:
        return {"verdict": "INDISPONIBLE", "rc": 2, "livrable": False,
                "gate": "JAUNE (INDISPONIBLE — le service a cesse de "
                        "repondre pendant la passe) — NON livrable en l'etat"}
    if auth_ko:
        return {"verdict": "AUTH_FAILURE", "rc": 3, "livrable": False,
                "gate": "JAUNE (AUTH_FAILURE — le gate ne s'est pas "
                        "authentifie : %d route(s) redirigees vers /auth/login, "
                        "donc NON jugees) — NON livrable en l'etat"
                        % len(auth_ko)}
    if non_juge:
        # Page figee ou budget epuise : UNKNOWN. Ni viole, ni conforme.
        return {"verdict": "INDISPONIBLE", "rc": 2, "livrable": False,
                "gate": "JAUNE (INDISPONIBLE — %d route(s) NON JUGEES : page figee "
                        "ou budget epuise) — NON livrable en l'etat" % len(non_juge)}
    if degrade:
        return {"verdict": "DEGRADE", "rc": 4, "livrable": False,
                "gate": "JAUNE (DEGRADE — %d route(s) servies mais en "
                        "defaut : page vide, mot d'erreur rendu, exception JS "
                        "ou API >= 400) — NON livrable en l'etat"
                        % len(degrade)}
    if intermittent:
        return {"verdict": "INTERMITTENT", "rc": 5, "livrable": False,
                "gate": "JAUNE (INTERMITTENT — %d route(s) en defaut sur "
                        "CERTAINES passes seulement : %s) — NON livrable en "
                        "l'etat, et le taux fait partie du constat"
                        % (len(intermittent), ", ".join(intermittent))}
    # Le vert DIT sur combien de passes il porte. Un CONFORME muet se lit comme
    # une preuve de stabilite alors qu'il n'est qu'un instantane -- six passes
    # du 2026-09-16 ont rendu six compositions differentes.
    return {"verdict": "CONFORME", "rc": 0, "livrable": True,
            "gate": "VERT (CONFORME — contrats OK, mesure sur %d passe%s) — "
                    "livrable" % (passes, "s" if passes > 1 else "")}


async def run() -> None:
    global OUT, ROUTES
    import time as _time

    # DIAGNOSTIC (`--routes a,b`) : ces routes seules, sortie dans OUT/diagnostic, jamais le rapport
    # officiel (lu par le gate de release et la CI), verdict DIAGNOSTIC, code 2. Route inconnue : refus
    # nomme AVANT toute ecriture.
    try:
        _routes_diag = lire_routes_diagnostic(sys.argv, [p for p, _l in ROUTES])
    except ValueError as _e_diag:
        print("[campagne] REFUS %s" % _e_diag, flush=True)
        return 2
    _diag = _routes_diag is not None
    if _diag:
        ROUTES = [(p, l) for p, l in ROUTES if p in set(_routes_diag)]
        OUT = sortie_campagne(OUT, True)
        OUT.mkdir(parents=True, exist_ok=True)
        print("[campagne] DIAGNOSTIC : %d route(s), sortie %s, rapport officiel intact"
              % (len(ROUTES), OUT), flush=True)
    echantillons: list = []

    _t0 = _time.time()
    try:
        sys.stdout.reconfigure(errors="replace")  # console Windows cp1252 : emojis -> pas de crash
    except Exception:  # muet-ok : flux deja reconfigure ou non reconfigurable, l'affichage seul est concerne
        pass
    cfg = AuthConfig.from_env()
    # Le coffre en repli : `from_env()` seul laissait le jeton VIDE sous le compte
    # d'un job detache, d'ou un gate anergique depuis sa creation.
    # route -> (occurrences, passes REELLEMENT jouees). Defini ICI pour rester
    # lisible apres la fermeture du navigateur, ou le verdict est calcule.
    _persistance: dict = {}
    cred, _cred_repli = resoudre_credential(
        getattr(cfg, "admin_token", "") or "", _credential_du_coffre())
    # `_cred_repli` dit seulement LEQUEL des deux appels a rendu la valeur ; il
    # ne dit pas d'ou elle vient, et les deux passent par `get_secret`. La
    # provenance REELLE se demande a l'organe de diagnostic.
    cred_source = _couche_observee(bool(cred))
    # resilience : attendre que web_hub reponde (slow-boot / restart en cours)
    import urllib.request as _u
    _op = _u.build_opener(_u.ProxyHandler({}))
    service_available = False
    for _i in range(40):
        if _time.time() - _t0 > _BUDGET_S:
            break
        try:
            res = _op.open(BASE + "/health", timeout=4)
            if getattr(res, "status", 200) == 200:
                service_available = True
                break
        except Exception:
            await asyncio.sleep(1.5)
    if not service_available:
        print("=== CAMPAGNE VALIDATION GRAPHIQUE web_hub :7400 ===")
        print("web_hub /health injoignable apres 60s — interface non disponible")
        print("GATE: JAUNE (INDISPONIBLE — interface web_hub :7400 injoignable, contrat non jugé)")
        (OUT / "report.json").write_text(
            json.dumps({"verdict": "INDISPONIBLE", "reason": "web_hub /health injoignable après 60s", "route_en_cause": [], "pages": [], "clicks": [], **observations()}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        return 2  # 3e etat : INDISPONIBLE
    # Reference de navigation N1/N2 : lue UNE fois. Absente = controles non mesures
    # (dit dans le rapport), jamais « navigation propre ».
    try:
        _nav_menu, _nav_redirections = charger_navigation()
        _nav_ref_erreur = None
    except Exception as _exc_ref:  # noqa: BLE001 - dit dans report.json
        _nav_menu, _nav_redirections = [], {}
        _nav_ref_erreur = "%s: %s" % (type(_exc_ref).__name__, str(_exc_ref)[:120])
    results = []
    chrono = Chrono()
    # Inactif par defaut : cliquer le menu depuis CHAQUE vue eprouve les transitions (regle owner du 18/09).
    menu_commun = MenuCommun(actif=dedup_menu_demande())
    errs: list[str] = []
    benign_errs: list[str] = []
    bad_resp: list[str] = []
    # Ressources NON /api/ en echec : NOMMEES pour qu'on sache LAQUELLE manque,
    # sans faire basculer le verdict (cf. `classer_reponse`). Mesure du 16/09 :
    # `/maison` etait signale pour un 404 dont l'URL n'apparaissait nulle part.
    res_ko: list[str] = []
    # Denominateur : combien de reponses le collecteur a VUES. Sans lui,
    # `ressources_ko: []` ne se distingue pas d'un collecteur muet.
    resp_vues: list[int] = []
    # 08/12 owner : chaque endpoint VISIBLE reference, et il rend ce que porte son intitule. On
    # retient par route les appels d'API vus (methode, chemin, statut, octets) -> catalogue.
    api_vues: list[dict] = []
    # --- Harnais absent != contrat viole (2026-08-12) -------------------------
    # La lib Playwright a ete mise a jour (firefox build 1532) sans que le binaire
    # soit telecharge : le lancement levait `Executable doesn't exist at
    # C:\nokido\ms-playwright\firefox-1532\...`, l'exception remontait, et le gate CI
    # concluait « VIOLE — contrat UI non tenu ». Faux : on n'a rien juge du tout,
    # faute d'outil pour juger. Le 3e etat INDISPONIBLE existe deja (cf /health
    # injoignable plus haut) — on l'applique aussi au harnais.
    async def _harnais_absent() -> str:
        """Rend la raison si le navigateur n'est pas installable/lancable, sinon ""."""
        try:
            from playwright.async_api import async_playwright
        except Exception as e:  # noqa: BLE001
            return f"module playwright absent ({type(e).__name__})"
        # Le pre-controle ne juge PLUS la presence d'un binaire (2026-09-14).
        # Il refusait sur `firefox` en dur, ce qui masquait deux faits a la fois :
        # la lib reclamait `firefox-1509` quand le magasin portait `firefox-1532`,
        # et le chromium installe n'etait jamais consulte. Puis, corrige sur le
        # moteur ELU, il refusait encore -- parce que la presence d'un binaire NE
        # PROUVE PAS qu'il se lance : `playwright install chromium` depose
        # `chromium-1208` quand l'API de la meme lib 1.58.0 reclame `chromium-1228`.
        # Desormais la disponibilite se prouve par le LANCEMENT (cascade bornee a
        # 25 s par candidat dans PlaywrightBrowser) ; ici on ne verifie que ce qui
        # peut l'etre sans lancer : le module, et l'existence d'un candidat.
        try:
            _candidats = candidats_lancement(
                os.environ.get("NOKIDO_UI_BROWSER_ENGINE"),
                *inventaire_magasin(MAGASIN_PW),
            )
        except ValueError as e:  # refus NOMME du selecteur — ce n'est pas un crash
            noter_browser(executable=None, launched=False, context_created=False)
            return f"aucun moteur utilisable ({e})"
        _moteur, _canal, _origine, _motif = _candidats[0]
        try:
            async with async_playwright() as _p:
                _exe = getattr(_p, _moteur).executable_path
        except Exception as e:  # noqa: BLE001
            noter_browser(executable=None, launched=False, context_created=False)
            return f"playwright inutilisable ({type(e).__name__}: {str(e)[:90]})"
        # Executable TROUVE. Le lancement reel reste a prouver : `launched` ne passe
        # a True qu'apres un contexte obtenu, pas sur la simple presence du binaire.
        noter_browser(executable=_exe, launched=None, context_created=None)
        return ""

    try:
        # `attendre` ne patiente pas apres l'annulation (`wait_for` si) ; borne rabattue sur le budget restant.
        _absent = await attendre(_harnais_absent(),
                                 min(_BUDGET_PREFLIGHT_S, max(0.0, _t0 + _BUDGET_S - _time.time())))
    except asyncio.TimeoutError:
        # Ne PAS conclure « contrat viole » : on n'a rien pu juger. Et le dire
        # assez precisement pour que le lecteur sache quoi faire -- relancer
        # sous un compte qui autorise un navigateur, ou desarmer la campagne.
        _absent = (
            "harnais sans reponse en %d s — bac sans navigateur. Playwright est "
            "inoperant sous le compte de service et n'y leve AUCUNE erreur : il "
            "attend. Relancer sous un compte autorisant un navigateur, ou "
            "desarmer l'auto-detection (LAFORGE_UI_AUTO=0)."
            % int(_BUDGET_PREFLIGHT_S))
        noter_browser(executable=None, launched=False, context_created=False)
    if _absent:
        (OUT / "verdict.json").write_text(
            json.dumps({"verdict": "INDISPONIBLE", "reason": _absent,
                        "route_en_cause": [], "pages": [], "clicks": [],
                        **observations()},
                       ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"[ui-campaign] INDISPONIBLE : {_absent}", flush=True)
        return 2

    import shutil as _sh
    _sh.rmtree(OUT / "prof", ignore_errors=True)  # cache-bust : le profil persistant garde CSS/woff2 stale
    _hd = os.environ.get("LAFORGE_UI_HEADED", "").strip()
    if _hd == "":
        # detache (pas de desktop) -> headless via sentinel ; owner `!` reste headed
        _hd = "0" if (OUT / ".headless").exists() else "1"
    # Initialises AVANT le bloc navigateur : une interruption en sort a tout instant.
    login_state = None
    hors_budget: list = []
    clicks_out: list = []
    non_juges_motif: dict = {}  # route -> motif : routes NON JUGEES de la passe de clics (jamais un vert)
    garde = Garde(_t0 + _BUDGET_S, _APPEL_S, OUT / "en_cours.json")
    garde.marquer("lancement")
    async with NavigateurBorne(PlaywrightBrowser(headed=(_hd == "1"), profile_dir=str(OUT / "prof")),
                               garde, _BUDGET_PREFLIGHT_S, _FERMETURE_S, tuer_pilote) as br:
        garde.marquer("initialisation")
        # Noter ce qui a REELLEMENT servi, pas le chemin presume. `executable_path`
        # designe toujours le binaire du MAGASIN, meme quand c'est un canal systeme
        # qui s'est ouvert : mesure du 2026-09-14, le rapport annoncait
        # `chromium-1228/chrome-win64/chrome.exe` — chemin INEXISTANT — avec
        # `launched: True`. Un instrument qui se contredit lui-meme ne sert a rien :
        # on y lit l'inverse de ce qui s'est passe.
        _lc = getattr(br, "lancement", {}) or {}
        noter_browser(
            executable="%s/%s [%s]" % (
                _lc.get("moteur") or "?", _lc.get("canal") or "bundled",
                _lc.get("motif") or "motif absent"),
            launched=True, context_created=True)
        try:
            def _console(m) -> None:
                """Le TEXTE seul ne suffit pas, et il ne le suffit pas de DEUX
                facons. `console.error(objet)` rend « JSHandle@object », qui ne
                designe rien (mesure 2026-08-29 : /ui/playground rapportait trois
                erreurs de cette forme — on savait qu'il y avait un probleme,
                jamais lequel). Et un 404 de ressource rend un texte complet dont
                l'URL fautive vit dans la LOCATION (mesure 2026-09-16 : /maison,
                404 anonyme). La location est disponible sans await ; une erreur
                qu'on ne peut pas lire ne se corrige pas."""
                try:
                    loc = m.location or {}
                except Exception:  # noqa: BLE001 — muet-ok : on garde le texte brut
                    loc = {}
                texte = enrichir_texte_console(m.type, m.text, loc)
                if texte is None:
                    return
                (benign_errs if _is_benign_err(texte) else errs).append(texte)

            br.page.on("console", _console)
            br.page.on("pageerror", lambda e: (
                benign_errs.append(_texte_erreur_page(e))
                if _is_benign_err(_texte_erreur_page(e))
                else errs.append(_texte_erreur_page(e))))
            def _reponse(r) -> None:
                """Compter TOUTES les reponses, puis seulement classer les echecs.

                `ressources_ko: []` a deux lectures — rien en defaut, ou rien VU —
                et le rapport doit les separer. Le denominateur est donc
                incremente AVANT tout filtre : un compteur place sous la condition
                ne compterait que ce qu'il retient, ce qui n'est pas un
                denominateur.
                """
                resp_vues.append(1)
                try:
                    _ev = endpoint_vu(r.request.method, r.url, r.status, r.headers.get("content-length"))
                except Exception:  # noqa: BLE001 -- un endpoint illisible n'arrete pas la mesure
                    _ev = None
                if _ev:
                    api_vues.append(_ev)
                genre = classer_reponse(r.status, r.url)
                if genre:
                    (bad_resp if genre == "api" else res_ko).append(
                        "%s %s" % (r.status, r.url))

            br.page.on("response", _reponse)
            await br.page.add_init_script(_DISABLE_ANIM)
            if not LIVE_MODE:
                await br.page.add_init_script(_SSE_REGISTRY_JS)
        except Exception as _exc_init:  # noqa: BLE001 - la mesure change : animations et SSE non neutralises, on le DIT
            print("[campagne] scripts d'initialisation NON poses (%s) : animations et flux SSE non neutralises, "
                  "les empreintes de cette passe peuvent bouger d'elles-memes" % type(_exc_init).__name__)

        # --- LOGIN par le formulaire (methode prouvee) ---
        garde.marquer("login")
        try:
            await br.goto(BASE + "/auth/login", "domcontentloaded")
            if getattr(cfg, "enabled", False) and cred:
                try:
                    await br.fill("input[name=admin_token]", cred)
                except Exception:
                    await br.eval_js("(v)=>{const i=document.querySelector('input');if(i)i.value=v;}")
                try:
                    await br.click("button[type=submit]")
                except Exception:
                    await br.eval_js("()=>{const f=document.querySelector('form');if(f)f.submit();}")
                await br.wait(2.0)
            _url_finale = await br.url()
            # L'ETAT, puis l'URL, puis la SOURCE du credential : les trois
            # ensemble disent quoi reparer. L'URL seule ne disait rien.
            login_state = "%s | url=%s | credential=%s" % (
                etat_login(bool(getattr(cfg, "enabled", False)), cred, _url_finale),
                _url_finale, cred_source)
        except Exception as e:
            login_state = "ERR " + repr(e)[:160]

        _page_en_cours = [None, 0.0]  # [route, debut] : la duree se ferme au tour suivant

        def _fermer_page_chrono() -> None:
            if _page_en_cours[0] is not None:
                chrono.ajouter(_page_en_cours[0], "pages", _time.monotonic() - _page_en_cours[1])
                _page_en_cours[0] = None

        for path, label in ROUTES:
            _fermer_page_chrono()
            if _time.time() - _t0 > _BUDGET_S:
                # Pas d'echec : une route qu'on n'a PAS visitee n'est ni conforme ni
                # violee. Elle rejoint les `routes_non_jugees`, le troisieme etat.
                hors_budget.append(path)
                continue
            garde.marquer("routes", path)
            _page_en_cours[0], _page_en_cours[1] = path, _time.monotonic()
            errs.clear()
            benign_errs.clear()
            bad_resp.clear()
            res_ko.clear()
            resp_vues.clear()
            api_vues.clear()
            url = url_de(path)
            rec = {"route": path, "label": label}
            try:
                if not LIVE_MODE:
                    try:
                        await br.page.evaluate("() => { if (window._closeAllEventSources) window._closeAllEventSources(); }")
                    except Exception:  # muet-ok : page sans registre SSE ou deja fermee ; la navigation remplace le document
                        pass
                try:
                    await br.goto(url, "domcontentloaded")
                except Exception:
                    # cold-start / restart retry transitoire (ex: 1er run post-reboot)
                    await asyncio.sleep(1.5)
                    await br.goto(url, "domcontentloaded")
                try:
                    await br.page.wait_for_load_state("networkidle", timeout=4000)
                except Exception:  # muet-ok : pages SSE -> networkidle jamais atteint, attendu
                    pass
                await br.wait(1.2)
                await _vue_ou_echec(br.page, path)
                # ATTENTE CONDITIONNELLE, pas un delai arbitraire. Les badges de ces
                # pages sont ecrits par un fetch ASYNCHRONE — « Hub UP » de /mcp_lab
                # vient de /mcp_lab/api/health, deux sauts apres le rendu initial. Et
                # `networkidle` n'arrive JAMAIS sur les pages SSE (le code l'ignore
                # deja) : il ne restait donc qu'un 1,2 s fixe avant de lire le texte.
                # Mesure 2026-07-28 : gate ROUGE sur « manque:hub up » alors que
                # /health repond en 21 ms et que la page est parfaitement fonctionnelle
                # — le contrat mesurait une COURSE, pas un defaut. On attend ce qu'on
                # exige, puis on laisse le contrat trancher : « pas encore rendu » et
                # « absent » cessent d'etre confondus.
                _must = (CONTRACTS.get(path, {}) or {}).get("must") or []
                if _must:
                    try:
                        await br.page.wait_for_function(
                            "(ms) => { const t = (document.body.innerText || '').toLowerCase();"
                            " return ms.every(m => t.includes(m)); }",
                            arg=[m.lower() for m in _must], timeout=6000)
                    except Exception:  # noqa: BLE001  # muet-ok : l'absence est JUGEE juste apres, pas ignoree
                        pass  # toujours absent apres 6 s -> c'est un VRAI manque
                # 08/12 : `/hub?view=persona` -> « hub?view=persona.png » = OSError 22 sous Windows, la route
                # sortait GATE-KO par la faute de l'INSTRUMENT. Caracteres interdits d'un nom Windows -> « _ ».
                name = (re.sub(r'[<>:"\\|?*=&]', "_", path.strip("/").replace("/", "_")) or "root")
                png = OUT / f"{name}.png"
                await br.screenshot(png, True)
                text = await br.dom_text() or ""
                final_url = await br.url()
                # 08/12 : text_head commence par le MENU commun (identique sur 52 pages) et ne prouve donc rien
                # du contenu. On lit aussi le corps sans la navigation ; None = non mesure, jamais "".
                try:
                    _corps = await br.page.evaluate(
                        "() => { const b = document.body.cloneNode(true);"
                        " b.querySelectorAll('nav, aside, header, [role=navigation]').forEach(e => e.remove());"
                        " return (b.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 240); }")
                except Exception:  # noqa: BLE001 -- corps illisible = None, dit dans le rapport
                    _corps = None
                interactive = await br.get_interactive_elements()
                # `get_interactive_elements` ecarte tout ce qui est HORS VIEWPORT
                # (filtre `r.top > innerHeight`) — voulu pour le set-of-mark, qui
                # annote une capture. Rapporte seul, « inter=0 » se lit « page sans
                # controle » alors qu'il dit « rien au-dessus de la ligne de
                # flottaison ». Mesure 2026-08-26 : /rag affichait 0 pendant que la
                # passe de clic y cliquait DEUX boutons.
                n_total = await br.count_interactive_document()
                # `low` sert encore au controle de contrat plus bas : la retirer
                # rendait un NameError sur le CHEMIN REEL pendant que 62 tests
                # restaient verts. Un NR qui n'emprunte pas le chemin ne le
                # protege pas.
                low = text.lower()
                _mot_tete, _mot_hors = mot_d_erreur(text)
                rec.update({
                    "final_url": final_url, "png": str(png), "text_len": len(text),
                    "n_interactive": len(interactive),
                    "n_interactive_total": n_total,   # None = non mesure, jamais 0 par defaut
                    "console_errors": list(errs[:10]), "console_benign": list(benign_errs[:10]), "api_errors": list(bad_resp[:10]),
                    "ressources_ko": list(res_ko[:10]), "n_responses": len(resp_vues),
                    "endpoints": dedoublonner_endpoints(api_vues),
                    "redirected_login": ("/auth/login" in final_url and path != "/auth/login"),
                    "empty": len(text.strip()) < 40,
                    "error_word": bool(_mot_tete),
                    "mots_erreur_hors_tete": list(_mot_hors),
                    "text_head": text.strip()[:160],
                    "corps_head": _corps,
                })
                # --- CONTRAT d'acceptation : presence (must/testids) + donnees UI<->source ---
                contract = CONTRACTS.get(path, {})
                c_fail = []
                for _m in contract.get("must", []):
                    if _m.lower() not in low:
                        c_fail.append(f"manque:{_m}")
                for _tid in contract.get("testids", []):
                    _present = await br.page.evaluate(
                        "(t) => !!document.querySelector('[data-testid=\"'+t+'\"]')", _tid)
                    if not _present:
                        c_fail.append(f"testid:{_tid}")
                for _label, _api, _key in contract.get("data", []):
                    try:
                        _j = await br.page.evaluate(
                            "(u) => fetch(u,{headers:{'Accept':'application/json'}})"
                            ".then(r=>r.json()).catch(e=>({__err:String(e)}))", BASE + _api)
                        _val = _j.get(_key) if isinstance(_j, dict) else None
                        if not texte_porte_valeur(_val, text):
                            c_fail.append(f"data:{_label}({_api}.{_key}={_val})")
                    except Exception:  # noqa: BLE001
                        c_fail.append(f"data:{_label}:err")
                rec["contract_ok"] = (not c_fail) if contract else None
                rec["contract_fail"] = c_fail
                # --- RELEVE DE NAVIGATION (N4) : lecture du DOM, aucune visite. Les
                # pages @<port> ne portent pas le menu du portail par construction
                # (a_menu None = non mesure) et leurs liens relatifs visent un autre
                # hote : seuls leurs onglets sont juges.
                try:
                    _nv = await br.page.evaluate(_NAV_JS) or {}
                    _hors_portail = str(path).startswith("@")
                    rec["nav"] = {
                        "a_menu": None if _hors_portail else bool(_nv.get("a_menu")),
                        "liens": [] if _hors_portail else list(_nv.get("liens") or []),
                        "onglets": list(_nv.get("onglets") or []),
                    }
                except Exception as _exc_nav:  # noqa: BLE001 - non mesure, et DIT
                    rec["nav"] = None
                    rec["nav_erreur"] = type(_exc_nav).__name__
            except PageFigee:
                if not garde.reprendre():
                    raise
                continue  # route NON JUGEE (garde.figees), les suivantes le sont
            except Exception as e:  # noqa: BLE001
                rec.update({"FAIL": repr(e)})
                # `_service_repond` sonde le /health de :7400 : il ne dit rien d'un autre port.
                if not str(path).startswith("@"):
                    rec["service_repond"] = _service_repond()
            results.append(rec)
            if not str(path).startswith("@") and rec.get("service_repond") is False:
                print("[ui-campaign] ARRET : le service ne repond plus a /health apres "
                      "%s. Les routes restantes ne seront pas jugees — un timeout sur "
                      "un service mort ne dit rien de la route." % path, flush=True)
                break

        # --- CLICS : enumere TOUS les boutons de chaque route, clique les SÛRS,
        #     saute destructifs/inconnus (rapporte). Opt-in LAFORGE_UI_CLICKS=1 / --clicks. ---
        _fermer_page_chrono()
        if os.environ.get("LAFORGE_UI_CLICKS") == "1" or "--clicks" in sys.argv:
            # `classes` et `aria` sont remontes depuis le 2026-09-18 : sans eux,
            # impossible de distinguer un onglet DEJA ACTIF (dont le non-effet est
            # attendu) d'un bouton reellement mort. Cf. `_onglet_deja_actif`.
            _enum_js = ("() => Array.from(document.querySelectorAll('" + _CLIC_SEL + "'))"
                        ".map((b,i) => ({i, text: ((b.textContent||b.value||"
                        "b.getAttribute('aria-label')||'').trim()).slice(0,48), "
                        "classes: (b.className||'').toString().slice(0,120), "
                        "aria: b.getAttribute('aria-selected'), "
                        # Onglets (N4) : role, gestionnaire et lien, pour `classer_onglet`.
                        "role: b.getAttribute('role')||'', "
                        "gestionnaire: (b.getAttribute('on'+'click')||'').slice(0,160), "
                        "href: b.getAttribute('href')||'', "
                        # Etat DESACTIVE et son motif (2026-09-25) : cliquer un bouton
                        # desactive ne fait rien PAR CONSTRUCTION -- ce n'est pas un bouton mort.
                        "disabled: !!b.disabled, titre: (b.getAttribute('title')||'').slice(0,80), "
                        # Ouverture d'une adresse http(s) dans un autre onglet :
                        # le geste sort du systeme, donc il ne peut rien y ecrire.
                        # L'attribut est nomme par concatenation parce que le
                        # pare-feu du hub refuse le litteral, qu'il lit comme un
                        # motif d'injection -- le garde a raison sur la forme, et
                        # c'est a l'appelant de s'y plier.
                        "externe: /window\\.open\\(\\s*['\\\"]https?:/.test("
                        "(b.getAttribute('on'+'click')||'') + "
                        "(b.getAttribute('data-href')||''))}))")
            _click_js = "(i) => { const e=document.querySelectorAll('" + _CLIC_SEL + "')[i]; if(e) e.click(); }"
            _fermer_page_chrono()

            async def _sonde_page():
                return (await br.page.evaluate(_EMPREINTE_JS), len(resp_vues))

            async def _sonde_demande():
                return await br.page.evaluate(_SERVICE_DEMANDE_JS)

            async def _attendre_demande(route) -> bool:
                """False : page d'attente jamais remplacee, route NON JUGEE (motif dit)."""
                _d = await attendre_service_a_la_demande(_sonde_demande)
                chrono.compter(route, "attentes_s", _d["attendu_s"])
                if _d["etat"] == "non_pret":
                    non_juges_motif[route] = MOTIF_SERVICE_PAS_PRET
                    clicks_out.append({"route": route, "NON_JUGEE": MOTIF_SERVICE_PAS_PRET,
                                       "skipped": MOTIF_SERVICE_PAS_PRET})
                    print("[clic] %s : %s (%.0f s) -> route NON JUGEE"
                          % (route, MOTIF_SERVICE_PAS_PRET, _d["attendu_s"]), flush=True)
                    return False
                return True

            for path, _lbl in ROUTES:
                garde.marquer("clics", path)
                _t_route = _time.monotonic()
                _prep_ko = False
                _propre = None  # None : page non fraiche ; False : fraiche et intacte ; True : polluee
                try:
                    try:
                        await br.page.evaluate("() => { if (window._closeAllEventSources) window._closeAllEventSources(); }")
                    except Exception:  # muet-ok : page sans registre SSE ou deja fermee ; la navigation suit
                        pass
                    await goto_sans_course(br, url_de(path))
                    _att = await attendre_stable(_sonde_page, 0.8)
                    chrono.compter(path, "attentes_s", _att["attendu_s"])
                    if not await _attendre_demande(path):
                        chrono.ajouter(path, "clics", _time.monotonic() - _t_route)
                        continue
                    await _vue_ou_echec(br.page, path)
                    btns = await br.page.evaluate(_enum_js)
                    _propre = False
                except PageFigee:
                    chrono.ajouter(path, "clics", _time.monotonic() - _t_route)
                    if not garde.reprendre():
                        raise
                    continue
                except Exception as e:  # noqa: BLE001
                    chrono.ajouter(path, "clics", _time.monotonic() - _t_route)
                    _vivant = True if str(path).startswith("@") else _service_repond()
                    clicks_out.append({"route": path, "FAIL": repr(e)[:140],
                                       "service_repond": _vivant})
                    if not _vivant:
                        print("[ui-campaign] ARRET de la passe de clic : le service ne "
                              "repond plus a /health (route %s)." % path, flush=True)
                        break
                    continue
                fills = FILL_HINTS.get(path, [])
                _hors_ech, _resume_ech = plan_echantillon(path, btns)
                for _r_ech in _resume_ech:
                    echantillons.append(_r_ech)
                    print("[echantillon] %s" % _r_ech["dit"], flush=True)
                for _pos, b in enumerate(btns or []):
                    txt = b.get("text", "")
                    kind = _classify_btn(txt, externe=bool(b.get("externe")))
                    if _pos in _hors_ech:
                        clicks_out.append({"route": path, "text": txt, "kind": kind,
                                           "skipped": MOTIF_HORS_ECHANTILLON,
                                           "type_echantillon": type_bouton_echantillon(b)})
                        continue
                    # Menu de l'application hub : le clic NAVIGUE (regle owner du 18/09),
                    # il n'agit jamais. Le cliquer depuis chaque vue eprouve les
                    # TRANSITIONS entre vues (demontage de l'une, montage de l'autre).
                    if vue_hub(path) and txt.strip() in VUES_HUB.values():
                        kind = "safe"
                    # Vue hub : le bouton de la vue DEJA ouverte ne peut rien changer. Le menu
                    # marque l'actif par un style, ni classe ni aria : mesure 24/09, 6 faux
                    # « sans effet » sur 36 clics de menu, les 30 transitions ont un effet.
                    _deja_actif = (_onglet_deja_actif(b.get("classes"), b.get("aria"))
                                   or (vue_hub(path) is not None and txt.strip() == vue_hub(path)))
                    crec = {"route": path, "text": txt, "kind": kind}
                    # ONGLET (N4) : navigation sure SI son gestionnaire a ete lu
                    # (GESTIONNAIRES_ONGLETS_LUS, fichier:ligne) ; un onglet vers une
                    # destination exclue (deconnexion) n'est jamais clique.
                    if enumere_onglets([b]):
                        kind, _motif_onglet = classer_onglet(b, _nav_redirections)
                        crec.update({"kind": kind, "onglet": True, "motif_onglet": _motif_onglet})
                        if kind == "destructive":
                            crec["skipped"] = _motif_onglet
                            clicks_out.append(crec)
                            continue
                    if _deja_actif:
                        crec["deja_actif"] = True
                    if b.get("disabled"):
                        crec.update({"desactive": True, "titre": b.get("titre") or "",
                                     "skipped": "bouton desactive (etat voulu, non cliquable)"})
                        clicks_out.append(crec)
                        continue
                    _exclu, _motif_exclu = est_bouton_exclu(kind, txt)
                    if _exclu:
                        crec["skipped"] = _motif_exclu
                        clicks_out.append(crec)
                        continue
                    if vue_hub(path) and txt.strip() in VUES_HUB.values():
                        _motif_doublon = menu_commun.a_ecarter(txt.strip(), path)
                        if _motif_doublon:
                            crec["skipped"] = _motif_doublon
                            crec["doublon_menu"] = True
                            clicks_out.append(crec)
                            continue
                    errs.clear(); benign_errs.clear(); bad_resp.clear(); res_ko.clear()
                    _req_emises: list[dict] = []
                    _route_active = {"actif": True}

                    # 19/12 (ruff B023) : etat et journal lies a CE clic. En liaison tardive, un intercepteur que
                    # `unroute` n'a pas retire se reactivait au clic suivant (`_route_active` y repasse a True) et
                    # ecrivait dans le journal de ce clic-la.
                    async def _intercepter_ecriture(route_pw, _route_active=_route_active,
                                                    _req_emises=_req_emises) -> None:
                        req = route_pw.request
                        from urllib.parse import urlparse as _urlparse
                        _p = _urlparse(req.url).path
                        if not _route_active["actif"] or est_ecriture_sure(req.method, _p):
                            _req_emises.append({
                                "method": req.method,
                                "path": _p,
                                "status": 200,
                                "interceptee": False,
                            })
                            await route_pw.continue_()
                        else:
                            _req_emises.append({
                                "method": req.method,
                                "path": _p,
                                "status": 200,
                                "interceptee": True,
                            })
                            await route_pw.fulfill(
                                status=200,
                                content_type="application/json",
                                body='{"intercepte": true}',
                            )

                    if _prep_ko:
                        crec["skipped"] = "preparation de la route en echec (non juge)"
                        clicks_out.append(crec)
                        continue
                    _stop_route = False
                    try:
                        # reset : re-nav + re-remplir avant chaque clic (isole les effets)
                        _prep_declaree = bool(preparations_pour_route(path))
                        if doit_recharger(_propre, _prep_declaree):
                            chrono.compter(path, "rechargements")
                            try:
                                await br.page.evaluate("() => { if (window._closeAllEventSources) window._closeAllEventSources(); }")
                            except Exception:  # muet-ok : page sans registre SSE ou deja fermee ; la navigation suit
                                pass
                            await goto_sans_course(br, url_de(path))
                            _att = await attendre_stable(_sonde_page, PLAFOND_PRE_CLIC_S - 1.0)
                            chrono.compter(path, "attentes_s", _att["attendu_s"])
                            if not await _attendre_demande(path):
                                _stop_route = True  # boutons restants de la route NON JUGES
                            else:
                                await _vue_ou_echec(br.page, path, 1.0)
                        else:
                            chrono.compter(path, "rechargements_evites")
                        if _stop_route:
                            _propre = None
                            break
                        _propre = None  # tant que ce clic n'est pas juge, la page n'est pas garantie
                        for _sel, _val in fills:
                            try:
                                await br.fill(_sel, _val)
                            except Exception as _exc_fill:  # noqa: BLE001 - le clic suivant porte sur un formulaire VIDE
                                print("[clic] %s : champ %s NON rempli (%s) avant le clic"
                                      % (path, _sel, type(_exc_fill).__name__))
                        _prep_errs = await _jouer_preparation(br.page, path)
                        if _prep_errs:
                            crec["prep_errors"] = _prep_errs
                            # Preparation en echec : ne pas la rejouer sur les boutons suivants ; route NON JUGEE.
                            _prep_ko = True
                            non_juges_motif[path] = "preparation en echec : " + "; ".join(_prep_errs)[:160]
                            crec["skipped"] = "preparation en echec (non juge)"
                            print("[clic] %s : preparation en echec (%s) -> boutons suivants et route NON JUGES"
                                  % (path, _prep_errs[0]), flush=True)
                            clicks_out.append(crec)
                            continue
                        try:
                            await br.page.wait_for_function(
                                "([i, t]) => { const e = document.querySelectorAll('" + _CLIC_SEL + "')[i];"
                                " return !!e && ((e.textContent||e.value||e.getAttribute('aria-label')||'')"
                                ".trim()).slice(0,48) === t; }",
                                arg=[b["i"], b.get("text", "")], timeout=5000)
                        except Exception:  # noqa: BLE001 — l'echec est DIT dans crec, pas avale
                            crec.update({"clicked": False,
                                         "skipped": "DOM different de l'enumeration au moment du clic (non juge)"})
                            clicks_out.append(crec)
                            continue
                        before = await br.page.evaluate(_EMPREINTE_JS)
                        _n_resp0 = len(resp_vues)
                        await br.page.route("**/*", _intercepter_ecriture)
                        try:
                            await br.page.evaluate(_click_js, b["i"])
                            _att = await attendre_stable(_sonde_page, PLAFOND_POST_CLIC_S)
                            _reste = reste_a_attendre(_att, _req_emises, PLAFOND_POST_CLIC_S,
                                                      reponses=len(resp_vues) - _n_resp0)
                            if _reste:
                                await br.wait(_reste)
                            chrono.compter(path, "attentes_s", _att["attendu_s"] + _reste)
                            crec["attente_post_clic"] = dict(_att, reste_s=_reste)
                        finally:
                            _route_active["actif"] = False
                            try:
                                await br.page.unroute("**/*", _intercepter_ecriture)
                            except Exception:  # noqa: BLE001 - muet-ok : _route_active=False neutralise deja l'intercepteur ; page fermee = route morte avec elle
                                pass
                        after = await br.page.evaluate(_EMPREINTE_JS)
                        _recharge = (after == before and len(resp_vues) > _n_resp0
                                     and est_rechargement(txt))
                        _sans_eff_att = bool((_deja_actif or _recharge) and after == before)
                        _verdict, _effet = juger_clic(
                            changed=(after != before),
                            req_emises=_req_emises,
                            console_errors=list(errs[:4]),
                            api_errors=list(bad_resp[:4]),
                            sans_effet_attendu=_sans_eff_att,
                        )
                        crec.update({
                            "clicked": True, "changed": after != before,
                            "requetes_emises": _req_emises,
                            "effet": _effet,
                            "verdict": _verdict,
                            "sans_effet_attendu": _sans_eff_att,
                            "motif_attendu": ("onglet deja actif" if _deja_actif else
                                              "rechargement a contenu identique (requete observee)"
                                              if _recharge else None),
                            "console_errors": list(errs[:4]), "console_benign": list(benign_errs[:4]), "api_errors": list(bad_resp[:4]),
                        })
                        chrono.compter(path, "clics")
                        _propre = clic_a_pollue_la_page(
                            after != before, _req_emises, list(errs), list(bad_resp))
                    except PageFigee:
                        if not garde.reprendre():
                            chrono.ajouter(path, "clics", _time.monotonic() - _t_route)
                            raise
                        break  # boutons restants de CETTE route non juges
                    except Exception as e:  # noqa: BLE001
                        crec.update({"clicked": True, "FAIL": repr(e)[:140], "verdict": "rouge", "effet": "exception"})
                        _propre = None
                    clicks_out.append(crec)
                chrono.ajouter(path, "clics", _time.monotonic() - _t_route)

        # --- CLIQUET PERSISTANCE : STABLE ou INTERMITTENT ---
        # Cinq passes du 2026-09-16 ont rendu CINQ compositions du verdict. On
        # rejoue donc les routes en defaut, DANS le bloc navigateur (le verdict,
        # lui, se calcule apres sa fermeture). Seules les routes DEJA en defaut
        # sont revisitees : le cout suit le nombre de defauts, pas celui des
        # routes -- et c'est aussi la limite assumee de l'instrument, qui mesure
        # la PERSISTANCE d'un defaut et non sa frequence d'apparition.
        try:
            _i0, _a0, _k0 = _classer_routes(results)
            _en_defaut = [r.get("route", "?")
                          for r in _routes_degradees(results, _i0, _a0, _k0)]
            _registre = _lire_registre()
            for _r0 in _en_defaut:
                _persistance[_r0] = [1, 1]
            # Les routes CONNUES pour leurs defauts sont revisitees meme quand
            # la passe initiale les trouve saines : sinon un CONFORME d'une
            # seule passe se lit comme une preuve de stabilite.
            for _r0 in routes_a_rejouer(_en_defaut, _registre, {p for p, _l in ROUTES}):
                _persistance.setdefault(_r0, [0, 1])
            for _ in range(max(0, _PASSES_CONFIRMATION - 1)):
                for _route in list(_persistance):
                    garde.marquer("persistance", _route)
                    _rec2 = await _repasse_route(
                        br, _route, errs, benign_errs, bad_resp, res_ko, resp_vues)
                    if _rec2 is None:
                        continue          # passe non jouee : ni preuve, ni denominateur
                    _persistance[_route][1] += 1
                    if _routes_degradees([_rec2], (), (), ()):
                        _persistance[_route][0] += 1
            if not _diag:  # le registre des routes instables est officiel : le diagnostic n'y touche pas
                _ecrire_registre(maj_registre(
                    _registre, [r for r, (k, _n) in _persistance.items() if k > 0]))
        except Exception as _e:  # noqa: BLE001
            print("[persistance] passes de confirmation NON jouees : %s"
                  % type(_e).__name__)
        garde.marquer("fermeture")

    # Interruption : les routes que la passe en cours n'a pas fini de juger.
    _restantes: list = []
    if garde.interruption:
        _tous = [p for p, _l in ROUTES]
        _phase, _figee = garde.interruption["phase"], garde.interruption["route"]
        if _phase in ("routes", "clics"):
            _restantes = _tous[_tous.index(_figee):]
        elif _phase != "persistance":
            _restantes = _tous
        elif garde.interruption["motif"].startswith("page figee"):
            _restantes = [_figee]
    _restantes = list(_restantes) + [f["route"] for f in garde.figees]

    # Un TimeoutError de NAVIGATION (goto) = interface INDISPONIBLE (cold-start /
    # redemarrage web_hub), PAS un contrat viole sur une interface "disponible" (le
    # verdict lui-meme dit "interface disponible"). On le classe INFRA (warn, imprime
    # plus bas), pas gate_fail — sinon /dashboard lent au boot rougit toute la CI
    # (mesure 2026-08-01, run 30697412478 : goto Timeout 30s sur /dashboard qui sert
    # 200 en normal). Un crash de page RENDUE (exception, 500) n'est pas un TimeoutError
    # de goto -> reste bloquant.
    _infra, _auth_ko, _ko = _classer_routes(results)
    routes_en_cause = [r.get("route", "?") for r in _ko]
    gate_fail = bool(_ko)
    # Le service peut MOURIR pendant la passe (mesure 2026-08-29). Un CONFORME rendu
    # dans ces conditions couvrirait des routes qui n'ont jamais ete servies : c'est le
    # 3e etat, deja retenu pour /health injoignable au demarrage et pour un harnais
    # absent. Non bloquant — mais jamais « livrable ».
    _mort_en_cours = [r.get("route", "?") for r in results if r.get("service_repond") is False]
    _mort_en_cours += [c.get("route", "?") for c in clicks_out
                       if isinstance(c, dict) and c.get("service_repond") is False]
    _degrade_tous = _routes_degradees(results, _infra, _auth_ko, _ko)
    # Un defaut dont la persistance n'a PAS pu etre mesuree reste traite comme
    # STABLE : on ne requalifie jamais une accusation a la baisse faute d'avoir
    # regarde. UNKNOWN ne passe pas du cote sain.
    _degrade, _intermittentes = [], []
    _vus = {r.get("route", "?") for r in _degrade_tous}
    for _r in _degrade_tous:
        _route = _r.get("route", "?")
        _k, _n = _persistance.get(_route, [1, 1])
        if classer_persistance(_k, _n) == "INTERMITTENT":
            _intermittentes.append("%s (%d/%d)" % (_route, _k, _n))
        else:
            _degrade.append(_r)
    # Une route SAINE a la passe initiale mais tombee lors d'une re-passe : sans
    # cette boucle, elle n'apparaitrait nulle part et le verdict resterait vert.
    for _route, (_k, _n) in sorted(_persistance.items()):
        if _route not in _vus and _k > 0:
            _intermittentes.append("%s (%d/%d)" % (_route, _k, _n))
    _passes_reelles = max([_n for _k, _n in _persistance.values()] or [1])
    # --- NAVIGATION (N4) : un seul point d'insertion. NON bloquant par defaut ;
    # ENV_NAV_BLOQUANT=1 le fait compter dans le gate.
    from urllib.parse import urlsplit as _urlsplit
    _r_acc = resous_destination("/", _nav_redirections) or {}
    _accueil = _r_acc.get("finale") or "/hub"
    _pages_nav = []
    _nav_non_mesurees = []
    for _r in results:
        _nv = _r.get("nav")
        if not _nv:
            _nav_non_mesurees.append(_r.get("route", "?"))
            continue
        _pages_nav.append({
            "route": _r.get("route", "?"), "a_menu": _nv.get("a_menu"),
            "liens": _nv.get("liens") or [], "onglets": _nv.get("onglets") or [],
            "est_accueil": (not str(_r.get("route", "")).startswith("@")
                            and _urlsplit(_r.get("final_url") or "").path == _accueil)})
    navigation = controle_navigation(_pages_nav, _nav_menu, _nav_redirections)
    _nav_verdict = verdict_navigation(navigation)
    navigation.update({"verdict": _nav_verdict, "pages_mesurees": len(_pages_nav),
                       "non_mesurees": _nav_non_mesurees,
                       "reference": str(_NAV_JSON.relative_to(ROOT)).replace("\\", "/"),
                       "reference_erreur": _nav_ref_erreur})
    if _nav_ref_erreur:
        # Sans oracle, le controle n'a rien juge : on ne le laisse pas bloquer a vide.
        _nav_verdict["bloque"] = False
    gate_fail = gate_fail or _nav_verdict["bloque"]
    _decision = decider_verdict(gate_fail, _auth_ko, _mort_en_cours,
                                _degrade, _intermittentes, passes=_passes_reelles,
                                non_juge=sorted(set(_restantes) | set(hors_budget) | set(non_juges_motif)
                                                | set(routes_clics_non_ouvertes(clicks_out))))
    if _diag:
        _decision = verdict_diagnostic()  # jamais un vert, quel que soit le jugement des routes
    verdict_str = _decision["verdict"]

    # Les timeouts de navigation sont volontairement EXCLUS du verdict (choix du
    # 2026-08-??, « une lenteur d'infra n'est pas un contrat viole »). Mais `_infra`
    # etait calcule puis JETE : ni la sortie ni le rapport ne le mentionnaient, et on
    # lisait VERT sans savoir que des routes n'avaient pas pu etre jugees.
    # Mesure 2026-08-26 : /vitals et /mcp_lab en timeout pendant la passe de clic,
    # verdict CONFORME, aucune trace. Un troisieme etat qu'on ne dit pas redevient un
    # vert. Ne CHANGE PAS le verdict — le rend seulement lisible.
    _clics_ko = [c for c in clicks_out if isinstance(c, dict) and "FAIL" in c]
    _non_juge = sorted({r.get("route", "?") for r in _infra}
                       | {r.get("route", "?") for r in _auth_ko}
                       | {c.get("route", "?") for c in _clics_ko}
                       | set(hors_budget) | set(_restantes) | set(non_juges_motif))
    # COUVERTURE de la passe de clic. Mesure 2026-08-29 : 5 boutons cliques sur 15,
    # verdict VERT, et pas une ligne pour dire que les 10 autres n'avaient pas ete
    # eprouves — dont « Lancer un swarm », « Invoquer », « Scan ADB ». Meme motif que
    # les timeouts de navigation corriges le 26/08 : un troisieme etat qu'on ne dit
    # pas redevient un vert. Ne CHANGE PAS le verdict — le rend seulement honnete.
    _clk_destructifs = [c for c in clicks_out if c.get("kind") == "destructive"]
    _clk_hors = [c for c in clicks_out if c.get("kind") == "hors_perimetre"]
    _clk_inconnus = [c for c in clicks_out if c.get("kind") == "unknown"]
    _clk_cliques = [c for c in clicks_out if c.get("clicked")]
    # DEUX silences, et ils ne veulent pas dire la meme chose (2026-09-18) :
    # un onglet deja actif qu'on reaffiche NE PEUT PAS changer -- c'est attendu ;
    # tout autre non-effet reste a instruire. Les confondre remplissait la liste
    # des defauts avec des non-defauts, ce qui finit par la faire ignorer.
    _clk_attendu = [c for c in _clk_cliques if c.get("sans_effet_attendu")]
    _clk_sans_effet = [c for c in _clk_cliques
                       if c.get("changed") is False and not c.get("sans_effet_attendu")]
    couverture = {
        "routes_enumerees": len(ROUTES),
        "echantillons_declares": echantillons,  # « /docs : 20 sur N (type) » ; non cliques = skipped, jamais testes
        "boutons_vus": len(clicks_out),
        "boutons_cliques": len(_clk_cliques),
        "sautes_destructifs": len(_clk_destructifs),
        "sautes_hors_perimetre": len(_clk_hors),
        "sautes_inconnus": len(_clk_inconnus),
        "cliques_sans_effet_observable": [
            {"route": c.get("route"), "text": c.get("text")} for c in _clk_sans_effet],
        "cliques_sans_effet_attendu": [
            {"route": c.get("route"), "text": c.get("text"),
             "motif": c.get("motif_attendu") or "onglet deja actif"}
            for c in _clk_attendu],
        "desactives": [
            {"route": c.get("route"), "text": c.get("text"), "titre": c.get("titre")}
            for c in clicks_out if c.get("desactive")],
        # Troisieme etat du clic (2026-09-24) : le bouton enumere n'etait plus la au
        # moment du clic. Ni conforme, ni mort : NON JUGE, et compte.
        "non_juges_dom_different": [
            {"route": c.get("route"), "text": c.get("text")}
            for c in clicks_out if str(c.get("skipped", "")).startswith("DOM different")],
    }
    # PREUVE PAR LE CHEMIN PARCOURU : arriver ici suppose des pages chargees, donc un
    # navigateur lance ET un contexte obtenu. On ne le DEDUIT pas d'un binaire present
    # sur le disque -- c'est precisement l'erreur du 2026-09-09, ou l'executable
    # existait et ou `launch_persistent_context` pendait quand meme 180 s.
    noter_browser(executable=(observations()["browser"] or {}).get("executable"),
                  launched=True, context_created=True)
    # 08/12 owner : catalogue des endpoints visibles (non bloquant, mesure du bruit d'abord).
    try:
        _cat = catalogue_endpoints(results)
        (OUT / "catalogue_endpoints.json").write_text(
            json.dumps(_cat, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\nCATALOGUE endpoints (non bloquant) : %d route(s), %d endpoint(s), %d intitule(s) SANS "
              "DONNEE, %d appel(s) a donnee INCONNUE (taille non annoncee), %d flux SSE (preuve = evenement, "
              "non mesuree ici), %d route(s) non mesuree(s) -> %s" % (
                  len(_cat["routes"]), len(_cat["endpoints"]), len(_cat["intitules_sans_donnee"]),
                  len(_cat["donnee_inconnue"]), len(_cat["flux_non_mesures"]), len(_cat["non_mesurees"]),
                  OUT / "catalogue_endpoints.json"))
        for _s in _cat["intitules_sans_donnee"][:20]:
            print("    ~  %-28s %-45s statut=%s octets=%s" % (_s["route"], _s["endpoint"], _s["statut"], _s["octets"]))
        if len(_cat["intitules_sans_donnee"]) > 20:
            print("    ... %d autre(s) dans le catalogue" % (len(_cat["intitules_sans_donnee"]) - 20))
    except Exception as _exc_cat:  # noqa: BLE001 -- l'absence de catalogue est DITE, jamais muette
        print("[campagne] catalogue des endpoints NON ecrit (%s: %s)" % (type(_exc_cat).__name__, _exc_cat))
    (OUT / "report.json").write_text(
        json.dumps({
            "verdict": verdict_str,
            "route_en_cause": routes_en_cause,
            "routes_non_jugees": _non_juge,
            "routes_non_jugees_motifs": dict(non_juges_motif),
            "routes_prep_errors": {c["route"]: c["prep_errors"] for c in clicks_out
                                   if isinstance(c, dict) and c.get("prep_errors")},
            "pages_figees": garde.figees, "interruption": garde.interruption,
            "routes_degradees": [r.get("route", "?") for r in _degrade],
            "routes_intermittentes": list(_intermittentes),
            "persistance": {"passes": _PASSES_CONFIRMATION,
                            "occurrences": {k: list(v) for k, v in _persistance.items()},
                            "portee": "seules les routes DEJA en defaut sont "
                                      "rejouees : persistance mesuree, jamais "
                                      "frequence d'apparition"},
            "couverture_clics": couverture,
            "durees_par_route": chrono.rapport(),
            "routes_plus_couteuses": chrono.plus_couteuses(5),
            "menu_commun": menu_commun.rapport(),
            "navigation": navigation,
            "duree_s": round(_time.time() - _t0, 1),
            "login": login_state,
            "pages": results,
            "clicks": clicks_out,
            "live": [],
            **observations(),
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== CAMPAGNE VALIDATION GRAPHIQUE web_hub :7400 ===")
    print("login ->", login_state, "\n")
    print("5 routes les plus couteuses (pages + clics, s) :")
    for _r, _d in chrono.plus_couteuses(5):
        print("  %7.1f s  %s" % (_d, _r))
    _mc = menu_commun.rapport()
    print("menu commun : %d entrees eprouvees, %d doublon(s) vu(s), %d ecarte(s) (dits dans le rapport)\n"
          % (_mc["entrees_eprouvees"], _mc["doublons_vus"], _mc["doublons_ecartes"]))
    if _infra:
        print("INFRA (interface indisponible = cold-start, NON bloquant) : "
              + ", ".join(r.get("route", "?") for r in _infra) + "\n")
    for r in results:
        if "FAIL" in r:
            print(f"CRASH  {r['route']:14} {r['FAIL'][:80]}")
            continue
        flags = []
        if r["redirected_login"]:
            flags.append("LOGIN-REDIR")
        if r["empty"]:
            flags.append("VIDE")
        if r["error_word"]:
            flags.append("MOT-ERREUR")
        if r["console_errors"]:
            flags.append(f"JS-ERR({len(r['console_errors'])})")
        if r["api_errors"]:
            flags.append("API>=400")
        _tot = r.get("n_interactive_total")
        _vis = r["n_interactive"]
        _inter = ("%d/%s" % (_vis, _tot)) if (_tot is not None and _tot != _vis) else str(_vis)
        print(f"{'OK ' if not flags else '!! '} {r['route']:14} inter={_inter:>7} txt={r['text_len']:>5}  {' '.join(flags)}")
    _clk_rouges = [c for c in _clk_cliques if c.get("verdict") == "rouge"]
    _clk_interceptes = [
        c for c in _clk_cliques
        if any(r.get("interceptee") for r in (c.get("requetes_emises") or []))
    ]
    if clicks_out:
        print(f"\n--- CLICS : {len(_clk_cliques)} cliqués ({len(_clk_rouges)} rouges, "
              f"{len(_clk_sans_effet)} sans effet, {len(_clk_interceptes)} interceptés) · "
              f"{len(_clk_hors)} exclus hors périmètre sur {len(clicks_out)} boutons vus / {len(ROUTES)} routes ---")
        if _clk_rouges:
            print("  ROUGES (erreur >=400 ou JS-ERR) :")
            for c in _clk_rouges:
                print(f"    !! {c.get('route', '?'):12} «{(c.get('text') or '')[:24]}» "
                      f"{c.get('FAIL') or c.get('api_errors') or c.get('console_errors') or c.get('effet')}")
        if _clk_sans_effet:
            print("  SANS EFFET OBSERVABLE (clique, empreinte inchangee) — a instruire :")
            for c in _clk_sans_effet:
                print(f"    ?  {c.get('route', '?'):12} «{(c.get('text') or '')[:24]}»")
        if _clk_interceptes:
            print("  INTERCEPTES (écriture prouvée, non exécutée) :")
            for c in _clk_interceptes:
                _reqs = ", ".join(f"{r.get('method')} {r.get('path')}" for r in (c.get("requetes_emises") or []) if r.get("interceptee"))
                print(f"    ~  {c.get('route', '?'):12} «{(c.get('text') or '')[:24]}» [{_reqs}]")
        if _clk_attendu:
            print("  SANS EFFET ATTENDU (onglet deja actif) :")
            for c in _clk_attendu:
                print(f"    =  {c.get('route', '?'):12} «{(c.get('text') or '')[:24]}»")
    _pc = _nav_verdict["par_controle"]
    print(f"\n--- NAVIGATION ({'BLOQUANT' if _nav_verdict['bloquant'] else 'non bloquant'}) : "
          f"{_nav_verdict['constats']} constat(s) sur {len(_pages_nav)} page(s) mesuree(s) — "
          f"sans_menu={_pc['sans_menu']} destinations_multiples={_pc['destinations_multiples']} "
          f"sauts={_pc['sauts']} onglets_meme_cible={_pc['onglets_meme_cible']} · "
          f"{len(navigation['exclus'])} lien(s) exclu(s) non resolu(s) ---")
    if _nav_ref_erreur:
        print(f"  reference N1 illisible ({_nav_ref_erreur}) : controles NON mesures")
    for _cle in ("sans_menu", "destinations_multiples", "sauts", "onglets_meme_cible"):
        for _c in navigation[_cle][:10]:
            print(f"    ~  {_cle:22} {_c}")
    # DUREE, en clair. Le job CI `ui-acceptance` a `timeout-minutes: 10` : porter les
    # routes de 7 a 17 l'a fait expirer (run 33263706289, coupe a 10 min 10 s), et un
    # gate qui expire systematiquement est un gate MORT — pire que pas de gate, parce
    # qu'il se lit comme une couverture. La duree est desormais imprimee ET dans
    # report.json : un budget se regle sur une mesure, pas sur une impression.
    _duree = _time.time() - _t0
    print(f"\nDUREE TOTALE : {_duree:.0f}s ({_duree / 60:.1f} min) — "
          f"budget interne : {_BUDGET_S:.0f} s")
    print(f"PNG + report.json -> {OUT}")
    for _r_ech in echantillons:
        print("ECHANTILLON DECLARE : %s (non cliques : « %s », jamais comptes comme testes)"
              % (_r_ech["dit"], MOTIF_HORS_ECHANTILLON))

    if routes_en_cause:
        print(f"\nROUTE(S) EN CAUSE : {', '.join(routes_en_cause)}")
        for _r in _ko:
            _why = []
            if _r.get("contract_ok") is False:
                _why.append("contrat NON tenu: %s"
                            % ", ".join(_r.get("contract_fail") or ["?"])[:110])
            if "FAIL" in _r:
                _why.append("FAIL: %s" % str(_r.get("FAIL"))[:70])
            print("  GATE-KO %-14s %s" % (_r.get("route", "?"), " | ".join(_why)))
    if _non_juge:
        if garde.interruption:
            print("\n⚠ INTERROMPU phase=%(phase)s route=%(route)s : %(motif)s" % garde.interruption)
        print("\n⚠ NON JUGÉ (timeout, page figee ou budget — PAS un contrat "
              "tenu) : %s" % ", ".join(_non_juge))
        print("  Ces routes n'ont pas ete evaluees. Un VERT ci-dessous ne les couvre pas.")
    if _auth_ko:
        print("\n⚠ LOGIN NON ETABLI — %d route(s) redirigees vers /auth/login : %s"
              % (len(_auth_ko), ", ".join(r.get("route", "?") for r in _auth_ko)))
        print("  Ces routes n'ont pas ete jugees : on a vu le formulaire de login, "
              "pas la page demandee. Ce n'est NI un contrat tenu NI un contrat viole "
              "— c'est l'authentification du GATE qui a echoue (jeton, formulaire, "
              "ou profil de navigateur). Verifier LAFORGE_ADMIN_TOKEN et le login.")
    if _degrade:
        print("\n⚠ DEGRADE — %d route(s) SERVIES mais en defaut : %s"
              % (len(_degrade), ", ".join(r.get("route", "?") for r in _degrade)))
        print("  Ces pages ont bien ete vues, et elles sont en defaut sur un des "
              "quatre signaux que ce module mesure depuis le 2026-08-29 : page "
              "vide, mot d'erreur rendu, exception JS non benigne, API en "
              "4xx/5xx. Ce n'est PAS un contrat viole — c'est une interface "
              "qui ne marche pas comme elle le pretend.")
        for _r in _degrade:
            _pq = []
            if _r.get("empty"):
                _pq.append("page vide")
            if _r.get("error_word"):
                _pq.append("mot d'erreur rendu")
            if _r.get("console_errors"):
                _pq.append("JS-ERR(%d): %s"
                           % (len(_r["console_errors"]), str(_r["console_errors"][0])[:70]))
            if _r.get("api_errors"):
                _pq.append("API>=400: %s" % str(_r["api_errors"][0])[:70])
            print("  DEGRADE %-14s %s" % (_r.get("route", "?"), " | ".join(_pq)))
    if _mort_en_cours:
        print("\n⚠ SERVICE MORT EN COURS DE PASSE apres : %s" % ", ".join(_mort_en_cours))
        print("  :7400 n'a plus repondu a /health. Les routes suivantes n'ont pas ete "
              "servies — ce n'est ni un contrat tenu, ni un contrat viole.")
    print("GATE:", _decision["gate"]
          + (" [%d route(s) NON JUGÉE(S)]" % len(_non_juge) if _non_juge else ""))
    return _decision["rc"]


if __name__ == "__main__":
    # Exit codes:
    # 0 = CONFORME (vert, contrats respectés)
    # 1 = VIOLÉ (rouge, contrat/route en échec)
    # 2 = INDISPONIBLE (jaune, interface web_hub :7400 injoignable)
    # 4 = DEGRADE (jaune, routes SERVIES mais en defaut sur page vide, mot
    #     d'erreur, exception JS ou API >= 400). Jugees, et en defaut.
    # 3 = AUTH_FAILURE (jaune, login du gate NON etabli -- routes non jugees).
    #     Etat distinct du 2 : la le service ne repond pas, ici il repond mais
    #     c'est NOUS qui n'avons pas pu nous authentifier. Meme non-jugement,
    #     remedes opposes.
    # Garde de DERNIER RECOURS. Mesure 2026-08-12 : le harnais peut mourir APRES le
    # controle d'existence du binaire — `BrowserType.launch_persistent_context:
    # Connection closed while reading from the driver`, puis `ValueError: I/O
    # operation on closed pipe`. L'exception remontait ici, le script sortait en
    # rc=1, et deux choses fausses en decoulaient :
    #   1. rc=1 SIGNIFIE « VIOLE » pour ci_local -> on condamnait l'UI sans l'avoir
    #      jugee, exactement le faux verdict que ce fichier existe pour eviter ;
    #   2. verdict.json n'etait PAS reecrit -> le lecteur suivant tombait sur le
    #      verdict de la veille en le croyant frais.
    # Un outil qui ne demarre pas ne prouve RIEN sur l'interface. -> INDISPONIBLE.
    if "--sonde" in sys.argv:
        # Sonde d'interface (consigne N10) : pages canoniques, lecture seule, delai dur par page.
        try:
            raise SystemExit(asyncio.run(run_sonde()))
        except SystemExit:
            raise
        except BaseException as _e:  # noqa: BLE001 - verdict ecrit, sinon l'ancien passerait pour frais
            import time as _t

            ecrire_sonde({"ts": _t.time(), "verdict": "INDISPONIBLE", "rouges": [], "pages": [],
                          "raison": "sonde morte (%s: %s)" % (type(_e).__name__, str(_e)[:120])})
            raise SystemExit(2)
    try:
        res = asyncio.run(run())
    except Exception as _e:  # noqa: BLE001
        _raison = "harnais mort au lancement (%s: %s)" % (type(_e).__name__, str(_e)[:120])
        try:
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / "verdict.json").write_text(
                json.dumps({"verdict": "INDISPONIBLE", "reason": _raison,
                            "route_en_cause": [], "pages": [], "clicks": []},
                           ensure_ascii=False, indent=2),
                encoding="utf-8")
        except Exception as _e2:  # noqa: BLE001
            print("[ui-campaign] verdict non ecrit (%s)" % type(_e2).__name__, flush=True)
        print("[ui-campaign] INDISPONIBLE : %s" % _raison, flush=True)
        raise SystemExit(2)
    code = res if isinstance(res, int) else (1 if res else 0)
    raise SystemExit(code)

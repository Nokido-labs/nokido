#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""wired_routes.py — cable les routes GUI MORTES vers les vrais backends hub.

Pattern = proxy vers hub :8766 /mcp (tools/call), identique a mcp_lab (prouve).
Tue les 404 releves par tools/audit_ui_endpoints sur :
  rag_dashboard (/api/rag/stats, /api/rag/tokenize), graph_viz (/api/graph/proprioception),
  recon_demo (/api/recon/run), swarm (/api/swarm/run + /api/swarm/stream SSE), postal (/api/agents).
Monte AUSSI transitivement le router epistemic (deja pret dans epistemic.py, jamais
monte) sous /epistemic -> evite d'editer app.py (CRITICAL_FILE).
Defensif : renvoie toujours du JSON (jamais 404/500 silencieux) = backend reel invoque.
Auth : identite WEBHUB (ring 2, config/agent_identities.json) + Bearer FORGE_MCP_TOKEN
(env -> vault) ; sans token le hub repond ring<0 Unauthorized, sans identite ring 4.
Lecture seule locale (tokenize, graph proprioception, swarm stream) = in-process / tail
fichier, pas de gate ring.
"""
from __future__ import annotations

from app.web_hub import erreur_publique
import asyncio
import ipaddress
import json
import os
import shutil
import socket
import sqlite3
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

router = APIRouter()


def _armer_sentinelle_de_boucle() -> None:
    """La sentinelle de boucle existait deja ; le webhub ne l'armait pas.

    `forge_loop_sentinel` detecte le gel de la boucle asyncio et DUMPE la
    traceback du bloqueur — c'est elle qui a nomme `_load_dense_cache mid-block`
    et un `subprocess.run mid-block` ailleurs dans le corps. Mais `start()`
    n'etait appelee QUE dans `nokido_hub.py` : le hub :8766 etait couvert, et le
    webhub :7400 — celui qui sert les flux SSE et qui reste en LISTENING muet —
    ne l'etait pas. Un garde juste, branche sur un seul organe.

    Mesure 2026-08-29 : cinq sockets en CLOSE_WAIT sur :7400, /health qui expire,
    douze routes declarees non jugees derriere, et AUCUN journal pour instruire.
    Les trois flux SSE du depot demandent pourtant bien `is_disconnected` depuis
    le 26/08 : la cause reste illisible, ce qui n'est pas la meme chose qu'absente.

    Le volet KILL reste DESARME ici (`LAFORGE_LOOP_KILL_S` force a 0 par defaut
    cote webhub) : redemarrer d'autorite une interface que l'owner regarde est
    une decision qui se prend, elle ne s'obtient pas en effet de bord. Poser la
    variable a une valeur non nulle l'active. Le diagnostic, lui, ne coutait rien
    et manquait depuis vingt-cinq jours."""
    import datetime
    import logging
    import os

    _log = logging.getLogger("web_hub.sentinelle")

    # IDEMPOTENT. Mesure 2026-08-29 : au premier vrai demarrage, la trace est
    # apparue DEUX fois au meme horodatage et pour le meme pid — le handler est
    # enregistre deux fois (module atteint par deux chemins d'import, ou router
    # inclus deux fois). Deux appels a start() = DEUX monitors sur la meme boucle,
    # donc deux dumps par gel et deux fois le cout de surveillance. Le drapeau vit
    # dans l'environnement du PROCESS, pas dans une globale de module : une globale
    # ne protege pas d'un module charge sous deux noms.
    _cle = "LAFORGE_WEBHUB_SENTINELLE_PID"
    if os.environ.get(_cle) == str(os.getpid()):
        _log.info("[webhub] sentinelle deja armee dans ce process — second appel ignore")
        return
    os.environ[_cle] = str(os.getpid())
    os.environ.setdefault("LAFORGE_LOOP_KILL_S", "0")

    def _tracer(ligne: str) -> None:
        """La trace va dans un FICHIER, pas seulement dans un logger.

        Le webhub n'a aucun journal : un `logging.warning` y part dans une sortie
        que personne ne collecte, et « garde arme » resterait invérifiable du
        dehors — c'est-a-dire exactement le motif qu'on corrige ici. On ecrit dans
        `logs/loop_lag.log`, la ou la sentinelle depose deja ses dumps, pour que
        l'armement et les gels se lisent au meme endroit."""
        _log.warning(ligne)
        racine = Path(__file__).resolve().parents[2]
        marque = "--- [webhub] %s pid=%s %s\n" % (
            datetime.datetime.now().isoformat(timespec="seconds"), os.getpid(), ligne)
        # DEUX cibles, pour distinguer « le handler n'a pas tourne » de « le compte
        # du service ne peut pas ecrire la ». `sandbox/` recoit deja les heartbeats
        # de quarante-cinq daemons : l'acces y est prouve, `logs/` ne l'est pas pour
        # ce compte. Sans les deux, un silence resterait ambigu.
        for cible in (racine / "sandbox" / "webhub_sentinelle.log",
                      racine / "logs" / "loop_lag.log"):
            try:
                cible.parent.mkdir(parents=True, exist_ok=True)
                with open(cible, "a", encoding="utf-8") as fh:
                    fh.write(marque)
            except OSError as ex:  # noqa: BLE001 — une cible refusee n'empeche ni l'autre ni le service
                _log.warning("[webhub] trace non ecrite dans %s : %s",
                             cible.name, type(ex).__name__)

    try:
        from nokido_agent.app.forge_loop_sentinel import start as _start

        _start(threshold_ms=float(os.environ.get("LAFORGE_WEBHUB_LAG_MS", "1000")))
        _tracer("sentinelle de boucle ARMEE (diagnostic ; kill_s=%s ; seuil=%sms)"
                % (os.environ.get("LAFORGE_LOOP_KILL_S"),
                   os.environ.get("LAFORGE_WEBHUB_LAG_MS", "1000")))
    except Exception as ex:  # noqa: BLE001 — un diagnostic absent ne doit pas empecher le service
        _tracer("sentinelle de boucle NON armee : %s: %s" % (type(ex).__name__, ex))


router.add_event_handler("startup", _armer_sentinelle_de_boucle)

_HUB = "http://127.0.0.1:8766/mcp"
_TOKEN_CACHE = {"t": None}
# Miroir cross-process du bus swarm (forge_swarm_bus._REFLEX_LOG). Le swarm tourne
# dans le process HUB ; le web_hub est un AUTRE process -> on suit ce JSONL, pas le
# ring in-process (qui serait vide ici).
_REFLEX_LOG = Path(__file__).resolve().parents[2] / "sandbox" / "reflexion.jsonl"


def _hub_token() -> str:
    """Credential propre de l'interface web vers le hub (`FORGE_TOKEN_WEBHUB`).

    SOURCE UNIQUE des deux appelants : `mcp_lab` importe cette fonction, et ne
    retombe sur sa copie locale que si l'import echoue.

    FAIL-CLOSED (audit 2026-12-18) : aucun repli sur le jeton maitre
    `FORGE_MCP_TOKEN` (qui confererait l'autorite du routeur — confused deputy).
    Si `FORGE_TOKEN_WEBHUB` est absent, retourne "" sans rien mettre en cache, et
    les relais hub (`_call`, `_hub_post`, `ingest`) refusent explicitement.
    """
    if _TOKEN_CACHE["t"] is not None:
        return _TOKEN_CACHE["t"]
    import os
    # NOM LIE APRES USAGE (pyflakes 2026-08-20) : `_gs` etait importe ligne ~46,
    # soit APRES cet appel -> NameError a chaque passage.
    try:
        from nokido_agent.app.forge_secrets import get_secret as _gs
    except Exception:  # noqa: BLE001 — repli env
        _gs = os.environ.get

    t = (_gs("FORGE_TOKEN_WEBHUB") or "").strip()
    if not t:
        try:
            import logging as _lg
            _lg.getLogger("forge.webhub").warning(
                "[identite] FORGE_TOKEN_WEBHUB absent du coffre : relais hub refuse "
                "(aucun repli sur le jeton maitre). "
                "Geste : LAFORGE_PYTHON tools/forge_vault_seed_agent_tokens.py "
                "--generate-missing --from-registre --agents WEBHUB")
        except Exception:  # noqa: BLE001
            pass  # muet-ok : journaliser ne doit jamais casser le refus fail-closed
        return ""
    _TOKEN_CACHE["t"] = t
    return t


def _exiger_jeton_hub() -> str:
    """Exige le jeton propre du portail (`FORGE_TOKEN_WEBHUB`), refuse sinon."""
    tok = _hub_token()
    if not tok:
        raise PermissionError("FORGE_TOKEN_WEBHUB absent : relais hub refuse")
    return tok


async def _call(tool: str, arguments: dict | None = None, timeout: float = 120.0) -> dict:
    """tools/call vers le hub (gere JSON et text/event-stream).

    `timeout` : 120 s par defaut, valeur historique conservee pour les appels de TRAVAIL
    (ingestion, swarm) qui peuvent legitimement etre longs. Une route d'AFFICHAGE doit
    passer bien moins : mesure 2026-08-26, `/api/agents` a depasse 25 s parce que
    `list_providers` sonde les backends LLM et qu'ollama etait fige. Faire attendre deux
    minutes devant une page n'est jamais la bonne reponse -- mieux vaut dire qu'on n'a
    pas pu savoir.
    """
    payload = {"jsonrpc": "2.0", "id": str(uuid.uuid4())[:8],
               "method": "tools/call", "params": {"name": tool, "arguments": arguments or {}}}
    _tok = _exiger_jeton_hub()
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream",
               "X-Agent-Name": "WEBHUB", "X-Transport": "web_hub/1.0",
               "Authorization": f"Bearer {_tok}"}
    async with httpx.AsyncClient(timeout=timeout) as c:
        r = await c.post(_HUB, json=payload, headers=headers)
        if "text/event-stream" in r.headers.get("content-type", ""):
            last = None
            async for line in r.aiter_lines():
                line = line.strip()
                if line.startswith("data: ") and line[6:].startswith("{"):
                    last = line[6:]
            return json.loads(last) if last else {}
        return r.json()


def _content(resp: dict) -> Any:
    """Extrait le payload utile d'une reponse JSON-RPC tools/call."""
    if not isinstance(resp, dict):
        return resp
    res = resp.get("result", resp)
    cont = res.get("content") if isinstance(res, dict) else None
    if isinstance(cont, list) and cont and isinstance(cont[0], dict):
        txt = cont[0].get("text")
        if txt:
            try:
                return json.loads(txt)
            except Exception:
                return txt
    return res


async def _safe(tool: str, args: dict | None = None):
    try:
        return JSONResponse({"ok": True, "data": _content(await _call(tool, args))})
    except Exception as e:
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {erreur_publique(e)}"}, status_code=502)


def _rag_db_stats() -> dict:
    """Stats RAG : aucune mesure en ligne (balayage interdit).

    Le comptage direct de `rag_chunks` (COUNT, GROUP BY domain) est interdit
    en ligne : il balayait la base a chaque chargement. On renvoie donc un
    stub declare, sans ouvrir la base ni executer aucune requete SQL.
    `tiktoken_ok` reste calcule localement (import du module, sans DB).
    """
    try:
        import tiktoken  # noqa: F401
        tk = True
    except Exception:
        tk = False
    return {"total": None, "no_embedding": None, "tiktoken_ok": tk,
            "domains": [], "motif": "non mesure en ligne (balayage interdit)"}


# Instantane ecrit par la phase health (app/forge_health_diagnostic.py : OUT_JSON). NR :
# test_rag_stats_instantane_nr verifie que ce chemin EST celui du producteur.
_INSTANTANE_HEALTH = Path(__file__).resolve().parent.parent.parent / "sandbox" / "health_diagnostic.json"


def _rag_stats_instantane() -> dict | None:
    """Stats RAG depuis l'instantane de la phase health, avec sa SOURCE et son AGE.

    Mesure 2026-09-25 : `_rag_db_stats` coutait ~17 s A CHAQUE chargement de /rag (COUNT sans
    vecteur 6,7 s sur un index partiel de 6,6 M lignes, GROUP BY domaine 10,7 s) -- la page
    n'affichait rien avant, et la campagne ui-acceptance la jugeait VIOLEE. La phase health
    calcule deja ces valeurs : on lit son instantane (meme correctif que /api/hub/overview
    le 18/09). Une valeur dont on ignore la fraicheur se lirait comme une mesure de l'instant :
    l'age est donc rendu, et None si l'instantane est absent ou illisible (repli declare).
    """
    from nokido_agent.app.forge_health_diagnostic import lire_stats_rag_instantane

    # Lecteur unique, chez le producteur de l'instantane, partage avec le hub :8766
    # (revue du 2026-11-13) ; le chemin reste celui de ce module, que les tests doublent.
    return lire_stats_rag_instantane(_INSTANTANE_HEALTH)


@router.get("/api/rag/stats")
async def rag_stats():
    """RAG stats reelles (embeddings.db). forge_stats = observabilite runtime
    (GOAP/cpu), PAS des stats RAG -> etait la cause du d.total undefined.
    Deporte en thread : SQL bloquant en async wedge l'event-loop unique.
    Instantane de la phase health d'abord ; en REPLI, aucune mesure (le comptage direct est interdit), et dit."""
    import asyncio
    try:
        snap = await asyncio.to_thread(_rag_stats_instantane)
        if snap is not None:
            try:
                import tiktoken  # noqa: F401
                snap["tiktoken_ok"] = True
            except Exception:  # noqa: BLE001 — absence = False, dite dans la reponse
                snap["tiktoken_ok"] = False
            return JSONResponse(snap)
        direct = await asyncio.to_thread(_rag_db_stats)
        # Revue du 13/11 : l'ancienne etiquette annoncait un « comptage direct » d'age 0 alors que
        # _rag_db_stats ne mesure plus rien en ligne. Le repli dit qu'il n'a rien mesure.
        direct.update({"source": "aucune mesure (instantane health absent)", "age_s": None})
        return JSONResponse(direct)
    except Exception as e:
        # Revue du 13/11 : total=0 disait « base vide » ; une erreur n'est pas une mesure (UNKNOWN != NO). Le motif
        # est une CONSTANTE (la page l'insere tel quel) ; le detail de l'erreur reste dans `error`.
        return JSONResponse(
            {"total": None, "no_embedding": None, "domains": [], "tiktoken_ok": False,
             "motif": "non mesure (erreur de lecture)",
             "error": type(e).__name__}, status_code=200)  # CodeQL py/stack-trace-exposure : type seul


@router.post("/api/rag/tokenize")
async def rag_tokenize(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    text = (body or {}).get("text", "") or ""
    try:
        import tiktoken
        n = len(tiktoken.get_encoding("cl100k_base").encode(text))
        method = "tiktoken/cl100k"
    except Exception:
        n = int(len(text.split()) * 1.3)
        method = "approx(words*1.3)"
    return JSONResponse({"ok": True, "tokens": n, "chars": len(text), "method": method})


@router.post("/api/rag/search")
async def rag_search(request: Request):
    """Recherche RAG REELLE, par le hub — le seul process qui porte le RAGEngine.

    Le tableau de bord RAG n'exposait aucune recherche : l'organe de recuperation
    sans sa fonction centrale. Aucun nouveau chemin invente ici — c'est exactement
    celui que le TUI emprunte depuis toujours (`cmd_rag` -> hub `rag action=search`),
    par le proxy `_call` deja present dans ce module.

    Timeout court (30 s) : c'est une route d'AFFICHAGE. Faire attendre deux minutes
    devant une page n'est jamais la bonne reponse — mieux vaut dire qu'on n'a pas su.
    """
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 — corps absent/illisible : on repond au lieu de 500
        body = {}
    topic = str((body or {}).get("q") or (body or {}).get("topic") or "").strip()
    if not topic:
        return JSONResponse({"ok": False, "raison": "requete_vide"}, status_code=400)
    try:
        limite = max(1, min(20, int((body or {}).get("limit") or 8)))
    except (TypeError, ValueError):
        limite = 8
    try:
        r = await _call("rag", {"action": "search", "topic": topic, "limit": limite},
                        timeout=30.0)
    except Exception as e:  # noqa: BLE001
        # Le hub injoignable est une INDISPONIBILITE, pas « zero resultat » : un
        # tableau de bord qui affiche une liste vide dans ce cas ment a son lecteur.
        return JSONResponse(
            {"ok": False, "raison": "hub_injoignable", "erreur": f"{type(e).__name__}: {erreur_publique(e)}"},
            status_code=503)
    texte = ""
    try:
        contenu = ((r or {}).get("result") or {}).get("content")
        if isinstance(contenu, list) and contenu:
            texte = str(contenu[0].get("text") or "")
        elif isinstance((r or {}).get("result"), str):
            texte = r["result"]
    except Exception:  # noqa: BLE001 — forme inattendue : on rend le brut, pas du vide
        texte = ""
    if not texte and (r or {}).get("error"):
        return JSONResponse({"ok": False, "raison": "hub_erreur",
                             "erreur": str(r["error"])[:200]}, status_code=502)
    return JSONResponse({"ok": True, "q": topic, "limit": limite,
                         "texte": texte or "(aucun extrait rendu par le hub)"})


_ARBRE_WEB = Path(__file__).resolve().parents[2] / "sandbox" / "workspace" / "roadmap_arbre_web.json"


def _doc_arbre() -> dict:
    """Document `arbre()` du keeper (tableau noir) ; le JSON va en sandbox, jamais dans docs/ (compte sans droit)."""
    try:
        from nokido_agent.tools.forge_roadmap_keeper import arbre
    except ImportError:  # repli checkout : le pont nokido_agent n'existe pas
        from tools.forge_roadmap_keeper import arbre
    return arbre(out=_ARBRE_WEB)


@router.get("/api/roadmap/arbre")
def roadmap_arbre():
    """Arbre d'evolution de la roadmap (vue `graph_viz.html?vue=roadmap`, 19/10) : {nodes, edges} a plat."""
    try:
        from app.web_hub.roadmap_arbre import graphe, porteurs_en_vol
    except ImportError:
        from nokido_agent.app.web_hub.roadmap_arbre import graphe, porteurs_en_vol
    try:
        doc = _doc_arbre()
        g = graphe(doc, porteurs_en_vol([it.get("cle") for it in doc.get("items") or []]))
        return JSONResponse({"ok": True, "source": "roadmap_keeper.arbre", "genere_le": doc.get("genere_le"),
                             "total": doc.get("total"), "par_etat": doc.get("par_etat"), **g})
    except Exception as e:
        return JSONResponse({"ok": False, "source": "roadmap_keeper.arbre",
                             "error": f"{type(e).__name__}: {erreur_publique(e)}"}, status_code=502)


@router.get("/roadmap/arbre")
def roadmap_arbre_page():
    """Page arbre d'evolution de la roadmap (19/10) : graph_viz.html dans sa vue roadmap, graphe injecte. La page
    vis-network n'etait servie par aucune route ; elle l'est ici, sans toucher a app.py (CRITICAL_FILE)."""
    from fastapi.responses import HTMLResponse
    try:
        from app.web_hub.roadmap_arbre import graphe, page_html, porteurs_en_vol
    except ImportError:
        from nokido_agent.app.web_hub.roadmap_arbre import graphe, page_html, porteurs_en_vol
    try:
        doc = _doc_arbre()
        cles = [it.get("cle") for it in doc.get("items") or []]
        return HTMLResponse(page_html(graphe(doc, porteurs_en_vol(cles))))
    except Exception as e:
        return HTMLResponse("arbre roadmap ILLISIBLE : %s" % type(e).__name__, status_code=502)


@router.get("/swarm/graphe")
def swarm_graphe_page():
    """Vue graphe de l'essaim (19/10) : agents -> taches de tasks.db, sur le gabarit vis-network de l'arbre roadmap."""
    from fastapi.responses import HTMLResponse
    try:
        from app.web_hub import swarm_graphe as _sg
        from app.web_hub.roadmap_arbre import page_html
    except ImportError:
        from nokido_agent.app.web_hub import swarm_graphe as _sg
        from nokido_agent.app.web_hub.roadmap_arbre import page_html
    lignes = _sg.lire_taches()
    if lignes is None:
        # La PAGE marche, c'est sa SOURCE qui est illisible : le dire dans le contenu, jamais en 5xx -- la CI de
        # reference du 19/10 (worktree propre, sans tasks.db) tombait sur test_ui_pages_rendent (502).
        return HTMLResponse("tasks.db ILLISIBLE : graphe de l'essaim non mesure (rien n'est invente)")
    return HTMLResponse(page_html(_sg.graphe_taches(lignes)))


def _golden():
    try:
        from app.web_hub import golden_relecture as _gr
    except ImportError:
        from nokido_agent.app.web_hub import golden_relecture as _gr
    return _gr


@router.get("/golden/relecture")
def golden_relecture_page():
    """Relecture owner LOCALE du jeu de reference RAG (19/10) : 54 questions a trancher, rien ne sort de la machine."""
    from fastapi.responses import HTMLResponse
    _gr = _golden()
    q = _gr.charger()
    if q is None:
        return HTMLResponse("jeu de reference ILLISIBLE : relecture impossible (rien n'est invente)")
    rel = _gr.lire_relecture()
    if rel is None:
        return HTMLResponse("relecture enregistree ILLISIBLE (sandbox/golden_relecture_owner.json) : "
                            "rien n'est ecrase")
    return HTMLResponse(_gr.page_html(q, rel))


@router.post("/api/golden/relecture")
async def golden_relecture_api(request: Request):
    """Enregistre les verdicts owner : ids du jeu seulement, vocabulaire ferme, fusion (rien n'est efface)."""
    _gr = _golden()
    q = _gr.charger()
    if q is None:
        return JSONResponse({"ok": False, "motif": "jeu de reference ILLISIBLE"}, status_code=502)
    try:
        corps = await request.json()
    except Exception:  # noqa: BLE001 -- corps illisible : dit, rien n'est ecrit
        return JSONResponse({"ok": False, "motif": "corps JSON illisible"}, status_code=400)
    r = _gr.enregistrer((corps or {}).get("choix") or {}, {str(x.get("id")) for x in q})
    return JSONResponse(r, status_code=200 if r.get("ok") else 409)


@router.get("/api/graph/proprioception")
def graph_proprio(request: Request):
    """Proprioception du CODE : imports / imported-by / call-graph par fichier.

    RECABLAGE 2026-08-20. Cette route rendait `forge_graph_search.stats()`,
    c'est-a-dire les stats du knowledge-graph -- pas la proprioception. Le
    README promettait pourtant « imports / imported-by / call-graph per file »,
    et ce graphe existe bel et bien : `forge_ast_index`. La capacite etait
    presente, la surface mal cablee -- exactement le genre d'ecart qu'un audit
    declaration/implementation existe pour trouver.

    Contrat :
      - defaut            -> `forge_ast_index.summary()` (fichiers, aretes, age)
      - `?file=<chemin>`  -> `forge_ast_index.ego(file, depth)` (voisinage)
      - `?source=graph`   -> l'ANCIEN comportement, conserve pour qui en depend
    La reponse NOMME sa source : un consommateur ne doit jamais avoir a deviner
    quel graphe il regarde.
    """
    params = request.query_params
    if params.get("source") == "graph":
        try:
            from nokido_agent.app.forge_graph_search import stats as _gstats
            return JSONResponse({"ok": True, "source": "graph_search", "data": _gstats()})
        except Exception as e:
            return JSONResponse({"ok": False, "source": "graph_search",
                                 "error": f"{type(e).__name__}: {erreur_publique(e)}"},
                                status_code=502)
    try:
        from nokido_agent.app import forge_ast_index as _ast_idx

        cible = params.get("file")
        if cible:
            try:
                profondeur = max(1, min(3, int(params.get("depth", "1"))))
            except ValueError:
                profondeur = 1
            data = _ast_idx.ego(cible, profondeur)
        else:
            data = _ast_idx.summary()
        return JSONResponse({"ok": True, "source": "ast_index", "data": data})
    except Exception as e:
        return JSONResponse({"ok": False, "source": "ast_index",
                             "error": f"{type(e).__name__}: {erreur_publique(e)}"},
                            status_code=502)


@router.post("/api/recon/run")
async def recon_run(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    intent = (body or {}).get("intent") or (body or {}).get("obj") or (body or {}).get("objective") or ""
    if not intent:
        return JSONResponse({"ok": False, "error": "intent/obj requis"}, status_code=400)
    target = (body or {}).get("target")
    args = {"intent": intent}
    if target:
        args["target"] = target
    return await _safe("forge_deep_explore", args)


async def _hub_post(route: str, payload: dict, timeout: float = 120.0):
    """POST JSON vers une route REST du hub : memes en-tetes et meme porteur que `_call`.

    `_call` ne parle que JSON-RPC sur `/mcp` : les routes REST du hub
    (`/ingest/url`, `/api/swarm/run`) exigent un POST nu. Le porteur est le MEME
    (`_hub_token` -> FORGE_TOKEN_WEBHUB) et les en-tetes d'identite aussi.
    Rend la reponse httpx telle quelle (corps, code HTTP, en-tetes) : c'est au
    relais de la rendre au client.
    """
    tok = _exiger_jeton_hub()
    headers = {"Content-Type": "application/json",
               "Accept": "application/json",
               "X-Agent-Name": "WEBHUB", "X-Transport": "web_hub/1.0",
               "Authorization": f"Bearer {tok}"}
    async with httpx.AsyncClient(timeout=timeout) as c:
        return await c.post(f"http://127.0.0.1:8766{route}", json=payload, headers=headers)


@router.post("/api/swarm/run")
async def swarm_run(request: Request):
    """ForgeSwarm code-edit (forge_spawn_swarm) : plan = liste de taches DICT
    {task_id, op: edit_sr|create|delete|rename|noop, targets:[file], deps?, prompt?}.
    dry_run defaut True (apercu sur, n'ecrit rien) ; passer dry_run=false pour appliquer.
    UI interactive complete = hub :8766 /forge/swarm (events live).

    CORPS {task} = RELAIS vers le hub (voir plus bas) : le contrat tasks/plan
    ci-dessous reste inchange."""
    try:
        body = await request.json()
    except Exception:
        body = {}

    # RELAIS {task}. Mesure : `swarm.html` POSTe `{task: "<texte>"}` a chaque clic
    # sur « Lancer un swarm reel », et le SEUL handler qui l'accepte (essaim de
    # specialistes, fan-out multi-LLM reel) vit sur le hub :8766
    # (`tools/nokido_hub.py` `swarm_run`, route `/api/swarm/run`). Ici, {task}
    # tombait dans le contrat tasks/plan -> 400 « tasks/plan requis » : le bouton ne
    # reussissait JAMAIS. Le hub accepte le porteur WEBHUB et, a defaut, la loopback
    # que ce relais (127.0.0.1) satisfait ; sa reponse est rendue TELLE QUELLE,
    # code HTTP compris.
    _brut = (body or {}).get("task")
    task = _brut.strip() if isinstance(_brut, str) else ""
    if task and not (body or {}).get("tasks") and not (body or {}).get("plan"):
        # Section K (23/11) : participants CHOISIS dans le menu (`roles` [{role, provider, ask}]),
        # valides et bornes avant relais ; absents -> le hub garde ses roles par defaut.
        from app.web_hub.swarm_debat_acp_vues import roles_swarm
        roles, err = roles_swarm((body or {}).get("roles"))
        if err:
            return JSONResponse({"ok": False, "error": err}, status_code=400)
        relais = {"task": task}
        if roles:
            relais["roles"] = roles
        try:
            resp = await _hub_post("/api/swarm/run", relais)
        except Exception as e:
            return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {erreur_publique(e)}"},
                                status_code=502)
        return Response(content=resp.content, status_code=resp.status_code,
                        media_type=resp.headers.get("content-type") or "application/json")

    tasks = (body or {}).get("tasks")
    if tasks is None:
        tasks = (body or {}).get("plan")
    if isinstance(tasks, dict):
        tasks = [tasks]
    if not isinstance(tasks, list) or not tasks:
        return JSONResponse({"ok": False, "error": (
            "tasks/plan requis : liste non vide de taches. Schema tache = "
            "{task_id, op: edit_sr|create|delete|rename|noop, targets:[file], deps?, prompt?}")},
            status_code=400)
    if not all(isinstance(t, dict) for t in tasks):
        return JSONResponse({"ok": False, "error": (
            "chaque tache doit etre un dict (plan d'essaim code-edit), pas une chaine. "
            "Schema = {task_id, op, targets:[file], prompt}. UI complete: hub :8766 /forge/swarm")},
            status_code=400)
    dry = bool((body or {}).get("dry_run", True))
    return await _safe("forge_spawn_swarm", {"tasks": tasks, "dry_run": dry})


def _rejeu_initial(lignes: list, n_queue: int = 40, n_postal: int = 30) -> list:
    """Lignes du late-join : les `n_queue` dernieres + les `n_postal` derniers evenements `topic=postal`
    plus anciens (owner 23/11 : Chat de /postal « en attente de messages… » alors que le miroir portait
    des centaines de courriers -- noyes sous le bruit tools/swarm, hors des 40 dernieres lignes).
    Ordre du fichier (chronologique), aucune ligne rejouee deux fois."""
    lignes = [ln for ln in lignes if ln.strip()]
    debut = max(0, len(lignes) - n_queue)
    anciens = []
    for ln in reversed(lignes[:debut]):
        if len(anciens) >= n_postal:
            break
        if '"postal"' in ln:
            try:
                if json.loads(ln).get("topic") == "postal":
                    anciens.append(ln)
            except ValueError:  # muet-ok : ligne JSONL partielle, ignoree au rejeu comme au suivi
                continue
    return anciens[::-1] + lignes[debut:]


_SWARM_SSE_ACTIFS = 0
_SWARM_SSE_LOCK = threading.Lock()
_SWARM_SSE_LECTURE_MAX = 262144  # octets lus au plus par rejeu initial ou par tick de suivi


def _acquerir_slot_swarm_sse() -> bool:
    """Audit Cloudflare 18/12 (F-d142643f0f) : plafond de flux swarm simultanes. LAFORGE_SWARM_SSE_MAX (defaut 8),
    lu a chaque connexion."""
    global _SWARM_SSE_ACTIFS
    try:
        plafond = max(1, int(os.environ.get("LAFORGE_SWARM_SSE_MAX") or 8))
    except ValueError:
        plafond = 8
    with _SWARM_SSE_LOCK:
        if _SWARM_SSE_ACTIFS >= plafond:
            return False
        _SWARM_SSE_ACTIFS += 1
        return True


def _liberer_slot_swarm_sse() -> None:
    global _SWARM_SSE_ACTIFS
    with _SWARM_SSE_LOCK:
        if _SWARM_SSE_ACTIFS > 0:
            _SWARM_SSE_ACTIFS -= 1


def _lire_queue_bornee(log: Path) -> tuple[list[str], int]:
    """Dernieres lignes du journal sans le charger entier (au plus _SWARM_SSE_LECTURE_MAX octets de fin).
    Rend (lignes, position de fin) ; la premiere ligne d'une lecture tronquee, coupee, est jetee."""
    taille = log.stat().st_size
    debut = max(0, taille - _SWARM_SSE_LECTURE_MAX)
    with open(log, "rb") as f:
        f.seek(debut)
        brut = f.read(_SWARM_SSE_LECTURE_MAX)
    lignes = brut.decode("utf-8", "replace").splitlines()
    if debut > 0 and lignes:
        lignes = lignes[1:]
    return lignes, debut + len(brut)


@router.get("/api/swarm/stream")
async def swarm_stream(request: Request):
    """Flux SSE LIVE de la collaboration swarm. Suit sandbox/reflexion.jsonl (miroir
    cross-process de forge_swarm_bus) : marche meme si le swarm tourne dans le hub.
    Late-join = rejoue les 40 derniers events, puis follow (keepalive ~15s idle)."""
    import asyncio

    async def gen():
        # Slot pris DANS le generateur et rendu dans finally (patron du flux vitals d'app.py).
        if not _acquerir_slot_swarm_sse():
            yield "event: error\ndata: " + json.dumps({"error": "trop de flux swarm simultanes"}) + "\n\n"
            return
        try:
            async for evt in _suivre_swarm(request):
                # Client parti : on rend le slot TOUT DE SUITE au lieu de produire pour personne
                # (NR test_sse_deconnexion_nr, CI 6562cce31 du 20/12).
                if await request.is_disconnected():
                    break
                yield evt
        finally:
            _liberer_slot_swarm_sse()

    async def _suivre_swarm(request):
        log = _REFLEX_LOG
        pos = 0
        try:
            if log.exists():
                lignes, pos = _lire_queue_bornee(log)
                for ln in _rejeu_initial(lignes):
                    yield f"data: {ln}\n\n"
        except Exception:
            pos = 0
        idle = 0
        while True:
            await asyncio.sleep(1.0)
            # Mesure 2026-08-26, motif partage par les trois flux du portail : un SSE ne
            # s'arrete jamais de lui-meme, et tant qu'on n'ecrit pas dans une socket
            # fermee on ne sait pas que le client est parti. Celui-ci boucle a la
            # SECONDE : sans cette demande, un onglet ferme laisse un reveil par seconde,
            # pour personne, indefiniment.
            if await request.is_disconnected():
                break
            emitted = False
            try:
                if log.exists():
                    sz = log.stat().st_size
                    if sz < pos:
                        pos = 0  # rotation/trim
                    if sz > pos:
                        with open(log, "rb") as f:
                            f.seek(pos)
                            brut = f.read(_SWARM_SSE_LECTURE_MAX)
                        # lecture pleine : s'arreter a la derniere fin de ligne, la suite au tick suivant
                        coupe = len(brut)
                        if len(brut) == _SWARM_SSE_LECTURE_MAX and b"\n" in brut:
                            coupe = brut.rfind(b"\n") + 1
                        pos += coupe
                        chunk = brut[:coupe].decode("utf-8", "replace")
                        for ln in chunk.splitlines():
                            if ln.strip():
                                yield f"data: {ln}\n\n"
                                emitted = True
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/web_hub/wired_routes.py', 599, exc_info=True)
            idle = 0 if emitted else idle + 1
            if idle >= 15:
                yield ": keepalive\n\n"
                idle = 0

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/api/agents")
async def agents():
    """Registre LIVE des providers/agents (remplace le AGENTS hardcode de postal).

    Borne a 10 s : `list_providers` interroge les backends LLM, donc cette route herite
    de leur etat. Un backend fige ne doit pas figer la page qui l'affiche."""
    try:
        data = _content(await _call("hub", {"action": "list_providers"}, timeout=10.0))
    except Exception as e:
        # TROIS etats : on distingue « le hub a refuse » de « le hub n'a pas repondu a
        # temps ». Le second n'est pas une panne du registre, c'est un backend qui tarde
        # — et le dire evite d'aller chercher un bug la ou il n'y en a pas.
        _lent = "Timeout" in type(e).__name__ or "Timeout" in str(e)
        return JSONResponse(
            {"ok": False, "agents": {},
             "error": ("le hub n'a pas repondu en 10 s — list_providers sonde les "
                       "backends LLM, l'un d'eux est probablement fige"
                       if _lent else erreur_publique(e)),
             "cause": "backend_lent" if _lent else "appel_refuse"},
            status_code=503 if _lent else 502)
    agents_map: dict[str, dict] = {}
    items = data if isinstance(data, list) else (data.get("providers") if isinstance(data, dict) else None)
    if isinstance(items, list):
        for p in items:
            if isinstance(p, dict):
                name = (p.get("name") or p.get("id") or p.get("role") or "?").upper()
                agents_map[name] = {"ring": p.get("ring", "?"), "channel": p.get("channel") or p.get("transport") or "",
                                    "transport": p.get("transport") or p.get("kind") or "provider"}
    elif isinstance(data, dict):
        agents_map = {k.upper(): (v if isinstance(v, dict) else {"info": v}) for k, v in data.items()}
    # 23/11 owner « ring illisible » : le ring vient du registre des identites (meme lecteur que forge_network_logger).
    try:
        try:
            from nokido_agent.app import forge_network_logger as _fnl
        except ImportError:
            import forge_network_logger as _fnl  # type: ignore[no-redef]
        ring_registre, non_agents = _fnl.rings_registre(), sorted(_fnl.NON_AGENTS)
    except Exception:
        ring_registre, non_agents = {}, ["M2M", "POSTAL", "REASONING"]
    return JSONResponse({"ok": True, "agents": agents_map, "raw": data,
                         "ring_registre": ring_registre, "non_agents": non_agents})


@router.post("/api/ingest")
async def ingest(request: Request):
    """Ingestion sidebar. URL -> file de veille REELLE (hub /ingest/url, table
    biblio_raw status=unverified). Le hub n'a PAS de classifieur domain/tags a
    l'ingestion : on rend un statut HONNETE (queued), jamais un domain/tags
    fabrique. Texte libre = pas de backend -> refus explicite, pas un faux OK."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    data = (body or {}).get("data") or {}
    url = str(data.get("url") or "").strip()
    text = str(data.get("text") or "").strip()
    if not url:
        msg = ("ingestion texte non branchee — fournir une URL" if text else "url requise")
        return JSONResponse({"ok": False, "error": msg}, status_code=400)
    ok_url, motif_url = await asyncio.to_thread(_valider_url_externe, url)
    if not ok_url:
        return JSONResponse({"ok": False, "error": f"url invalide: {motif_url}"}, status_code=400)
    tok = _hub_token()
    if not tok:
        return JSONResponse({"ok": False, "error": "FORGE_TOKEN_WEBHUB absent : relais hub refuse"},
                            status_code=503)
    payload = {"url": url, "title": str(data.get("title") or url)[:200], "source": "sidebar"}
    headers = {"Content-Type": "application/json", "X-Agent-Name": "WEBHUB",
               "Authorization": f"Bearer {tok}"}
    try:
        async with httpx.AsyncClient(timeout=30.0) as c:
            r = await c.post("http://127.0.0.1:8766/ingest/url", json=payload, headers=headers)
        d = r.json()
    except Exception as e:
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {erreur_publique(e)}"}, status_code=502)
    if d.get("ok"):
        return JSONResponse({"ok": True, "queued": True, "id": d.get("id"),
                             "note": "en file de veille (biblio_raw, unverified)"})
    return JSONResponse({"ok": False, "error": d.get("error", "hub refus")}, status_code=502)


# ── Epistemic dashboard : router DEJA PRET dans epistemic.py mais jamais monte.
# On l'attache transitivement (router.include_router) -> il herite du mount de
# wired_router dans app.py, sans toucher app.py (CRITICAL_FILE). Best-effort.
# Page: /epistemic/{topic} · API: /epistemic/api/trajectory|conflicts|heatmap/{topic}.
try:
    from app.web_hub.epistemic import router as _epistemic_router
    if _epistemic_router is not None:
        router.include_router(_epistemic_router, prefix="/epistemic")
except Exception:
    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/web_hub/wired_routes.py', 686, exc_info=True)


# ── GET UIs /rag, /swarm, /postal : pages orphelines de la wave 1.
# On les expose directement sur le router de wired_routes pour les rendre fonctionnelles
# sur le portail :7400, sans toucher à app.py (CRITICAL_FILE).
@router.get("/rag")
async def rag_page():
    """Page RAG dashboard."""
    from fastapi.responses import HTMLResponse
    p = Path(__file__).resolve().parent / "rag_dashboard.html"
    return HTMLResponse(p.read_text(encoding="utf-8"))


def _page_html(nom: str) -> str:
    """Gabarit du portail servi SANS marqueur de porteur (meme geste que le hub).

    Le hub (tools/nokido_hub.py, `debate_ui`) remplace `__LAFORGE_BEARER__` par ""
    avant de servir. Sans cette substitution, `swarm.html:5` garde le marqueur
    LITTERAL : la page envoie `Authorization: Bearer __LAFORGE_BEARER__`, et
    `auth.extract_token` lit l'en-tete AVANT le cookie -> 401 meme connecte.
    """
    p = Path(__file__).resolve().parent / f"{nom}.html"
    return p.read_text(encoding="utf-8").replace("__LAFORGE_BEARER__", "")


@router.get("/swarm")
async def swarm_page():
    """Page Swarm specialist runner."""
    from fastapi.responses import HTMLResponse
    return HTMLResponse(_page_html("swarm"))


@router.get("/postal")
async def postal_page():
    """Page Postal mailbox interface."""
    from fastapi.responses import HTMLResponse
    return HTMLResponse(_page_html("postal"))


# ── Vues de /hub (persona, cap, federation, souverainete) : donnees MESUREES, module dedie
# (consigne ui_lot_owner_20261123_soir section G) -- monte ici pour ne pas toucher app.py.
from app.web_hub.hub_vues import router as _hub_vues_router  # noqa: E402

router.include_router(_hub_vues_router)

# ── Section K : participants mesures du swarm et options du debat (module dedie).
from app.web_hub.swarm_debat_acp_vues import router as _swarm_debat_router  # noqa: E402

router.include_router(_swarm_debat_router)

# ── Lot M : pages canoniques des onglets de :8766/forge/network (module dedie, relais des API du hub).
from app.web_hub.hub_onglets_vues import router as _hub_onglets_router  # noqa: E402

router.include_router(_hub_onglets_router)


# ── Maison — rubrique dashboard flotte edge domotique (portail :7400).
# Logique dans app/forge_edge_fleet.py (organe fleet) ; routes fines ici.
# Protegees par le middleware auth web_hub. ADB = lecture seule allowlist.
@router.get("/maison")
async def maison_page():
    """Dashboard Maison — flotte edge domotique (reel, pas demo)."""
    from fastapi.responses import HTMLResponse
    return HTMLResponse(_page_html("edge_maison"))


@router.get("/api/edge/fleet")
async def edge_fleet_api():
    """Liste des devices edge (reel). Rafraichit le heartbeat host au passage, et celui des
    noeuds edge http passifs (heartbeat TIRE : ils ne poussent rien)."""
    from app.forge_edge_fleet import list_edges, heartbeat_self, sonder_noeuds_http
    try:
        await asyncio.to_thread(heartbeat_self)  # sync (psutil + ollama probe) hors event-loop
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/web_hub/wired_routes.py', 735, exc_info=True)
    try:
        await asyncio.to_thread(sonder_noeuds_http)
    except Exception:  # muet-ok : un noeud injoignable vieillit en STALE, la liste le montre
        pass
    edges = await asyncio.to_thread(list_edges)
    return JSONResponse(edges)


@router.get("/api/edge/stats")
async def edge_stats_api():
    """Statistiques agregees. Rafraichit le heartbeat host d'abord pour que le
    compteur EN LIGNE colle aux badges de /api/edge/fleet (coherence tuiles/table)."""
    from app.forge_edge_fleet import fleet_stats, heartbeat_self, sonder_noeuds_http
    try:
        await asyncio.to_thread(heartbeat_self)  # meme refresh que /fleet -> statut coherent
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/web_hub/wired_routes.py', 752, exc_info=True)
    try:
        await asyncio.to_thread(sonder_noeuds_http)
    except Exception:  # muet-ok : un noeud injoignable vieillit en STALE, la liste le montre
        pass
    return JSONResponse(await asyncio.to_thread(fleet_stats))


_EDGE_HEARTBEAT_MAX_BYTES = 32 * 1024
_EDGE_NAME_MAX_LEN = 128
_URL_EXTERNE_MAX_LEN = 2048
_HOTES_INTERDITS = frozenset({
    "localhost",
    "ip6-localhost",
    "ip6-loopback",
    "metadata",
    "metadata.google.internal",
    "metadata.goog",
})
_SUFFIXES_INTERDITS = (
    ".local",
    ".internal",
    ".localhost",
    ".localdomain",
    ".arpa",
    ".nip.io",
    ".sslip.io",
    ".localtest.me",
    ".traefik.me",
)


def _ip_interdite(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Vrai si l'adresse IP vise bouclage, prive, lien-local, metadonnees ou non-global."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        if _ip_interdite(ip.ipv4_mapped):
            return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
        or not ip.is_global
    )


def _valider_url_externe(url: str) -> tuple[bool, str]:
    """Valide une URL externe contre le SSRF (http/https uniquement, aucun hote interne/local)."""
    if not isinstance(url, str):
        return False, "url invalide"
    u = url.strip()
    if not u or len(u) > _URL_EXTERNE_MAX_LEN:
        return False, "url absente ou trop longue"
    if any(ord(ch) <= 0x20 or ord(ch) == 0x7F for ch in u):
        return False, "url contient des caracteres interdits"
    parsed = urlsplit(u)
    if parsed.scheme.lower() not in ("http", "https"):
        return False, "schema refuse (http/https uniquement)"
    if parsed.username or parsed.password:
        return False, "identifiants dans l'url refuses"
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or "%" in host:
        return False, "hote absent ou invalide"
    if host in _HOTES_INTERDITS or host.endswith(_SUFFIXES_INTERDITS):
        return False, "hote interne ou metadonnees refuse"
    try:
        port = parsed.port
    except ValueError:
        return False, "port invalide"
    if port is not None and not (1 <= port <= 65535):
        return False, "port hors plage"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        labels = host.split(".")
        if len(labels) < 2:
            return False, "hote non qualifie refuse"
        if all(
            lbl.isdigit()
            or lbl.startswith("0x")
            or (len(lbl) > 1 and lbl.startswith("0") and all(c in "01234567" for c in lbl))
            for lbl in labels
        ):
            return False, "notation IP obfusquee refusee"
        try:
            infos = socket.getaddrinfo(
                host,
                port or (443 if parsed.scheme.lower() == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        except OSError:
            return True, ""
        for info in infos:
            addr = info[4][0].split("%", 1)[0]
            try:
                resolved_ip = ipaddress.ip_address(addr)
            except ValueError:
                return False, "adresse resolue invalide"
            if _ip_interdite(resolved_ip):
                return False, "hote resolu vers une adresse interdite"
        return True, ""
    if _ip_interdite(ip):
        return False, "adresse IP interdite (bouclage/prive/lien-local/metadonnees)"
    return True, ""


async def _lire_json_borne(request: Request, max_octets: int) -> tuple[dict | None, JSONResponse | None]:
    """Lit un objet JSON avec borne stricte de taille (413 si depassee)."""
    cl = request.headers.get("content-length") if hasattr(request, "headers") else None
    if cl:
        try:
            if int(cl) > max_octets:
                return None, JSONResponse({"error": "payload trop volumineux"}, status_code=413)
        except ValueError:  # muet-ok : en-tete invalide, la lecture bornee qui suit decide
            pass
    try:
        if hasattr(request, "body"):
            raw = await request.body()
            if len(raw) > max_octets:
                return None, JSONResponse({"error": "payload trop volumineux"}, status_code=413)
            body = json.loads(raw.decode("utf-8"))
        else:
            body = await request.json()
            if len(json.dumps(body, ensure_ascii=False).encode("utf-8")) > max_octets:
                return None, JSONResponse({"error": "payload trop volumineux"}, status_code=413)
    except Exception as e:
        return None, JSONResponse({"error": erreur_publique(e)}, status_code=400)
    if not isinstance(body, dict):
        return None, JSONResponse({"error": "objet JSON attendu"}, status_code=400)
    return body, None


@router.post("/api/edge/heartbeat")
async def edge_heartbeat_api(request: Request):
    """Ingestion heartbeat depuis un device edge externe (valide schema/hote/taille)."""
    from app.forge_edge_fleet import heartbeat_from_http
    body, err_resp = await _lire_json_borne(request, _EDGE_HEARTBEAT_MAX_BYTES)
    if err_resp is not None:
        return err_resp
    assert body is not None
    name = str(body.get("name") or "").strip()
    if not name or len(name) > _EDGE_NAME_MAX_LEN:
        return JSONResponse({"error": "name requis (<= 128 car.)"}, status_code=400)
    url = str(body.get("url") or "").strip()
    ok_url, motif_url = await asyncio.to_thread(_valider_url_externe, url)
    if not ok_url:
        return JSONResponse({"error": f"url refusee: {motif_url}"}, status_code=400)
    try:
        eid = await asyncio.to_thread(heartbeat_from_http, body)
        return JSONResponse({"ok": True, "edge_id": eid})
    except Exception as e:
        return JSONResponse({"error": erreur_publique(e)}, status_code=400)


@router.post("/api/edge/scan")
async def edge_scan_api():
    """Scan ADB : enregistre les devices Android connectes comme edges reels."""
    from app.forge_edge_fleet import scan_adb_into_fleet
    try:
        found = await asyncio.to_thread(scan_adb_into_fleet)
        return JSONResponse({"ok": True, "found": found, "count": len(found)})
    except Exception as e:
        return JSONResponse({"error": erreur_publique(e)}, status_code=500)


@router.post("/api/edge/adb")
async def edge_adb_api(request: Request):
    """Commande ADB lecture seule (allowlist) sur le device cible (ou actif)."""
    from app.forge_edge_fleet import adb_readonly
    body = await request.json()
    res = await asyncio.to_thread(adb_readonly, body.get("cmd", ""), body.get("device"))
    return JSONResponse(res, status_code=200 if res.get("ok") else 400)


@router.post("/api/edge/adb/control")
async def edge_adb_control_api(request: Request):
    """Controle ADB gouverne (Phase 2) : destructif exige confirm=true.
    Renvoie toujours 200 ; l'etat (ok / needs_confirm / error) est dans le corps.
    """
    from app.forge_edge_fleet import adb_control
    body = await request.json()
    res = await asyncio.to_thread(adb_control, body.get("cmd", ""), bool(body.get("confirm")),
                                  body.get("device"))
    return JSONResponse(res)


@router.get("/api/edge/ota/files")
async def edge_ota_files_api():
    """Fichiers distribuables depuis le staging OTA (Phase 3)."""
    from app.forge_edge_fleet import list_ota_files
    return JSONResponse(list_ota_files())


@router.post("/api/edge/push")
async def edge_push_api(request: Request):
    """Distribue un fichier OTA vers un edge (Phase 3, checksum verifie)."""
    from app.forge_edge_fleet import push_to_edge
    body = await request.json()
    res = await asyncio.to_thread(push_to_edge, body.get("edge_id", ""),
                                  body.get("filename", ""), body.get("remote_path"))
    return JSONResponse(res)


@router.get("/forge/debate")
async def debate_page():
    """Debat inter-agents — mode LATENT self-model local (RecursiveMAS, ~-60% tokens) ou
    texte-cloud. Page servie ici ; le run tourne en subprocess deporte (torch isole)."""
    from fastapi.responses import HTMLResponse
    here = Path(__file__).resolve().parent
    for cand in (here / "forge_debate.html", here / "templates" / "forge_debate.html"):
        if cand.is_file():
            return HTMLResponse(cand.read_text(encoding="utf-8"))
    return HTMLResponse(
        "<h1>Debat inter-agents</h1><p>GUI en cours de livraison. "
        "API prete : POST /api/debate/run {objective, constraint, rounds, latent}.</p>")


_DEBATE_LOCK = threading.Lock()
_DEBATE_ACTIVE = 0
_DEBATE_MAX_CONCURRENT = 2


def _acquerir_slot_debat() -> bool:
    """Reserve un slot de debat dans la limite de concurrence (non bloquant)."""
    global _DEBATE_ACTIVE
    with _DEBATE_LOCK:
        if _DEBATE_ACTIVE >= _DEBATE_MAX_CONCURRENT:
            return False
        _DEBATE_ACTIVE += 1
        return True


def _liberer_slot_debat() -> None:
    """Libere un slot de debat apres execution ou echec."""
    global _DEBATE_ACTIVE
    with _DEBATE_LOCK:
        if _DEBATE_ACTIVE > 0:
            _DEBATE_ACTIVE -= 1


def _executer_debat(req_f, out_f, timeout_s):
    """Worker DEPORTE (tools/forge_debate_run_job.py) : torch/modele jamais charges dans :7400."""
    import subprocess
    import sys as _sys
    launcher = Path(__file__).resolve().parents[2] / "tools" / "forge_debate_run_job.py"
    return subprocess.run(
        [_sys.executable, str(launcher), "--params", str(req_f), "--out", str(out_f)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_s)


@router.post("/api/debate/run")
async def debate_run_api(request: Request):
    """Lance un debat multi-tour. latent=true -> relais self-model LOCAL (RecursiveMAS,
    ~-60% tokens d'input, CPU ~30-90s) ; sinon texte-cloud. Le debat tourne en SUBPROCESS
    deporte (forge_debate_run_job) : torch/modele JAMAIS charge dans web_hub :7400."""
    import subprocess
    try:
        body = await request.json()
    except Exception:
        body = {}
    objective = str((body or {}).get("objective") or "").strip()
    if not objective:
        return JSONResponse({"ok": False, "error": "objective requis"}, status_code=400)
    constraint = str((body or {}).get("constraint") or "Repondre concis.").strip()
    try:
        rounds = max(1, min(3, int((body or {}).get("rounds") or 1)))
    except Exception:
        rounds = 1
    latent = bool((body or {}).get("latent"))
    # Section K (23/11) : participants (nom, provider, role), juge, critere d'arret -- valides ici.
    from app.web_hub.swarm_debat_acp_vues import params_debat
    participants, juge, arret, effort, err = params_debat(body or {})
    if err:
        return JSONResponse({"ok": False, "error": err}, status_code=400)
    # effort demande sans nombre de tours : l'effort fixe les tours
    if (body or {}).get("effort") and not body.get("rounds"):
        rounds = {"bas": 1, "moyen": 2, "haut": 3}[effort]

    if not _acquerir_slot_debat():
        return JSONResponse(
            {"ok": False, "error": "trop de debats simultanes (plafond atteint)"},
            status_code=429,
        )

    try:
        work = Path(tempfile.mkdtemp(prefix="nokido_debate_"))
        try:
            req_f = work / "req.json"
            out_f = work / "out.json"
            params = {"objective": objective, "constraint": constraint, "rounds": rounds, "latent": latent,
                      "juge": juge, "arret": arret, "effort": effort}
            if participants:
                params["participants"] = participants
            req_f.write_text(json.dumps(params), encoding="utf-8")
            timeout_s = 150 if latent or effort == "haut" else 90

            try:
                r = await asyncio.to_thread(_executer_debat, req_f, out_f, timeout_s)
            except subprocess.TimeoutExpired:
                return JSONResponse({"ok": False, "error": f"debat timeout >{timeout_s}s"}, status_code=504)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"ok": False, "error": erreur_publique(e)}, status_code=500)

            if r.returncode != 0:
                return JSONResponse(
                    {"ok": False, "error": f"debat rc={r.returncode}: {(r.stderr or '')[-400:]}"},
                    status_code=500)
            try:
                res = json.loads(out_f.read_text(encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"ok": False, "error": f"resultat illisible: {erreur_publique(e)}"}, status_code=500)
            res["ok"] = True
            return JSONResponse(res)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    finally:
        _liberer_slot_debat()


@router.post("/api/netcfg/switch/download")
async def netcfg_switch_download_api(request: Request):
    """Recupere la running-config d'un switch autorise (dry-run par defaut)."""
    from app.netcfg.sftp_manager import download_running_config
    try:
        body = await request.json()
    except Exception:
        body = {}
    res = download_running_config(
        host=str((body or {}).get("host") or ""),
        user=str((body or {}).get("user") or "admin"),
        dest_path=str((body or {}).get("dest_path") or "running-config.cfg"),
        dry_run=bool((body or {}).get("dry_run", True)),
        port=int((body or {}).get("port") or 22),
    )
    return JSONResponse(res.to_dict(), status_code=200 if res.success else 400)


@router.post("/api/netcfg/switch/upload")
async def netcfg_switch_upload_api(request: Request):
    """Envoie une config locale vers un switch autorise (dry-run par defaut)."""
    from app.netcfg.sftp_manager import upload_config
    try:
        body = await request.json()
    except Exception:
        body = {}
    res = upload_config(
        host=str((body or {}).get("host") or ""),
        user=str((body or {}).get("user") or "admin"),
        src_path=str((body or {}).get("src_path") or ""),
        dry_run=bool((body or {}).get("dry_run", True)),
        confirm_real=bool((body or {}).get("confirm_real", False)),
        port=int((body or {}).get("port") or 22),
    )
    return JSONResponse(res.to_dict(), status_code=200 if res.success else 400)


@router.post("/api/netcfg/switch/putty")
async def netcfg_switch_putty_api(request: Request):
    """Rend une ligne de commande PuTTY preconfiguree sans secret en clair."""
    from app.netcfg.sftp_manager import build_putty_command
    try:
        body = await request.json()
    except Exception:
        body = {}
    res = build_putty_command(
        host=str((body or {}).get("host") or ""),
        user=str((body or {}).get("user") or "admin"),
        port=int((body or {}).get("port") or 22),
        secret_ref=(body or {}).get("secret_ref"),
    )
    return JSONResponse(res.to_dict(), status_code=200 if res.success else 400)

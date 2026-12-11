# -*- coding: utf-8 -*-
"""hub_vues.py — donnees MESUREES des vues de `/hub` (consigne ui_lot_owner_20261123_soir, section G).

Module de vues DEDIE (app.py est CRITICAL_FILE) : monte par `wired_routes.router`. Chaque route
cite sa source reelle et rend un etat a trois valeurs -- `ok`, `absent` (la source n'existe pas),
`illisible` (elle existe mais ne se lit pas) -- avec une `raison`. Une valeur inconnue s'affiche
« — », jamais 0 ni une valeur de demonstration.

  /api/hub/persona/directives  directives durables de l'owner (sandbox/persona_directives.json,
                               depose par tools/forge_directive_audit.py:415)
  /api/hub/cap                 cap / jalons / bloqueurs (docs/roadmap_state.json, publie par
                               app/forge_ssot_maintainer.py:578 refresh_state)
  /api/hub/federation/registre clients gouvernes (config/agent_identities.json) + serveurs MCP
                               federes (sandbox/mcp_federation.json, app/forge_mcp_federation.py:30)
                               -- AUCUN secret : ni headers, ni env, ni args, ni query d'URL
  /api/hub/souverainete        part locale/cloud et providers lus du journal reseau
                               (forge_network_logger.net_history) + etat de la membrane
                               (forge_sovereign_membrane.agent_expose, DOMAINES_PUBLICS)

La vue Maison n'a pas de route ici : elle lit les MEMES API que `/maison`
(`/api/edge/fleet`, `/api/edge/stats`, wired_routes.py:832/849).
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parent.parent.parent
try:  # 10/12 : cliquet racine des donnees -- donnees via racine_donnees()
    from nokido_agent.app.forge_db_path import racine_donnees as _racine_donnees
except ImportError:
    from app.forge_db_path import racine_donnees as _racine_donnees
PERSONA_ART = _racine_donnees() / "sandbox" / "persona_directives.json"
ROADMAP_STATE = ROOT / "docs" / "roadmap_state.json"
REGISTRE_IDENTITES = ROOT / "config" / "agent_identities.json"
FEDERATION_CONFIG = _racine_donnees() / "sandbox" / "mcp_federation.json"

TIRET = "—"
_MARQUEURS_LOCAUX = ("ollama", "llama", "lmstudio", "npu", "embed", "local")

router = APIRouter()


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(p).replace("\\", "/")


def _age(ts: Any) -> tuple[int | None, str]:
    """(age en s, libelle) ; (None, '—') si l'horodatage manque : inconnu n'est pas frais."""
    try:
        s = max(0, int(time.time() - float(ts)))
    except (TypeError, ValueError):
        return None, TIRET
    if not ts:
        return None, TIRET
    if s < 60:
        lib = "%d s" % s
    elif s < 3600:
        lib = "%d min" % (s // 60)
    elif s < 86400:
        lib = "%d h" % (s // 3600)
    else:
        lib = "%d j" % (s // 86400)
    quand = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts)))
    return s, "%s (il y a %s)" % (quand, lib)


def _lire_json(p: Path) -> tuple[str, Any, str]:
    """('ok'|'absent'|'illisible', donnee, raison)."""
    if not Path(p).exists():
        return "absent", None, "source absente : %s" % _rel(p)
    try:
        return "ok", json.loads(Path(p).read_text(encoding="utf-8")), ""
    except Exception as exc:  # noqa: BLE001 - illisible est un etat, dit tel quel
        return "illisible", None, "source illisible : %s (%s)" % (_rel(p), type(exc).__name__)


# ------------------------------------------------------------------------------------------- persona
_REVOCATION = ("— non tracée : aucun registre de révocation n'existe "
               "(forge_directive_audit n'enregistre ni contre-ordre ni retrait)")


def etat_persona() -> dict:
    etat, d, raison = _lire_json(PERSONA_ART)
    base = {"etat": etat, "raison": raison, "source": _rel(PERSONA_ART),
            "producteur": "tools/forge_directive_audit.py:415 (hook SessionStart)", "items": []}
    if etat == "absent":
        base["raison"] = ("Directives non déposées : elles sont extraites des transcripts par le hook de "
                          "session (forge_directive_audit), que ce service ne peut pas lire lui-même — "
                          + raison)
    if etat != "ok":
        base["resume"] = TIRET + " " + base["raison"]
        return base
    d = d if isinstance(d, dict) else {}
    _, age = _age(d.get("genere_ts"))
    items = []
    for x in d.get("directives") or []:
        if not isinstance(x, dict):
            continue
        texte = str(x.get("texte") or "").strip()
        if not texte:
            continue
        statut = "consignée (trace écrite)" if x.get("consignee") else "non consignée (dite, sans trace écrite)"
        if x.get("recidive"):
            statut += " · récidive"
        items.append({
            "texte": texte,
            "date": str(x.get("date") or TIRET),
            "source": "transcript de session owner · extrait par forge_directive_audit",
            "statut": statut,
            "revocation": _REVOCATION,
        })
    n_tr = d.get("n_transcripts")
    base["items"] = items
    base["resume"] = "%d directives durables · %s transcripts lus · %s écartées (forme de rapport) · généré %s" % (
        len(items), TIRET if n_tr is None else n_tr,
        TIRET if d.get("n_ecartes_forme") is None else d.get("n_ecartes_forme"), age)
    if not items:
        base["raison"] = "source lisible mais vide : aucune directive durable extraite"
    return base


# ------------------------------------------------------------------------------------------- cap
def _liste_txt(v: Any) -> list[str]:
    return [str(x) for x in (v or []) if str(x).strip()] if isinstance(v, list) else []


def etat_cap() -> dict:
    etat, d, raison = _lire_json(ROADMAP_STATE)
    base = {"etat": etat, "raison": raison, "source": _rel(ROADMAP_STATE),
            "producteur": "app/forge_ssot_maintainer.py:578 refresh_state",
            "horizon": TIRET, "suivant": TIRET, "next_items": [], "blockers": [], "prios": [],
            "statuts": TIRET, "genere": TIRET}
    if etat != "ok":
        return base
    d = d if isinstance(d, dict) else {}
    base["horizon"] = str(d.get("current_milestone") or "").strip() or (TIRET + " aucun jalon courant publié")
    base["suivant"] = str(d.get("next_milestone") or "").strip() or (TIRET + " aucun jalon suivant publié")
    base["next_items"] = _liste_txt(d.get("next_items")) or [TIRET + " aucun prochain pas publié"]
    base["blockers"] = _liste_txt(d.get("blockers")) or [TIRET + " aucun bloqueur ouvert publié"]
    rm = d.get("roadmap") if isinstance(d.get("roadmap"), dict) else {}
    base["prios"] = [{"p": p, "items": _liste_txt(rm.get(p)) or [TIRET + " aucun item ouvert publié"]}
                     for p in ("P0", "P1", "P2")]
    st = d.get("roadmap_statuts")
    if isinstance(st, dict) and st:
        base["statuts"] = " · ".join("%s %s" % (k, v) for k, v in sorted(st.items()))
    _, base["genere"] = _age(d.get("generated_ts"))
    base["producteur"] = "%s (%s)" % (d.get("generated_by") or "forge_ssot_maintainer", base["producteur"])
    return base


# ------------------------------------------------------------------------------------------- federation
def _agent_expose(nom: str, ring: Any) -> bool | None:
    try:
        from nokido_agent.app.forge_sovereign_membrane import agent_expose
    except Exception:  # noqa: BLE001
        try:
            from app.forge_sovereign_membrane import agent_expose  # type: ignore
        except Exception:  # noqa: BLE001 - membrane illisible : None, dit « — »
            return None
    try:
        return bool(agent_expose(nom, ring if isinstance(ring, int) else None))
    except Exception:  # noqa: BLE001
        return None


def _clients() -> tuple[str, list[dict], str]:
    etat, d, raison = _lire_json(REGISTRE_IDENTITES)
    if etat != "ok":
        return etat, [], raison
    agents = (d or {}).get("agents") if isinstance(d, dict) else None
    out = []
    for nom, v in (agents or {}).items():
        if not isinstance(v, dict) or str(nom).startswith("_"):
            continue
        ring = v.get("ring")
        exp = _agent_expose(nom, ring)
        out.append({
            "nom": str(nom), "acteur": str(v.get("actor") or TIRET),
            "ring": TIRET if ring is None else str(ring),
            "canal": str(v.get("channel") or TIRET), "type": str(v.get("kind") or TIRET),
            "surface": str(v.get("surface") or TIRET), "machine": str(v.get("machine") or TIRET),
            "membrane": TIRET if exp is None else ("exposé (sujets privés retenus)" if exp else "non exposé"),
            "_r": ring if isinstance(ring, int) else 99,
        })
    out.sort(key=lambda x: (x["_r"], x["nom"]))
    for x in out:
        x.pop("_r", None)
    return "ok", out, ""


def _cible_sans_secret(spec: dict) -> str:
    """Commande nue (stdio) ou schema://hote:port/chemin (http) : ni args, ni env, ni query, ni userinfo."""
    url = spec.get("url") or spec.get("serverUrl")
    if url:
        try:
            u = urlsplit(str(url))
            hote = u.hostname or ""
            if u.port:
                hote += ":%d" % u.port
            return "%s://%s%s" % (u.scheme, hote, u.path)
        except ValueError:
            return TIRET + " URL illisible"
    cmd = spec.get("command")
    if cmd:
        return Path(str(cmd)).name
    return TIRET


def etat_federation() -> dict:
    etat_c, clients, raison_c = _clients()
    etat_s, d, raison_s = _lire_json(FEDERATION_CONFIG)
    serveurs = []
    if etat_s == "ok":
        srv = d.get("servers", d) if isinstance(d, dict) else {}
        for nom, spec in (srv or {}).items():
            if not isinstance(spec, dict):
                continue
            transport = spec.get("transport") or spec.get("type") or ("http" if spec.get("url") else
                                                                         "stdio" if spec.get("command") else "")
            serveurs.append({"nom": str(nom), "transport": str(transport or TIRET),
                             "cible": _cible_sans_secret(spec)})
    par_ring: dict = {}
    for c in clients:
        par_ring[c["ring"]] = par_ring.get(c["ring"], 0) + 1
    return {
        "clients": clients, "etat_clients": etat_c, "raison_clients": raison_c,
        "source_clients": _rel(REGISTRE_IDENTITES),
        "resume_clients": ("%d identités gouvernées · " % len(clients)
                           + " · ".join("ring %s : %d" % (k, v) for k, v in sorted(par_ring.items())))
        if clients else (TIRET + " " + (raison_c or "registre vide")),
        "serveurs": serveurs, "etat_serveurs": etat_s, "source_serveurs": _rel(FEDERATION_CONFIG),
        "resume_serveurs": ("%d serveurs MCP fédérés (config autoritaire, app/forge_mcp_federation.py:30)"
                            % len(serveurs)) if serveurs else
        (TIRET + " " + (raison_s or "aucun serveur fédéré déclaré")),
    }


# ------------------------------------------------------------------------------------------- souverainete
def _est_local(r: dict) -> bool:
    prov = str(r.get("provider") or "").lower()
    canal = str(r.get("channel") or "").lower()
    if any(x in prov for x in _MARQUEURS_LOCAUX):
        return True
    if "cloud" in canal or prov:
        return False
    return True


def _en_erreur(r: dict) -> bool:
    st = str(r.get("status") or "")
    return st.upper().startswith(("ERR", "SECURITY", "SECRET")) or "fail" in st.lower()


def _membrane() -> dict:
    lignes = []
    try:
        try:
            from nokido_agent.app import forge_sovereign_membrane as mb
        except Exception:  # noqa: BLE001
            from app import forge_sovereign_membrane as mb  # type: ignore
        lignes.append({"k": "domaines RAG publiables vers le cloud",
                       "v": ", ".join(sorted(mb.DOMAINES_PUBLICS))})
        lignes.append({"k": "agents sans filtre (liste blanche)", "v": ", ".join(sorted(mb._AGENTS_SANS_FILTRE))})
        lignes.append({"k": "préfixes exposés", "v": ", ".join(mb._PREFIXES_EXPOSES)})
    except Exception as exc:  # noqa: BLE001
        lignes.append({"k": "membrane", "v": "%s illisible (%s)" % (TIRET, type(exc).__name__)})
    try:
        try:
            from nokido_agent.app.forge_git_egress import sujets_prives
        except Exception:  # noqa: BLE001
            from app.forge_git_egress import sujets_prives  # type: ignore
        s = sujets_prives() or {}
        # COMPTES seulement : le contenu de la liste privee ne s'affiche jamais.
        lignes.append({"k": "sujets privés déclarés",
                       "v": "%d motifs · %d chemins" % (len(s.get("mots") or []), len(s.get("chemins") or []))})
    except Exception as exc:  # noqa: BLE001
        lignes.append({"k": "sujets privés déclarés", "v": "%s illisible (%s)" % (TIRET, type(exc).__name__)})
    _, clients, raison = _clients()
    exposes = [c["nom"] for c in clients if c["membrane"].startswith("exposé")]
    return {"lignes": lignes, "exposes": exposes or [TIRET + " " + (raison or "aucune identité exposée")]}


def etat_souverainete() -> dict:
    base = {"etat": "ok", "raison": "", "source": "forge_network_logger.net_history (mémoire puis logs/mcp_audit.log)",
            "n_appels": 0, "local_pct": None, "local_pct_txt": TIRET, "repartition": [], "providers": []}
    try:
        try:
            from nokido_agent.app.forge_network_logger import net_history
        except Exception:  # noqa: BLE001
            from app.forge_network_logger import net_history  # type: ignore
        rows = [r for r in (net_history(200) or []) if isinstance(r, dict)]
    except Exception as exc:  # noqa: BLE001
        base.update(etat="illisible", raison="journal réseau illisible (%s)" % type(exc).__name__)
        base["membrane"] = _membrane()
        return base
    base["n_appels"] = len(rows)
    if not rows:
        base.update(etat="vide", raison="journal réseau vide : aucune part mesurable")
    else:
        loc = sum(1 for r in rows if _est_local(r))
        base["local_pct"] = round(100 * loc / len(rows))
        base["local_pct_txt"] = "%d%%" % base["local_pct"]
        base["repartition"] = [
            {"k": "appels lus", "v": str(len(rows))},
            {"k": "locaux", "v": str(loc)},
            {"k": "cloud", "v": str(len(rows) - loc)},
            {"k": "en erreur", "v": str(sum(1 for r in rows if _en_erreur(r)))},
        ]
        agg: dict = {}
        for r in rows:
            nom = str(r.get("provider") or "").strip() or ("(hors LLM : %s)" % (r.get("channel") or "?"))
            a = agg.setdefault(nom, {"provider": nom, "n": 0, "err": 0, "lat": [], "local": _est_local(r)})
            a["n"] += 1
            a["err"] += 1 if _en_erreur(r) else 0
            if isinstance(r.get("latency_ms"), (int, float)):
                a["lat"].append(float(r["latency_ms"]))
        base["providers"] = [{
            "provider": a["provider"], "lieu": "local" if a["local"] else "cloud",
            "appels": str(a["n"]), "erreurs": str(a["err"]),
            "latence": ("%d ms" % round(sum(a["lat"]) / len(a["lat"]))) if a["lat"] else TIRET,
        } for a in sorted(agg.values(), key=lambda a: -a["n"])]
    base["membrane"] = _membrane()
    return base


# ------------------------------------------------------------------------------------------- routes
@router.get("/api/hub/persona/directives")
def api_persona_directives():
    return JSONResponse(etat_persona())


@router.get("/api/hub/cap")
def api_cap():
    return JSONResponse(etat_cap())


@router.get("/api/hub/federation/registre")
def api_federation_registre():
    return JSONResponse(etat_federation())


@router.get("/api/hub/souverainete")
def api_souverainete():
    return JSONResponse(etat_souverainete())

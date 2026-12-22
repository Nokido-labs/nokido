# -*- coding: utf-8 -*-
"""hub_onglets_vues.py — pages canoniques :7400 des onglets de :8766/forge/network (consigne lot M, 23/11).

Owner 23/11 ~22 h : « tous les onglets encore presents ici http://127.0.0.1:8766/forge/network ne sont pas
centralises sur 7400 ou ne fonctionnent pas bien ». Chaque onglet qui sert l'humain a ici sa page, dans le
menu commun (config/ui_navigation.json, rubrique « Hub MCP ») et dans le style du portail (htmx_layout ->
/static/nokido.css). Seul « Settings » (endpoint MCP, serveurs MCP, flags anti-injection) reste sur :8766.

AUCUNE COPIE DE DONNEES : chaque page lit, par un relais same-origin (la CSP de :7400 est `connect-src 'self'`
et reste inchangee), la route API EXISTANTE du hub qui alimentait l'onglet :

  page :7400            relais :7400                  route du hub :8766 (tools/nokido_hub.py)
  /forge/reseau         /api/onglets/reseau           GET /api/network/history  (network_history)
  /forge/flux           /api/onglets/reseau           idem (agrege par agent cote page, comme l'onglet Flux)
  /forge/journal        /api/onglets/reseau           idem (l'onglet Audit Log lisait deja cette route)
  /forge/organisme      /api/onglets/organisme        GET /api/network/organism + /api/network/mood
  /forge/doc-organes    /api/onglets/doc-organes      GET /api/organs (organs_ep)
  /forge/dialogue       POST /api/onglets/dialogue    outil MCP `ask` (wired_routes._call, identite WEBHUB)

L'onglet Dialogue LLM etait MORT sur :8766 : la page POSTait `ask` a /mcp sans porteur -> 401. Ici le relais
passe par le credential du portail (wired_routes._hub_token), derriere l'authentification de :7400.

Etat a trois valeurs, comme hub_vues : `ok`, `vide` (source lisible, rien a montrer), `illisible` (hub muet ou
reponse inexploitable) -- toujours avec une `raison`. Une valeur inconnue s'affiche « — », jamais 0.
Le relais repond 200 meme quand le hub est muet : l'echec est une DONNEE affichee, pas une erreur console.
"""
from __future__ import annotations

import html
from typing import Any

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

# erreur_publique au niveau module : 2 des 6 usages n'avaient pas d'import local -> NameError sur
# /forge/reseau quand le hub est muet (test_hub_muet_dit_tiret_et_raison rouge depuis f9ae832c8).
from app.web_hub import erreur_publique, url_http_sure
from app.web_hub.htmx_helpers import htmx_layout

HUB_BASE = "http://127.0.0.1:8766"
TIRET = "—"
FOURNISSEURS = ("groq", "mistral", "gemini", "ollama")

SOURCES = {
    "reseau": "tools/nokido_hub.py:3460 network_history (GET :8766/api/network/history)",
    "organisme": "tools/nokido_hub.py:6648 network_organism + :3441 network_mood (GET :8766/api/network/*)",
    "doc": "tools/nokido_hub.py:4398 organs_ep (GET :8766/api/organs, sandbox/workspace/organ_map_full.json)",
    "dialogue": "outil MCP ask via app/web_hub/wired_routes.py:200 _call (identite WEBHUB)",
}

router = APIRouter()


# ------------------------------------------------------------------------------------------- relais
async def _hub_get(chemin: str, timeout: float = 8.0) -> tuple[int, Any]:
    """GET sur une route API EXISTANTE du hub ; (statut, corps JSON). Leve si injoignable ou non JSON."""
    async with httpx.AsyncClient(timeout=timeout) as c:
        r = await c.get(HUB_BASE + chemin)
    return r.status_code, r.json()


async def _relais(chemin: str) -> tuple[str, Any, str]:
    """('ok'|'illisible', donnee, raison)."""
    try:
        statut, corps = await _hub_get(chemin)
    except Exception as exc:  # noqa: BLE001 - hub muet : etat affiche, pas avale
        return "illisible", None, "hub :8766 injoignable (%s : %s)" % (type(exc).__name__, erreur_publique(exc))
    return "ok", (statut, corps), ""


def _etat(etat: str, raison: str, source: str, **donnees: Any) -> JSONResponse:
    return JSONResponse({"etat": etat, "raison": raison, "source": source, **donnees})


@router.get("/api/onglets/reseau")
async def api_reseau(limit: int = 300):
    n = max(1, min(int(limit), 500))
    etat, d, raison = await _relais("/api/network/history?limit=%d" % n)
    if etat != "ok":
        return _etat(etat, raison, SOURCES["reseau"], events=[])
    statut, corps = d
    if statut != 200 or not isinstance(corps, list):
        motif = corps.get("error") if isinstance(corps, dict) else None
        return _etat("illisible", "journal reseau illisible (HTTP %s%s)" % (statut, " : " + str(motif)[:120]
                                                                           if motif else ""),
                     SOURCES["reseau"], events=[])
    events = [e for e in corps if isinstance(e, dict)]
    if not events:
        return _etat("vide", "journal reseau vide : aucun appel MCP observe", SOURCES["reseau"], events=[])
    return _etat("ok", "", SOURCES["reseau"], events=events)


@router.get("/api/onglets/organisme")
async def api_organisme():
    etat, d, raison = await _relais("/api/network/organism")
    humeur: dict = {}
    e_h, d_h, _ = await _relais("/api/network/mood")
    if e_h == "ok" and d_h[0] == 200 and isinstance(d_h[1], dict):
        humeur = d_h[1]
    if etat != "ok":
        return _etat(etat, raison, SOURCES["organisme"], organes=[], humeur=humeur)
    _, corps = d
    if not isinstance(corps, dict) or not corps.get("lisible"):
        motif = corps.get("motif") if isinstance(corps, dict) else None
        return _etat("illisible", "superviseur illisible : %s" % (motif or "reponse illisible"),
                     SOURCES["organisme"], organes=[], humeur=humeur)
    organes = [o for o in corps.get("organes") or [] if isinstance(o, dict)]
    if not organes:
        return _etat("vide", "superviseur lisible mais aucun organe declare", SOURCES["organisme"],
                     organes=[], humeur=humeur)
    return _etat("ok", "", SOURCES["organisme"], organes=organes, compte=corps.get("compte") or {},
                 alertes=corps.get("alertes") or 0, humeur=humeur)


@router.get("/api/onglets/doc-organes")
async def api_doc_organes():
    etat, d, raison = await _relais("/api/organs")
    if etat != "ok":
        return _etat(etat, raison, SOURCES["doc"], tally={})
    statut, corps = d
    if not isinstance(corps, dict) or not corps.get("ok"):
        motif = corps.get("error") if isinstance(corps, dict) else None
        return _etat("illisible", "census illisible (HTTP %s : %s)" % (statut, str(motif or "?")[:120]),
                     SOURCES["doc"], tally={})
    tally = corps.get("tally") or {}
    if not tally:
        return _etat("vide", "census lisible mais aucun module classe", SOURCES["doc"], tally={})
    prov = corps.get("provenance") if isinstance(corps.get("provenance"), dict) else {}
    return _etat("ok", "", SOURCES["doc"], tally=tally, total=corps.get("total"),
                 n_organs=corps.get("n_organs"), genere=prov.get("generated") or prov.get("date") or TIRET)


# ----------------------------------------------------------------------------- doc par organe (owner 08/12)
# « Doc par organe, vivante » : pour UN organe, ses modules (recensement), la premiere phrase de leur docstring
# (meme lecteur que la reference des modules : tools/forge_wiki_modules._lire), le service qui les lance et son
# statut DEMANDE au superviseur (forge_nervous_map._statuts_superviseur). Illisible est DIT, jamais tu.
_CACHE_DOC: dict = {}


import threading as _th  # noqa: E402

# Mesure 08/12 (Chrome) : a froid, resume + fraicheur lancaient CHACUN une passe sur ~2 600 modules (12 s) en
# parallele -> les deux depassaient le delai de 15 s de la page, lignes figees « en chargement ». Une passe
# partagee sous verrou, un prechauffage au demarrage, et une valeur perimee SERVIE pendant son recalcul en fond.
_VERROU_DOC = _th.RLock()
_EN_RECALCUL: set = set()


def _memo(cle: str, ttl: float, calcul):
    import time as _t  # noqa: PLC0415

    vu = _CACHE_DOC.get(cle)
    if vu and _t.time() - vu[0] < ttl:
        return vu[1]
    if vu:  # perime : on rend l'ancienne valeur, le recalcul part en fond (une seule fois par cle)
        if cle not in _EN_RECALCUL:
            _EN_RECALCUL.add(cle)

            def _fond():
                try:
                    with _VERROU_DOC:
                        _CACHE_DOC[cle] = (_t.time(), calcul())
                except Exception as e:  # noqa: BLE001 - echec de fond : l'ancienne valeur reste servie, et c'est DIT
                    __import__("logging").getLogger(__name__).warning(
                        "doc-organes : recalcul de fond %r echoue (%s: %s) -- valeur perimee servie", cle,
                        type(e).__name__, e)
                finally:
                    _EN_RECALCUL.discard(cle)

            _th.Thread(target=_fond, daemon=True, name="doc-organes-" + cle).start()
        return vu[1]
    with _VERROU_DOC:
        vu = _CACHE_DOC.get(cle)  # un autre appel a pu le calculer pendant l'attente du verrou
        if vu:
            return vu[1]
        valeur = calcul()
        _CACHE_DOC[cle] = (_t.time(), valeur)
        return valeur


def _collecte():
    from tools import forge_wiki_modules as W  # noqa: PLC0415

    return _memo("collecte", 600, W.collecter)


def _index_chemins() -> dict:
    """{nom_fichier.py: chemin} sur les zones de la reference des modules (premiere occurrence)."""
    from tools import forge_wiki_modules as W  # noqa: PLC0415

    idx: dict = {}
    for zone in W.ZONES:
        for p in sorted((W.ROOT / zone).glob("**/*.py")):
            if not W._est_jetable(p):
                idx.setdefault(p.name, p)
    return idx


def _services_par_module() -> dict:
    """{nom_fichier.py: (service, disabled)} d'apres les arguments `.py` de services.toml."""
    import tomllib  # noqa: PLC0415

    from tools import forge_wiki_modules as W  # noqa: PLC0415

    doc = tomllib.loads((W.ROOT / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8"))
    out: dict = {}
    for s in doc.get("service", []):
        if not isinstance(s, dict):
            continue
        for a in s.get("args") or []:
            if isinstance(a, str) and a.endswith(".py"):
                out.setdefault(a.replace("\\", "/").rsplit("/", 1)[-1], (s.get("name"), bool(s.get("disabled"))))
    return out


def _fraicheur_reference() -> dict:
    """Verdict FRAIS/PERIME/INCONNU de la reference des modules (meme regle que `forge_wiki_modules --check`)."""
    from tools import forge_wiki_modules as W  # noqa: PLC0415

    try:
        texte = W.OUT.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"verdict": "ABSENT", "page": str(W.OUT.name)}
    fiches = _collecte()
    verdict = W.etat_de_fraicheur(texte, W.sha_du_depot(), empreinte_actuelle=W.empreinte_du_corpus(fiches))
    import re as _re  # noqa: PLC0415

    m = _re.search(r"(20\d\d-\d\d-\d\d[T ][0-9:]{5})", texte)
    return {"verdict": verdict, "page": W.OUT.name, "generee": m.group(1) if m else None}


def doc_organe(nom: str, statuts=None) -> dict:
    """Doc VIVANTE d'un organe. `statuts` = {service: status} du superviseur, ou None si illisible."""
    from tools import forge_wiki_modules as W  # noqa: PLC0415

    carte = W.organes()
    if not carte:
        return {"etat": "illisible", "raison": "recensement illisible (%s)" % W.CARTE.name, "modules": []}
    mods = sorted(m for m, o in carte.items() if o == nom)
    if not mods:
        return {"etat": "vide", "raison": "aucun module rattache a l'organe %r" % nom, "modules": []}
    chemins = _memo("chemins", 300, _index_chemins)
    try:
        services = _memo("services", 300, _services_par_module)
    except Exception as e:  # noqa: BLE001 - dit plus bas : services illisibles
        services, err_svc = {}, "%s: %s" % (type(e).__name__, e)
    else:
        err_svc = None
    lignes = []
    for m in mods:
        p = chemins.get(m)
        ligne = {"module": m, "chemin": None, "doc": None, "loc": None, "service": None, "statut": None}
        if p is None:
            ligne["doc_etat"] = "ABSENT"
        else:
            try:
                f = W._lire(p)
                ligne.update(chemin=f["chemin"], doc=f["doc"] or None, loc=f["loc"],
                             doc_etat="PRESENTE" if f["doc"] else "SANS_DOCSTRING")
            except OSError as e:
                ligne["doc_etat"] = "ILLISIBLE (%s)" % type(e).__name__
        svc = services.get(m)
        if svc:
            ligne["service"] = svc[0]
            if svc[1]:
                ligne["statut"] = "coupe (disabled)"
            elif statuts is None:
                ligne["statut"] = "ILLISIBLE"
            else:
                ligne["statut"] = statuts.get(svc[0]) or "absent du superviseur"
        lignes.append(ligne)
    return {"etat": "ok", "organe": nom, "modules": lignes, "n": len(lignes),
            "sans_doc": sum(1 for x in lignes if x.get("doc_etat") != "PRESENTE"),
            "superviseur": "ok" if statuts is not None else "illisible",
            "services": "ok" if err_svc is None else "illisible (%s)" % err_svc}


@router.get("/api/onglets/doc-organes/organe")
def api_doc_organe(nom: str = ""):
    if not nom:
        return _etat("vide", "organe non precise (?nom=...)", SOURCES["doc"])
    try:
        from app import forge_nervous_map as N  # noqa: PLC0415

        statuts, _err = N._statuts_superviseur()
    except Exception:  # noqa: BLE001 - superviseur illisible : statuts None, dit par ligne
        statuts = None
    try:
        d = doc_organe(nom, statuts)
    except Exception as e:  # noqa: BLE001
        from app.web_hub import erreur_publique
        return _etat("illisible", erreur_publique(e, "doc de l'organe illisible"), SOURCES["doc"])
    etat = d.pop("etat")
    return _etat(etat, d.pop("raison", ""), SOURCES["doc"], **d)


@router.get("/api/onglets/doc-organes/fraicheur")
def api_doc_fraicheur():
    try:
        return _etat("ok", "", SOURCES["doc"], **_memo("fraicheur", 600, _fraicheur_reference))
    except Exception as e:  # noqa: BLE001
        from app.web_hub import erreur_publique
        return _etat("illisible", erreur_publique(e, "fraicheur illisible"), SOURCES["doc"])


# ----------------------------------------------------------------------------- exposition par perimetre RBAC (owner 08/12)
# « Rendre les ressources exposees selon leur perimetre RBAC, les actions possibles, l'exposition observable et
# controlable par MCP/ACP/A2A/M2M ». Sources d'autorite, jamais recopiees : forge_mcp_rbac._TOOL_REQUIRED_RING (outil ->
# ring requis ; ring INFERIEUR = plus de droits), forge_mcp_ressources (lister(ring), PROJECTIONS = abonnables par
# subscriptions/listen), forge_mcp_protocole.VERSIONS_SUPPORTEES ; A2A/ACP lus par AST (pas d'import de tools/ ici),
# M2M dans config/m2m_intents.json ; statut DEMANDE au superviseur. La derniere version PUBLIEE de chaque protocole
# n'est pas mesuree ici : INCONNU, jamais un « a jour » invente.
_PROTOCOLES = (
    # (protocole, source de la version, constante, services porteurs)
    ("MCP", "app/forge_mcp_protocole.py", "VERSIONS_SUPPORTEES", ("NokidoMCP",)),
    ("A2A", "tools/forge_a2a_server.py", "PROTOCOLE_SERVI", ("NokidoA2A",)),
    ("ACP", "tools/forge_acp_server.py", "PROTOCOL_VERSION", ("NokidoAcpWs", "NokidoAcpWorker")),
    ("M2M", "config/m2m_intents.json", "version", ("NokidoMCP",)),
)
# Les methodes d'un protocole vivent souvent hors du module qui porte sa version (MCP : le hub et les ressources).
_SOURCES_METHODES = {
    "MCP": ("app/forge_mcp_protocole.py", "app/forge_mcp_ressources.py", "tools/nokido_hub.py"),
    "A2A": ("tools/forge_a2a_server.py",),
    "ACP": ("tools/forge_acp_server.py", "tools/forge_acp_router.py"),
}
_HORS_METHODE = {"app", "tools", "docs", "config", "sandbox", "logs", "tests", "proxy_deno", "application", "text",
                 "image", "audio", "font", "video", "multipart", "http", "https", "nokido"}


def _constante(rel: str, nom: str):
    """Valeur litterale d'une constante de module (AST) ou d'une cle JSON ; None si absente ou non litterale."""
    import ast  # noqa: PLC0415
    import json  # noqa: PLC0415

    from tools import forge_wiki_modules as W  # noqa: PLC0415

    texte = (W.ROOT / rel).read_text(encoding="utf-8", errors="replace")
    if rel.endswith(".json"):
        return json.loads(texte).get(nom)
    for n in ast.parse(texte).body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == nom for t in n.targets):
            try:
                return ast.literal_eval(n.value)
            except ValueError:
                return None
    return None


def _methodes_citees(rel: str) -> list:
    import re  # noqa: PLC0415

    from tools import forge_wiki_modules as W  # noqa: PLC0415

    t = (W.ROOT / rel).read_text(encoding="utf-8", errors="replace")
    vus = set(re.findall(r"[\"']((?:initialize|authenticate|[a-z]+/[a-z][A-Za-z_]*))[\"']", t))
    # « tools/... » est aussi un dossier du depot : seules les methodes MCP tools/list et tools/call sont retenues.
    return sorted(m for m in vus if m in ("tools/list", "tools/call") or m.split("/")[0] not in _HORS_METHODE)


_RE_PRE = r"(?i)(alpha|beta|rc|pre|preview|draft)"


def _tuple_version(v: str):
    """« schema-v2.0.0-beta.5 » -> (2, 0, 0) ; « 2026-07-28-RC » -> (2026, 7, 28) ; illisible -> None."""
    import re  # noqa: PLC0415

    m = re.search(r"(\d+(?:[.\-]\d+)*)", str(v or ""))
    return tuple(int(x) for x in re.split(r"[.\-]", m.group(1))) if m else None


def verdict_version(servies, publiee) -> str:
    """Version SERVIE (la plus recente acceptee) face a la derniere PUBLIEE (atom des releases).

    INCONNU si l'une est illisible ; une pre-version plus recente = BETA_DISPONIBLE, une stable plus recente =
    EN_RETARD, sinon ALIGNE. La comparaison se fait sur autant de composantes que la version servie en porte
    (« 1 » servi face a « v1.23.1 » publiee = meme majeure = ALIGNE).
    """
    import re  # noqa: PLC0415

    if not servies or not publiee:
        return "INCONNU"
    s = max((t for t in (_tuple_version(x) for x in servies) if t), default=None)
    p = _tuple_version(publiee)
    if s is None or p is None:
        return "INCONNU"
    def _pad(t):
        return t[:len(s)] + (0,) * (len(s) - len(t))

    if _pad(p) <= s:
        return "ALIGNE"
    if not re.search(_RE_PRE, str(publiee)):
        return "EN_RETARD"
    # Pre-version plus recente. Une rc X.Y.Z avec Y ou Z > 0 suppose la stable X.0 publiee (mesure 08/12 : A2A
    # v1.1.0-rc en tete du flux alors que v1.0.1 est stable) : si cette stable depasse deja la version servie,
    # c'est un RETARD, pas une simple beta disponible.
    stable_impliquee = len(p) > 1 and any(x > 0 for x in p[1:3])
    if stable_impliquee and _pad((p[0],)) > s:
        return "EN_RETARD"
    return "BETA_DISPONIBLE"


def _publiees() -> dict:
    """Etat de la veille de versions (tools/forge_cli_version_watch.py -> sandbox/cli_versions.json)."""
    import json  # noqa: PLC0415

    from tools import forge_wiki_modules as W  # noqa: PLC0415

    return json.loads((W.ROOT / "sandbox" / "cli_versions.json").read_text(encoding="utf-8"))


def exposition(ring, statuts=None) -> dict:
    """Ce que voit et peut faire un appelant de ring `ring` ; `statuts` = {service: status} ou None (illisible)."""
    try:
        ring = int(ring)
    except (TypeError, ValueError):
        return {"etat": "vide", "raison": "ring illisible : perimetre inconnu, rien n'est expose (UNKNOWN != OUI)"}
    from app import forge_mcp_protocole as P  # noqa: PLC0415
    from app import forge_mcp_rbac as B  # noqa: PLC0415
    from app import forge_mcp_ressources as M  # noqa: PLC0415

    outils = [{"outil": t, "ring_requis": int(r)} for t, r in sorted(B._TOOL_REQUIRED_RING.items())]
    permis = [o for o in outils if ring <= o["ring_requis"]]
    abonnables = getattr(M, "PROJECTIONS", None)
    ressources = []
    for x in M.lister(ring)["resources"]:
        e = M.CATALOGUE.get(x["uri"], {})
        ressources.append({**x, "ring_max": e.get("ring_max"), "ttl_ms": getattr(M, "TTL_LECTURE_MS", None),
                           "abonnable": "INCONNU" if abonnables is None else (x["uri"] in abonnables)})
    try:
        publiees = _memo("publiees", 300, _publiees)
    except (OSError, ValueError) as e:
        publiees, err_pub = None, "%s: %s" % (type(e).__name__, e)
    else:
        err_pub = None
    protocoles = []
    for nom, src, cst, services in _PROTOCOLES:
        ligne = {"protocole": nom, "source": src, "services": list(services), "derniere_publiee": "INCONNU",
                 "verdict": "INCONNU"}
        if nom == "M2M":
            ligne.update(derniere_publiee="SANS_OBJET", verdict="INTERNE (protocole propre a Nokido)")
        elif publiees is None:
            ligne["mesure"] = "veille de versions illisible (%s)" % err_pub
        else:
            e = publiees.get("proto_" + nom.lower()) or {}
            flux = e.get("flux_natif") or {}
            if e.get("derniere_version"):
                # Audit CF19C F-bdf1c8d938 : seul un lien http(s) devient href, le reste s'affiche en texte.
                ligne.update(derniere_publiee=e["derniere_version"], url_publiee=url_http_sure(flux.get("url")),
                             mesure="flux %s" % (flux.get("statut") or "?"))
            else:
                ligne["mesure"] = "jamais mesure (tools/forge_cli_version_watch.py n'a pas encore lu ce flux)"
        try:
            v = P.VERSIONS_SUPPORTEES if nom == "MCP" else _constante(src, cst)
            ligne["versions"] = list(v) if isinstance(v, (list, tuple)) else ([str(v)] if v is not None else [])
            ligne["version"] = ligne["versions"][0] if ligne["versions"] else None
            ligne["methodes"] = sorted({m for f in _SOURCES_METHODES.get(nom, (src,)) if not f.endswith(".json")
                                        for m in _methodes_citees(f)})
        except (OSError, SyntaxError, ValueError) as e:
            ligne.update(version=None, versions=[], methodes=[], illisible="%s: %s" % (type(e).__name__, e))
        try:
            svc = _memo("services", 300, _services_par_module)
            coupes = {s for s, d in svc.values() if d}
        except Exception:  # noqa: BLE001 - services.toml illisible : on ne sait pas, on le dit
            coupes = None
        etats = []
        for s in services:
            if coupes is not None and s in coupes:
                etats.append("coupe (disabled)")
            elif statuts is None:
                etats.append("ILLISIBLE")
            else:
                etats.append(statuts.get(s) or "absent du superviseur")
        if ligne["derniere_publiee"] not in ("INCONNU", "SANS_OBJET"):
            ligne["verdict"] = verdict_version(ligne.get("versions"), ligne["derniere_publiee"])
        ligne["statut"] = etats[0] if etats else None
        ligne["statuts"] = dict(zip(services, etats))
        protocoles.append(ligne)
    return {"etat": "ok", "ring": ring, "rbac_mode": "enforce" if getattr(B, "_ENFORCE", True) else "warn",
            "n_outils": len(outils), "outils_permis": permis, "ressources": ressources, "protocoles": protocoles,
            "rattachement_outil_module": "NON_RATTACHE (le registre RBAC ne porte pas le module qui sert l'outil)",
            "superviseur": "ok" if statuts is not None else "illisible"}


@router.get("/api/onglets/doc-organes/exposition")
def api_doc_exposition(ring: str = "1"):
    try:
        from app import forge_nervous_map as N  # noqa: PLC0415

        statuts, _err = N._statuts_superviseur()
    except Exception:  # noqa: BLE001
        statuts = None
    try:
        d = exposition(ring, statuts)
    except Exception as e:  # noqa: BLE001
        from app.web_hub import erreur_publique
        return _etat("illisible", erreur_publique(e, "exposition illisible"), SOURCES["doc"])
    etat = d.pop("etat")
    return _etat(etat, d.pop("raison", ""), SOURCES["doc"], **d)


# ----------------------------------------------------------------------------- une ligne DOCUMENTEE par organe (owner 08/12)
# « il manque encore la doc pour chaque ligne » : aucune description d'organe n'existe en dur, et on n'en invente pas.
# Ce qui fait autorite : les criteres de rattachement du recensement (tools/forge_module_census.ORGANS, lus par AST),
# la premiere phrase des docstrings (meme lecteur que la reference des modules) et le statut des services porteurs.
def _fiches_par_nom() -> dict:
    from pathlib import Path as _P  # noqa: PLC0415

    from tools import forge_wiki_modules as W  # noqa: PLC0415

    out: dict = {}
    for f in _collecte():
        out.setdefault(_P(f["chemin"]).name, f)
    return out


def _rechauffer() -> None:
    try:
        _memo("fiches", 600, _fiches_par_nom)
        _memo("fraicheur", 600, _fraicheur_reference)
    except Exception as e:  # noqa: BLE001 - prechauffage opportuniste : la route recalcule et dit l'erreur
        __import__("logging").getLogger(__name__).warning(
            "doc-organes : prechauffage echoue (%s: %s) -- la premiere page calculera", type(e).__name__, e)


if "pytest" not in __import__("sys").modules:
    _th.Thread(target=_rechauffer, daemon=True, name="doc-organes-prechauffage").start()


def resume_organes(statuts=None) -> dict:
    from pathlib import Path as _P  # noqa: PLC0415

    from tools import forge_wiki_modules as W  # noqa: PLC0415

    carte = W.organes()
    if not carte:
        return {"etat": "illisible", "raison": "recensement illisible (%s)" % W.CARTE.name}
    fiches = _memo("fiches", 600, _fiches_par_nom)
    try:
        criteres = dict(_constante("tools/forge_module_census.py", "ORGANS") or [])
    except (OSError, SyntaxError, ValueError, TypeError):
        criteres = {}
    try:
        services = _memo("services", 300, _services_par_module)
    except Exception:  # noqa: BLE001 - services.toml illisible : compte « inconnu », dit
        services = None
    par: dict = {}
    for m, o in carte.items():
        par.setdefault(o, []).append(m)
    lignes = []
    for o, mods in sorted(par.items(), key=lambda kv: -len(kv[1])):
        fs = [fiches.get(m) for m in mods]
        doc = [f for f in fs if f and f.get("doc")]
        compte = {"running": 0, "sleeping": 0, "coupe": 0, "inconnu": 0}
        for m in mods:
            s = (services or {}).get(m)
            if not s:
                continue
            if s[1]:
                compte["coupe"] += 1
            elif statuts is None:
                compte["inconnu"] += 1
            else:
                st = statuts.get(s[0])
                compte[st if st in ("running", "sleeping") else "inconnu"] += 1
        lignes.append({
            "organe": o, "n": len(mods), "documentes": len(doc), "absents": sum(1 for f in fs if f is None),
            "criteres": list(criteres.get(o) or []),
            "representatifs": [{"module": _P(f["chemin"]).name, "doc": f["doc"], "loc": f.get("loc")}
                               for f in sorted(doc, key=lambda f: -(f.get("loc") or 0))[:3]],
            "services": compte if services is not None else None,
        })
    return {"etat": "ok", "organes": lignes, "superviseur": "ok" if statuts is not None else "illisible",
            "criteres": "ok" if criteres else "illisibles (tools/forge_module_census.ORGANS)"}


@router.get("/api/onglets/doc-organes/resume")
def api_doc_resume():
    try:
        from app import forge_nervous_map as N  # noqa: PLC0415

        statuts, _err = N._statuts_superviseur()
    except Exception:  # noqa: BLE001
        statuts = None
    try:
        d = resume_organes(statuts)
    except Exception as e:  # noqa: BLE001
        from app.web_hub import erreur_publique
        return _etat("illisible", erreur_publique(e, "resume illisible"), SOURCES["doc"])
    etat = d.pop("etat")
    return _etat(etat, d.pop("raison", ""), SOURCES["doc"], **d)


async def _hub_ask(fournisseur: str, message: str) -> Any:
    from app.web_hub import wired_routes

    return wired_routes._content(await wired_routes._call(
        "ask", {"provider": fournisseur, "message": message, "max_tokens": 500}, timeout=60.0))


@router.post("/api/onglets/dialogue")
async def api_dialogue(request: Request):
    try:
        corps = await request.json()
    except Exception:  # noqa: BLE001
        corps = {}
    fournisseur = str((corps or {}).get("provider") or "").lower()
    message = str((corps or {}).get("message") or "").strip()[:4000]
    if fournisseur not in FOURNISSEURS or not message:
        return _etat("illisible", "fournisseur (%s) et message requis" % ", ".join(FOURNISSEURS),
                     SOURCES["dialogue"])
    try:
        r = await _hub_ask(fournisseur, message)
    except Exception as exc:  # noqa: BLE001
        return _etat("illisible", "hub :8766 injoignable (%s : %s)" % (type(exc).__name__, erreur_publique(exc)),
                     SOURCES["dialogue"])
    if isinstance(r, dict) and (r.get("text") or r.get("response")):
        return _etat("ok", "", SOURCES["dialogue"], text=str(r.get("text") or r.get("response")),
                     model=r.get("model"), tokens_in=r.get("prompt_tokens"), tokens_out=r.get("completion_tokens"),
                     latency_ms=r.get("latency_ms"))
    motif = r.get("error") if isinstance(r, dict) else r
    return _etat("illisible", "reponse sans texte : %s" % str(motif or "vide")[:200], SOURCES["dialogue"])


# ------------------------------------------------------------------------------------------- pages
_JS_COMMUN = r"""
const escH=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const zone=()=>document.querySelector('[data-testid="onglet-donnees"]');
function rendreEtat(d,html){const z=zone();z.dataset.etat=d.etat;
  z.innerHTML=d.etat==='ok'?html:'<div class="nk-alert nk-alert--'+(d.etat==='vide'?'info':'warning')+'">— '+escH(d.raison||'raison inconnue')+'</div>';
  const s=document.getElementById('onglet-maj');if(s)s.textContent='lu à '+new Date().toLocaleTimeString('fr-FR');}
async function lire(url){try{const r=await fetch(url,{signal:AbortSignal.timeout(15000)});return await r.json();}
  catch(e){return {etat:'illisible',raison:'portail :7400 : '+(e.message||e)};}}
"""


def _page(titre: str, sous_titre: str, source: str, barre: str, script: str) -> str:
    corps = f"""<header class="nk-console-head">
  <div class="nk-console-title"><strong>{html.escape(titre)}</strong><span>{html.escape(sous_titre)}</span></div>
  <div class="nk-hmetrics"><span class="nk-muted" id="onglet-maj" style="font-size:12px">lecture…</span></div>
</header>
<main class="nk-console-main"><div class="nk-wrap">
<div class="nk-muted mono" style="font-size:11px;margin-bottom:8px" data-testid="onglet-source">source : {html.escape(source)}</div>
{barre}
<div data-testid="onglet-donnees" style="min-width:0;overflow-wrap:anywhere"><div class="nk-muted">lecture…</div></div>
</div></main>
<script>{_JS_COMMUN}{script}</script>"""
    return htmx_layout(titre + " · Nokido", corps)


_CELLULE = "padding:4px 8px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top"

_JS_RESEAU = r"""
let EV=[];
function rendre(d){const q=(document.getElementById('filtre').value||'').toLowerCase();
  const ev=(d.events||[]).slice().reverse().filter(e=>!q||JSON.stringify(e).toLowerCase().includes(q)).slice(0,500);
  const c='%CELL%';
  rendreEtat(d,'<div class="nk-muted" style="margin-bottom:6px">'+ev.length+' / '+(d.events||[]).length+' événements</div>'+
   '<table style="width:100%;border-collapse:collapse;font-size:12px;table-layout:fixed"><thead><tr>'+
   ['Heure','Dir','Agent','Outil','Canal','Ring','Latence','Statut'].map(h=>'<th style="'+c+'">'+h+'</th>').join('')+'</tr></thead><tbody>'+
   ev.map(e=>'<tr><td style="'+c+'">'+escH(String(e.ts||'').slice(11,19)||'—')+'</td><td style="'+c+'">'+escH(e.direction||'—')+
     '</td><td style="'+c+'" title="'+escH(e.agent)+'">'+escH(e.agent_label||e.agent||'—')+'</td><td style="'+c+'">'+escH(e.tool||e.method||'—')+
     '</td><td style="'+c+'">'+escH(e.channel||'—')+'</td><td style="'+c+'">'+(e.ring==null?'—':'R'+escH(e.ring))+
     '</td><td style="'+c+'">'+(e.latency_ms?Math.round(e.latency_ms)+' ms':'—')+'</td><td style="'+c+';color:'+(e.status==='ERR'?'var(--err)':'var(--ok)')+'">'+escH(e.status||'—')+'</td></tr>').join('')+
   '</tbody></table>');}
async function charger(){const d=await lire('/api/onglets/reseau?limit=300');window._d=d;rendre(d);}
document.getElementById('filtre').addEventListener('input',()=>{if(window._d)rendre(window._d);});
charger();setInterval(()=>{if(document.visibilityState==='visible')charger();},5000);
""".replace("%CELL%", _CELLULE)

_JS_FLUX = r"""
async function charger(){const d=await lire('/api/onglets/reseau?limit=500');
  const ag={};(d.events||[]).forEach(e=>{if(!e.agent)return;const a=ag[e.agent]||(ag[e.agent]={nom:e.agent_label||e.agent,n:0,err:0,lat:[]});
    a.n++;if(e.status==='ERR')a.err++;if(e.latency_ms)a.lat.push(e.latency_ms);});
  const l=Object.values(ag).sort((a,b)=>b.n-a.n);const max=Math.max(1,...l.map(a=>a.n));
  if(d.etat==='ok'&&!l.length){d={etat:'vide',raison:'aucun événement ne nomme d\'agent'};}
  rendreEtat(d,'<div class="nk-muted" style="margin-bottom:6px">Flux agent → hub · largeur = volume, couleur = latence moyenne</div>'+
    l.map(a=>{const m=a.lat.length?a.lat.reduce((x,y)=>x+y)/a.lat.length:null;
      const col=m==null?'var(--text-dim)':m>3000?'var(--err)':m>1000?'var(--warn)':'var(--ok)';
      return '<div style="display:flex;gap:8px;align-items:center;margin:4px 0;min-width:0"><span style="width:220px;flex:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'+escH(a.nom)+
        '</span><span style="flex:1;min-width:0"><span style="display:block;height:10px;border-radius:4px;background:'+col+';width:'+Math.max(2,Math.round(100*a.n/max))+'%"></span></span>'+
        '<span style="width:260px;flex:none" class="mono">'+a.n+' appels · '+a.err+' err · '+(m==null?'—':Math.round(m)+' ms')+'</span></div>';}).join(''));}
charger();setInterval(()=>{if(document.visibilityState==='visible')charger();},5000);
"""

_JS_JOURNAL = r"""
function rendre(d){const q=(document.getElementById('filtre').value||'').toLowerCase();
  const l=(d.events||[]).map(e=>e.raw||[e.ts,(e.channel||'')+':'+(e.tool||''),e.status].join(' | ')).filter(x=>!q||x.toLowerCase().includes(q));
  rendreEtat(d,'<div class="nk-muted" style="margin-bottom:6px">'+l.length+' lignes</div><pre class="mono" style="white-space:pre-wrap;font-size:11px;margin:0">'+
    l.map(x=>'<span style="color:'+(x.includes('ERR')?'var(--err)':/WARN|BLOCK|SECRET/.test(x)?'var(--warn)':'inherit')+'">'+escH(x)+'</span>').join('\n')+'</pre>');}
async function charger(){window._d=await lire('/api/onglets/reseau?limit=200');rendre(window._d);}
document.getElementById('filtre').addEventListener('input',()=>{if(window._d)rendre(window._d);});
charger();
"""

_JS_ORGANISME = r"""
const COLS={running:'var(--ok)',sleeping:'#60a5fa',stopped:'var(--err)',degraded:'var(--warn)',quarantine:'var(--err)',starting:'var(--warn)',restarting:'var(--warn)',disabled:'var(--text-dim)'};
function pct(v){return typeof v==='number'?Math.round(v*100)+'%':'—';}
async function charger(){const d=await lire('/api/onglets/organisme');const h=d.humeur||{};
  const kpi=(v,l)=>'<div class="nk-kpi"><div class="nk-kpi__val">'+escH(v)+'</div><div class="nk-kpi__lbl">'+l+'</div></div>';
  const hum='<div class="nk-kpi-grid" style="margin-bottom:10px">'+kpi(pct(h.e),'Énergie')+kpi(pct(h.c),'Curiosité')+
    kpi(typeof h.f==='number'?h.f.toFixed(1)+' h':'—','Fatigue')+kpi(pct(h.ia),'Alerte immunitaire')+'</div>';
  const org=(d.organes||[]).slice().sort((a,b)=>(!!b.alerte-!!a.alerte)||(b.essentiel-a.essentiel)||String(a.nom).localeCompare(b.nom));
  const c=d.compte||{};
  rendreEtat(d,hum+'<div class="nk-muted" style="margin-bottom:6px">'+org.length+' organes · '+Object.entries(c).map(([k,n])=>escH(k)+' '+n).join(' · ')+(d.alertes?' · '+d.alertes+' alerte(s)':'')+'</div>'+
    '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:6px">'+
    org.map(o=>'<div style="min-width:0;border:1px solid var(--border);border-left:3px solid '+(COLS[o.etat]||'var(--text-dim)')+';border-radius:4px;padding:4px 8px" title="'+escH(o.intention||'intention non déclarée')+'">'+
      '<b>'+escH(o.nom)+'</b>'+(o.essentiel?' ★':'')+' <span style="color:'+(COLS[o.etat]||'var(--text-dim)')+'">'+escH(o.etat)+'</span>'+(o.redemarrages?' ↻'+o.redemarrages:'')+
      '<div class="nk-muted" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'+escH(o.alerte?'⚠ '+o.alerte:(o.intention||'—'))+'</div></div>').join('')+'</div>');
  if(d.etat!=='ok'){zone().insertAdjacentHTML('afterbegin',hum);}}
charger();setInterval(()=>{if(document.visibilityState==='visible')charger();},15000);
"""

_JS_DOC = r"""
function rendre(d){const q=(document.getElementById('filtre').value||'').toLowerCase();
  const t=Object.entries(d.tally||{}).sort((a,b)=>b[1]-a[1]).filter(([o])=>!q||o.toLowerCase().includes(q));
  const c='%CELL%';
  rendreEtat(d,'<div class="nk-muted" style="margin-bottom:6px">Census réel · '+escH(d.total??'—')+' modules · '+escH(d.n_organs??'—')+' organes · généré '+escH(d.genere||'—')+(window._f?' · '+escH(window._f):'')+'</div>'+
    '<table style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr><th style="'+c+'">Organe</th><th style="'+c+'">Modules</th></tr></thead><tbody>'+
    t.map(([o,n])=>{const R=(window._res||{})[o];const S=R&&R.services;return '<tr data-organe="'+escH(o)+'" style="cursor:pointer;vertical-align:top" title="ouvrir la documentation de cet organe"><td style="'+c+'"><b>'+escH(o)+'</b>'+
      (R?'<div class="nk-muted" style="font-size:11px;margin:2px 0">rattachés par : '+escH(R.criteres.slice(0,10).join(', ')||'carte du recensement')+'</div>'+
        R.representatifs.map(x=>'<div style="font-size:11px"><span class="mono">'+escH(x.module)+'</span> — '+escH(x.doc)+'</div>').join(''):'<div class="nk-muted" style="font-size:11px">'+(window._res?'documentation ILLISIBLE (voir la ligne de résumé)':'documentation en chargement…')+'</div>')+
      '</td><td style="'+c+'" class="mono">'+escH(n)+(R?'<div class="nk-muted" style="font-size:11px">'+escH(R.documentes)+'/'+escH(R.n)+' documentés'+
        (S?'<br><span style="color:var(--ok)">'+escH(S.running)+' en marche</span> · <span style="color:var(--warn)">'+escH(S.sleeping)+' endormis</span> · '+escH(S.coupe)+' coupés'+(S.inconnu?' · '+escH(S.inconnu)+' inconnus':''):'<br>services illisibles')+'</div>':'')+'</td></tr>';}).join('')+'</tbody></table>'+
    '<div id="doc-organe" data-testid="doc-organe"><div class="nk-muted" style="margin-top:8px">Cliquer un organe : la documentation de tous ses modules s’ouvre sous sa ligne (re-cliquer pour la refermer).</div></div>'+
    '<div id="doc-expo" data-testid="doc-exposition"></div>');
  if(window._o)ouvrir(window._o);expo(window._r||1);}
async function charger(){window._d=await lire('/api/onglets/doc-organes');rendre(window._d);fraicheur();resume();}
async function resume(){const r=await lire('/api/onglets/doc-organes/resume');
  if(r.etat==='ok'){window._res=Object.fromEntries(r.organes.map(x=>[x.organe,x]));}
  else if((window._essaisR=(window._essaisR||0)+1)<4){setTimeout(resume,4000);return;}
  else{window._res={};window._f=(window._f?window._f+' · ':'')+'résumé des organes '+r.etat+' — '+(r.raison||'');}
  if(window._d)rendre(window._d);}
function placer(o){const tr=[...document.querySelectorAll('tr[data-organe]')].find(t=>t.dataset.organe===o);
  let d=document.getElementById('doc-organe-tr');if(d)d.remove();if(!tr)return null;
  d=document.createElement('tr');d.id='doc-organe-tr';d.innerHTML='<td colspan="2" style="padding:4px 8px 12px"><div id="doc-organe-in"></div></td>';tr.after(d);return document.getElementById('doc-organe-in');}
document.getElementById('filtre').addEventListener('input',()=>{if(window._d)rendre(window._d);});
charger();
// Doc par organe (owner 08/12) : clic sur un organe -> ses modules, leur docstring, leur service et son statut.
async function fraicheur(){const f=await lire('/api/onglets/doc-organes/fraicheur');
  if(f.etat!=='ok'&&(window._essaisF=(window._essaisF||0)+1)<4){setTimeout(fraicheur,4000);return;}
  window._f='référence des modules : '+(f.etat==='ok'?(f.verdict+(f.generee?' (générée '+f.generee+')':'')):('illisible — '+(f.raison||'?')));
  if(window._d)rendre(window._d);}
const COUL={running:'var(--ok)',sleeping:'var(--warn)'};
async function ouvrir(o){window._o=o;const d=await lire('/api/onglets/doc-organes/organe?nom='+encodeURIComponent(o));
  const c='%CELL%';const z=placer(o)||document.getElementById('doc-organe');if(!z)return;
  if(d.etat!=='ok'){z.innerHTML='<div class="nk-muted">'+escH(o)+' : '+escH(d.etat)+' — '+escH(d.raison||'')+'</div>';return;}
  const q=(document.getElementById('filtre').value||'').toLowerCase();
  const l=(d.modules||[]).filter(m=>!q||o.toLowerCase().includes(q)||JSON.stringify(m).toLowerCase().includes(q));
  z.innerHTML='<h3 style="margin:12px 0 4px">'+escH(o)+'</h3><div class="nk-muted" style="margin-bottom:6px">'+escH(d.n)+' modules · '+escH(d.sans_doc)+' sans docstring · superviseur '+escH(d.superviseur)+'</div>'+
    '<table data-testid="doc-organe-modules" style="width:100%;border-collapse:collapse;font-size:12px;table-layout:fixed"><thead><tr><th style="'+c+';width:24%">Module</th><th style="'+c+'">Documentation</th><th style="'+c+';width:22%">Service · statut</th></tr></thead><tbody>'+
    l.map(m=>'<tr><td style="'+c+'" class="mono" title="'+escH(m.chemin||'')+'">'+escH(m.module)+'</td><td style="'+c+'">'+(m.doc?escH(m.doc):'<span class="nk-muted">'+escH(m.doc_etat||'—')+'</span>')+
      '</td><td style="'+c+'">'+(m.service?escH(m.service)+' · <span style="color:'+(COUL[m.statut]||'var(--muted)')+'">'+escH(m.statut||'—')+'</span>':'<span class="nk-muted">—</span>')+'</td></tr>').join('')+'</tbody></table>';}
document.addEventListener('click',e=>{const t=e.target.closest('tr[data-organe]');if(!t)return;
  const ouvert=document.getElementById('doc-organe-tr');
  if(ouvert&&window._o===t.dataset.organe){ouvert.remove();window._o=null;}else ouvrir(t.dataset.organe);});
// Exposition par périmètre RBAC (owner 08/12) : vue « en tant que ring N » (ring inférieur = plus de droits).
async function expo(r){window._r=r;const d=await lire('/api/onglets/doc-organes/exposition?ring='+encodeURIComponent(r));
  const c='%CELL%';const z=document.getElementById('doc-expo');if(!z)return;
  const sel='<select id="expo-ring" data-testid="expo-ring" style="background:var(--panel,#1b1b1f);color:inherit;border:1px solid var(--line,#444);border-radius:4px;padding:1px 6px">'+[1,2,3,4].map(i=>'<option value="'+i+'"'+(String(i)===String(r)?' selected':'')+'>ring '+i+'</option>').join('')+'</select>';
  let h='<h3 style="margin:16px 0 4px">Exposition — vue en tant que '+sel+'</h3>';
  if(d.etat!=='ok'){z.innerHTML=h+'<div class="nk-muted">'+escH(d.etat)+' — '+escH(d.raison||'')+'</div>';return;}
  const q=(document.getElementById('filtre').value||'').toLowerCase();
  h+='<div class="nk-muted" style="margin-bottom:6px">RBAC '+escH(d.rbac_mode)+' · '+escH(d.outils_permis.length)+' / '+escH(d.n_outils)+' actions MCP permises · superviseur '+escH(d.superviseur)+' · outil→module : '+escH(d.rattachement_outil_module)+'</div>';
  h+='<table data-testid="expo-protocoles" style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr><th style="'+c+'">Protocole</th><th style="'+c+'">Version servie</th><th style="'+c+'">Versions acceptées</th><th style="'+c+'">Dernière publiée</th><th style="'+c+'">Service · statut</th><th style="'+c+'">Méthodes (observables / contrôlables)</th></tr></thead><tbody>'+
    d.protocoles.map(p=>'<tr><td style="'+c+'"><b>'+escH(p.protocole)+'</b></td><td style="'+c+'" class="mono">'+escH(p.version??(p.illisible?'ILLISIBLE':'—'))+'</td><td style="'+c+'" class="mono">'+escH((p.versions||[]).join(', '))+'</td><td style="'+c+'">'+(p.url_publiee?'<a href="'+escH(p.url_publiee)+'" target="_blank" rel="noopener">'+escH(p.derniere_publiee)+'</a>':'<span class="nk-muted">'+escH(p.derniere_publiee)+'</span>')+'<br><b style="color:'+({ALIGNE:'var(--ok)',BETA_DISPONIBLE:'var(--warn)',EN_RETARD:'var(--err,#e55)'}[p.verdict]||'var(--muted)')+'">'+escH(p.verdict)+'</b>'+(p.mesure?' <span class="nk-muted" title="'+escH(p.mesure)+'">ⓘ</span>':'')+'</td><td style="'+c+'">'+
      Object.entries(p.statuts||{}).map(([s,v])=>escH(s)+' · <span style="color:'+(COUL[v]||'var(--muted)')+'">'+escH(v)+'</span>').join('<br>')+'</td><td style="'+c+'" class="mono">'+escH((p.methodes||[]).join(' '))+'</td></tr>').join('')+'</tbody></table>';
  h+='<h4 style="margin:12px 0 4px">Ressources MCP lisibles à ce ring ('+escH(d.ressources.length)+')</h4>'+(d.ressources.length?'<table data-testid="expo-ressources" style="width:100%;border-collapse:collapse;font-size:12px"><thead><tr><th style="'+c+'">URI</th><th style="'+c+'">Titre</th><th style="'+c+'">Ring max</th><th style="'+c+'">Abonnable (subscriptions/listen)</th><th style="'+c+'">TTL lecture</th></tr></thead><tbody>'+
    d.ressources.map(x=>'<tr><td style="'+c+'" class="mono">'+escH(x.uri)+'</td><td style="'+c+'">'+escH(x.title||x.name)+'</td><td style="'+c+'">'+escH(x.ring_max)+'</td><td style="'+c+'">'+escH(x.abonnable===true?'oui':x.abonnable===false?'non':x.abonnable)+'</td><td style="'+c+'">'+escH(x.ttl_ms!=null?x.ttl_ms+' ms':'—')+'</td></tr>').join('')+'</tbody></table>':'<div class="nk-muted">aucune ressource à ce périmètre</div>');
  const outs=d.outils_permis.filter(o=>!q||o.outil.toLowerCase().includes(q));
  h+='<h4 style="margin:12px 0 4px">Actions MCP permises ('+escH(outs.length)+')</h4><div data-testid="expo-outils" style="display:flex;flex-wrap:wrap;gap:4px">'+
    outs.map(o=>'<span class="mono" style="border:1px solid var(--line,#444);border-radius:4px;padding:1px 6px;font-size:11px" title="ring requis '+escH(o.ring_requis)+'">'+escH(o.outil)+' <span class="nk-muted">≤'+escH(o.ring_requis)+'</span></span>').join('')+'</div>';
  z.innerHTML=h;document.getElementById('expo-ring').addEventListener('change',e=>expo(e.target.value));}
""".replace("%CELL%", _CELLULE)

_JS_DIALOGUE = r"""
const BULLES=[];
function dessiner(d){rendreEtat(d,BULLES.map(b=>'<div style="border:1px solid var(--border);border-radius:6px;padding:6px 10px;margin:6px 0;min-width:0">'+
  '<div class="nk-muted" style="font-size:11px">'+escH(b.qui)+' · '+escH(b.h)+(b.meta?' · '+escH(b.meta):'')+'</div><div style="white-space:pre-wrap">'+escH(b.txt)+'</div></div>').join(''));}
async function envoyer(){const m=document.getElementById('msg');const txt=(m.value||'').trim();if(!txt)return;m.value='';
  const prov=document.getElementById('prov').value;const h=()=>new Date().toLocaleTimeString('fr-FR');
  BULLES.push({qui:'Vous → '+prov,txt,h:h()});
  let d;try{const r=await fetch('/api/onglets/dialogue',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:prov,message:txt}),signal:AbortSignal.timeout(65000)});d=await r.json();}
  catch(e){d={etat:'illisible',raison:'portail :7400 : '+(e.message||e)};}
  if(d.etat==='ok'){BULLES.push({qui:prov.toUpperCase()+(d.model?' ('+d.model+')':''),txt:d.text,h:h(),
     meta:[(d.tokens_in||d.tokens_out)?((d.tokens_in||0)+(d.tokens_out||0))+' tok':'',d.latency_ms?Math.round(d.latency_ms)+' ms':''].filter(Boolean).join(' · ')});}
  else{BULLES.push({qui:'Refus',txt:'— '+(d.raison||'raison inconnue'),h:h()});d={etat:'ok'};}
  dessiner(d);}
document.getElementById('envoyer').addEventListener('click',envoyer);
document.getElementById('msg').addEventListener('keydown',e=>{if(e.key==='Enter')envoyer();});
rendreEtat({etat:'vide',raison:'aucun échange envoyé depuis cette page. Les conversations entre agents se lisent dans Conversations (/postal).'},'');
"""

_FILTRE = ('<div style="display:flex;gap:8px;margin-bottom:8px"><input id="filtre" class="lf-input" type="text" '
           'placeholder="{ph}" style="flex:1;min-width:0"></div>')


@router.get("/forge/reseau", response_class=HTMLResponse)
def page_reseau():
    return HTMLResponse(_page("Réseau MCP", "journal des appels du hub · rafraîchi toutes les 5 s",
                              SOURCES["reseau"], _FILTRE.format(ph="Rechercher dans les événements…"), _JS_RESEAU))


@router.get("/forge/flux", response_class=HTMLResponse)
def page_flux():
    return HTMLResponse(_page("Flux inter-agents", "volume et latence par agent · rafraîchi toutes les 5 s",
                              SOURCES["reseau"], "", _JS_FLUX))


@router.get("/forge/journal", response_class=HTMLResponse)
def page_journal():
    return HTMLResponse(_page("Journal d'audit", "200 dernières lignes du journal réseau du hub",
                              SOURCES["reseau"], _FILTRE.format(ph="grep…"), _JS_JOURNAL))


@router.get("/forge/organisme", response_class=HTMLResponse)
def page_organisme():
    return HTMLResponse(_page("Organisme", "humeur et état réel des organes (superviseur) · 15 s",
                              SOURCES["organisme"], "", _JS_ORGANISME))


@router.get("/forge/doc-organes", response_class=HTMLResponse)
def page_doc_organes():
    return HTMLResponse(_page("Doc Organes", "census réel des modules par organe",
                              SOURCES["doc"], _FILTRE.format(ph="Rechercher un organe…"), _JS_DOC))


@router.get("/forge/dialogue", response_class=HTMLResponse)
def page_dialogue():
    opts = "".join('<option value="%s">%s</option>' % (f, f.capitalize()) for f in FOURNISSEURS)
    barre = ('<div style="display:flex;gap:8px;margin-bottom:8px"><select id="prov" class="lf-input" '
             'style="width:140px">' + opts + '</select><input id="msg" data-testid="dialogue-message" '
             'class="lf-input" type="text" placeholder="Message direct au fournisseur…" style="flex:1;min-width:0">'
             '<button id="envoyer" data-testid="dialogue-envoyer" class="lf-btn">Envoyer</button></div>')
    return HTMLResponse(_page("Dialogue LLM", "message direct à un fournisseur via l'outil ask du hub",
                              SOURCES["dialogue"], barre, _JS_DIALOGUE))


__all__ = ["router", "HUB_BASE", "SOURCES"]

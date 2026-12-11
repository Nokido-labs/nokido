"""forge_mcp_elicitation — le hub demande une confirmation a l'OWNER (elicitation MCP).

POURQUOI UN MODULE (anti-doublon verifie le 2026-09-26, `introspect` + `forge_retrieval_sweep`) :
  - `app/forge_mcp_protocole.py` = negociation de version, logique PURE et sans etat ;
    l'elicitation exige un etat (capacites par session, demandes en attente).
  - `app/forge_meta_tools._queue_for_approval` = file d'approbation DIFFEREE (promotion_queue
    + notification TUI), approuvee par `manage_task approve` : un agent TRUSTED peut donc
    approuver sa propre demande. Il manquait le CANAL qui prouve l'humain : la reponse d'une
    elicitation vient d'un dialogue que le CLIENT affiche a l'utilisateur, le modele ne le
    remplit pas. Brancher la file et les gestes irreversibles dessus = etape suivante, sur
    decision owner.
  Le hub (`tools/nokido_hub.py`, fichier CRITIQUE) n'appelle que les fonctions d'ici : la
  logique se teste sans importer le hub.

TRANSPORT (spec MCP 2025-11-25, HTTP streamable) : pendant un `tools/call` servi en SSE, le
serveur emet une REQUETE JSON-RPC `elicitation/create` dans le flux ; le client repond par
un POST separe (meme `Mcp-Session-Id`) qui porte `result` ou `error`. La revision 2026-07-28
remplace ce schema par des allers-retours portes par le client (MRTR), non implementes ici :
une session negociee en 2026-07-28 rend INDISPONIBLE, et le dit.

MESURE 26/09 (hub.log, `[mcp/initialize]`) : claude-code 2.1.283 et antigravity declarent
`elicitation`, en revision 2025-11-25. Claude Code joint le hub en HTTP direct (`.mcp.json`
du superrepo, `type: http`) : le relais stdio n'est pas sur ce chemin.

ETATS : ACCEPTE · REFUSE · ANNULE · EXPIRE · INDISPONIBLE. Seul ACCEPTE autorise ; un
consommateur qui recoit autre chose NE FAIT PAS l'action. Capacite d'une session :
OUI · NON · INCONNU -- une session absente du registre est INCONNUE, jamais NON.

UNE SEULE INSTANCE : l'etat vit au niveau du module. Le hub importe
`nokido_agent.app.forge_mcp_elicitation`, les tests `forge_mcp_elicitation` ; deux noms
d'import donneraient deux etats, et une reponse du client arriverait dans un registre que
la demande n'a jamais vu. Le module s'enregistre donc sous les deux noms.
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

__FORGE_COLOR__ = "reseau/elicitation MCP : confirmation owner emise par le hub"

for _nom in ("forge_mcp_elicitation", "nokido_agent.app.forge_mcp_elicitation"):
    sys.modules.setdefault(_nom, sys.modules[__name__])

ROOT = Path(__file__).resolve().parents[1]
FICHIER_SESSIONS = ROOT / "sandbox" / "mcp_sessions_capacites.json"
TTL_SESSION_S = 7 * 86400          # un client garde son Mcp-Session-Id tant qu'il vit
REVISIONS_SANS_REQUETE_SERVEUR = ("2026-07-28",)   # MRTR : pas de requete dans le flux
DELAI_REPONSE_S = 300.0            # l'owner peut etre loin du clavier
PING_S = 15.0                      # heartbeat historique du hub (le relais coupe a ~30 s)
MESSAGE_MAX = 2000

ACCEPTE, REFUSE, ANNULE, EXPIRE, INDISPONIBLE = "ACCEPTE", "REFUSE", "ANNULE", "EXPIRE", "INDISPONIBLE"

SCHEMA_CONFIRMATION = {
    "type": "object",
    "properties": {
        "confirmer": {
            "type": "boolean",
            "title": "Confirmer",
            "description": "Cocher pour autoriser l'action decrite ci-dessus",
        },
    },
    "required": ["confirmer"],
}

_verrou = threading.Lock()
_sessions: dict | None = None      # charge paresseusement depuis FICHIER_SESSIONS
_EN_ATTENTE: dict = {}             # id de requete -> (Canal, Future)
_CANAL: contextvars.ContextVar = contextvars.ContextVar("canal_elicitation", default=None)


# ── Capacites par session (declarees a `initialize`) ────────────────────────────────

def _charger() -> dict:
    global _sessions
    if _sessions is None:
        try:
            _sessions = json.loads(FICHIER_SESSIONS.read_text(encoding="utf-8"))
        except FileNotFoundError:
            _sessions = {}
        except Exception:  # noqa: BLE001 — illisible : on repart vide, les capacites redeviennent INCONNUES
            _sessions = {}
    return _sessions


def _ecrire(sessions: dict) -> None:
    FICHIER_SESSIONS.parent.mkdir(parents=True, exist_ok=True)
    tmp = FICHIER_SESSIONS.with_suffix(".tmp")
    tmp.write_text(json.dumps(sessions, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, FICHIER_SESSIONS)


# 31/10 (accord owner, etape 1 de l'elicitation dans le CLI) : ce que CHAQUE client declare, requete par requete. Le CLI
# Claude Code n'apparaissait pas au registre des sessions (aucun `initialize`) et ne renvoyait pas Mcp-Session-Id :
# en 2026-07-28, version et capacites voyagent dans `_meta` de chaque requete. NOMS seulement, jamais une valeur.
JOURNAL_CLIENTS = Path(__file__).resolve().parents[1] / "sandbox" / "logs" / "mcp_clients.jsonl"
_SIGNATURES_VUES: set = set()
_NS_META = "io.modelcontextprotocol/"


def observer_requete(agent, headers, body) -> None:
    """Ecrit UNE ligne par signature (agent, client, protocole, methode, capacites) : ce que le client DECLARE.
    Ne leve jamais ; un echec d'ecriture est compte dans le journal du module, jamais propage."""
    try:
        h = {str(k).lower(): v for k, v in dict(headers or {}).items()}
        b = body if isinstance(body, dict) else {}
        params = b.get("params") if isinstance(b.get("params"), dict) else {}
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        ci = meta.get(_NS_META + "clientInfo") if isinstance(meta.get(_NS_META + "clientInfo"), dict) else {}
        caps = []
        for k, v in meta.items():
            if "apabilit" in str(k) and isinstance(v, dict):
                caps.extend(sorted(str(x) for x in v))
        rec = {"agent": str(agent or "?").upper(), "client": ci.get("name"), "version_client": ci.get("version"),
               "protocole_meta": meta.get(_NS_META + "protocolVersion"),
               "protocole_entete": h.get("mcp-protocol-version"), "session_id": bool(h.get("mcp-session-id")),
               "methode": b.get("method"), "capacites": sorted(set(caps)),
               "cles_meta": sorted(str(k).replace(_NS_META, "") for k in meta)}
        sig = json.dumps({k: rec[k] for k in rec if k != "version_client"}, sort_keys=True)
        if sig in _SIGNATURES_VUES:
            return
        _SIGNATURES_VUES.add(sig)
        rec["ts"] = time.time()
        JOURNAL_CLIENTS.parent.mkdir(parents=True, exist_ok=True)
        with open(JOURNAL_CLIENTS, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception as e:  # noqa: BLE001 - une mesure ne casse jamais une requete
        print("[mcp/observer] ligne non ecrite (%s)" % type(e).__name__, file=sys.stderr)


def enregistrer_session(session_id: str, client: str, revision: str, capacites) -> None:
    """Appele par le hub a `initialize`, avec l'id qu'il rend au client. Persiste : un
    redemarrage du hub ne rend pas muets les clients qui gardent leur session."""
    if not session_id:
        return
    with _verrou:
        s = _charger()
        maintenant = time.time()
        for k in [k for k, v in s.items() if maintenant - v.get("ts", 0) > TTL_SESSION_S]:
            del s[k]
        s[session_id] = {
            "client": str(client)[:80],
            "revision": str(revision)[:20],
            "elicitation": isinstance(capacites, dict) and "elicitation" in capacites,
            "ts": maintenant,
        }
        _ecrire(s)


def capacite(session_id: str) -> tuple:
    """(OUI | NON | INCONNU, raison) : ce hub peut-il questionner l'owner sur cette session ?"""
    if not session_id:
        return "INCONNU", "requete sans Mcp-Session-Id"
    with _verrou:
        e = _charger().get(session_id)
    if e is None:
        return "INCONNU", "session absente du registre (initialize anterieur au registre, ou expiree)"
    if not e.get("elicitation"):
        return "NON", "le client %s n'a pas declare la capacite elicitation" % e.get("client")
    if e.get("revision") in REVISIONS_SANS_REQUETE_SERVEUR:
        return "NON", "revision %s : elicitation par MRTR, non implementee par le hub" % e.get("revision")
    return "OUI", "client %s, revision %s" % (e.get("client"), e.get("revision"))


# ── Canal : un tools/call servi en SSE ─────────────────────────────────────────────

class Canal:
    """File des requetes sortantes d'UN tools/call servi en SSE, liee a sa session."""

    def __init__(self, session_id: str, agent: str):
        self.session_id = session_id or ""
        self.agent = agent or ""
        self.sortants: asyncio.Queue = asyncio.Queue()
        self.demande_en_cours = False


def sse_requis(nom: str, args) -> bool:
    """Outils qui peuvent questionner l'owner : servis en SSE meme hors de la liste
    historique du hub. Etendre ICI, pas dans le fichier critique."""
    return nom == "hub" and isinstance(args, dict) and args.get("action") in ACTIONS_QUI_QUESTIONNENT


#: Actions de l'outil `hub` qui peuvent emettre un `elicitation/create`. `redemarrer_stack`
#: (app/forge_ordres_bureau.py, 2026-09-26) questionne l'owner avant de deposer un ordre.
ACTIONS_QUI_QUESTIONNENT = frozenset({"confirmer_owner", "redemarrer_stack", "demander_ordre"})


def lancer_avec_canal(coro, canal: Canal) -> asyncio.Task:
    """Tache du tool, dans un contexte ou `demander` trouve son canal. Les taches filles
    heritent du contexte ; un thread d'executor, NON (le canal n'y est pas visible)."""
    ctx = contextvars.copy_context()
    ctx.run(_CANAL.set, canal)
    return asyncio.get_running_loop().create_task(coro, context=ctx)


async def flux(tache: asyncio.Task, canal: Canal, ping: float = PING_S):
    """Evenements SSE jusqu'a la fin de `tache` : requetes d'elicitation au fil de l'eau,
    `: ping` apres `ping` secondes de silence. Ne rend PAS le resultat : l'appelant lit
    `tache.result()`, qui releve l'exception du tool comme avant."""
    while not tache.done():
        prochain = asyncio.ensure_future(canal.sortants.get())
        fini, _ = await asyncio.wait({tache, prochain}, timeout=ping, return_when=asyncio.FIRST_COMPLETED)
        if prochain.done() and not prochain.cancelled():
            yield "data: " + json.dumps(prochain.result(), ensure_ascii=False) + "\n\n"
            continue
        prochain.cancel()
        if not fini:
            yield ": ping\n\n"


# ── Demande et reponse ─────────────────────────────────────────────────────────────

def est_reponse_client(body) -> bool:
    """Un POST qui porte une REPONSE JSON-RPC (pas de `method`, un `id`, `result` ou `error`)."""
    return (isinstance(body, dict) and "method" not in body and body.get("id") is not None
            and ("result" in body or "error" in body))


def recevoir_reponse(body: dict, session_id: str, agent: str) -> tuple:
    """(acceptee, raison). Une reponse ne resout que la demande de SA session et de SON agent."""
    rid = body.get("id")
    entree = _EN_ATTENTE.get(rid) if isinstance(rid, str) else None
    if entree is None:
        return False, "id inconnu : aucune demande en attente sous cet id"
    canal, fut = entree
    if canal.session_id != (session_id or ""):
        return False, "Mcp-Session-Id different de celui de la demande"
    if canal.agent != (agent or ""):
        return False, "agent different de celui de la demande"
    if fut.done():
        return False, "demande deja close"
    fut.set_result(body)
    return True, "ok"


def _interpreter(rep: dict) -> dict:
    if "error" in rep:
        err = rep.get("error") or {}
        return {"etat": INDISPONIBLE, "raison": "le client a rendu une erreur : %s"
                % str(err.get("message") if isinstance(err, dict) else err)[:300]}
    res = rep.get("result") or {}
    action = res.get("action") if isinstance(res, dict) else None
    if action == "accept":
        return {"etat": ACCEPTE, "contenu": res.get("content") or {}}
    if action == "decline":
        return {"etat": REFUSE, "raison": "l'owner a refuse"}
    if action == "cancel":
        return {"etat": ANNULE, "raison": "l'owner a ferme le dialogue sans repondre"}
    return {"etat": INDISPONIBLE, "raison": "reponse sans action reconnue : %r" % (action,)}


async def demander(message: str, schema: dict, delai: float = DELAI_REPONSE_S) -> dict:
    """Pose une question a l'owner via le client MCP de l'appel en cours."""
    canal = _CANAL.get()
    if canal is None:
        return {"etat": INDISPONIBLE, "raison": "appel hors d'un flux SSE : le hub ne peut pas questionner le client"}
    cap, raison = capacite(canal.session_id)
    if cap != "OUI":
        return {"etat": INDISPONIBLE, "capacite": cap, "raison": raison}
    if canal.demande_en_cours:
        return {"etat": INDISPONIBLE, "raison": "une demande est deja en attente sur cet appel"}
    if len(message) > MESSAGE_MAX:
        message = message[:MESSAGE_MAX] + "\n[message tronque : %d car. sur %d affiches]" % (len(message), MESSAGE_MAX)
    rid = "elicit-" + uuid.uuid4().hex
    fut = asyncio.get_running_loop().create_future()
    _EN_ATTENTE[rid] = (canal, fut)
    canal.demande_en_cours = True
    try:
        await canal.sortants.put({"jsonrpc": "2.0", "id": rid, "method": "elicitation/create",
                                  "params": {"mode": "form", "message": message, "requestedSchema": schema}})
        try:
            rep = await asyncio.wait_for(fut, timeout=delai)
        except asyncio.TimeoutError:
            return {"etat": EXPIRE, "raison": "aucune reponse en %d s" % delai}
    finally:
        _EN_ATTENTE.pop(rid, None)
        canal.demande_en_cours = False
    return _interpreter(rep)


_PREUVES_OWNER: dict = {}
_PREUVES_VERROU = threading.Lock()
_PREUVE_TTL_S = 300.0


def emettre_preuve_owner() -> str:
    """Jeton a usage unique, emis UNIQUEMENT par une confirmation owner ACCEPTEE (ou le Oui du tray)."""
    jeton = "owner-" + uuid.uuid4().hex + uuid.uuid4().hex
    with _PREUVES_VERROU:
        t = time.time()
        for k in [k for k, v in _PREUVES_OWNER.items() if v < t]:
            _PREUVES_OWNER.pop(k, None)
        _PREUVES_OWNER[jeton] = t + _PREUVE_TTL_S
    return jeton


def consommer_preuve_owner(jeton) -> bool:
    """True une seule fois pour un jeton emis et non expire. Fail-closed."""
    if not isinstance(jeton, str) or not jeton:
        return False
    with _PREUVES_VERROU:
        exp = _PREUVES_OWNER.pop(jeton, None)
    return exp is not None and exp >= time.time()


async def confirmer_owner(action: str, detail: str = "", delai: float = DELAI_REPONSE_S) -> dict:
    """ACCEPTE seulement si l'owner a coche `confirmer`. Tout autre etat = ne pas agir.

    Un ACCEPTE porte `preuve_owner` (jeton a usage unique, non fabricable par l'appelant)."""
    r = await _confirmer_owner_brut(action, detail, delai)
    if isinstance(r, dict) and r.get("etat") == ACCEPTE:
        r = dict(r)
        r["preuve_owner"] = emettre_preuve_owner()
    return r


async def _confirmer_owner_brut(action: str, detail: str = "", delai: float = DELAI_REPONSE_S) -> dict:
    if not str(action).strip():
        return {"etat": INDISPONIBLE, "raison": "aucune action a confirmer n'est decrite"}
    _ctx = _MRTR.get()
    if _ctx is not None:  # client 2026-07-28 : MRTR (NR test_mrtr_confirmation_owner_nr), jamais l'ancien flux
        return _ctx.confirmer(action, detail)
    message = "Nokido demande votre accord : %s" % action + ("\n\n%s" % detail if detail else "")
    r = await demander(message, SCHEMA_CONFIRMATION, delai)
    if r.get("etat") == ACCEPTE and (r.get("contenu") or {}).get("confirmer") is not True:
        return {"etat": REFUSE, "raison": "formulaire valide sans cocher la confirmation",
                "contenu": r.get("contenu")}
    return r


# ── MRTR (MCP 2026-07-28) ──────────────────────────────────────────────────────────────
# Decision owner 07/12 « Liste blanche + tray en repli » (NR test_mrtr_confirmation_owner_nr). En 2026-07-28 le
# serveur ne peut plus emettre `elicitation/create` : il repond `resultType: input_required` (inputRequests +
# requestState) et le client RELANCE le meme tools/call avec `inputResponses`. L'accord vient alors du CLIENT, pas
# d'un geste prouve : il n'est accepte que pour un agent de la liste blanche owner (sa session interactive) ;
# tout autre client -> INDISPONIBLE, donc repli tray. requestState = entree hostile (spec) : HMAC d'une cle propre
# au processus (un redemarrage invalide tout), lie a l'agent, a l'outil, aux arguments, a l'action ; 5 min ; usage
# unique. inputResponses n'est lu qu'au niveau de `params` (le client), jamais dans `arguments` (le modele).
ENTREE_REQUISE = "ENTREE_REQUISE"
TTL_MRTR_S = 300
CLE_MRTR = "confirmer_owner"
_MRTR: contextvars.ContextVar = contextvars.ContextVar("contexte_mrtr", default=None)
_CLE_HMAC_MRTR = os.urandom(32)
_NONCES_MRTR: dict = {}
# 07/12 essai reel : 10 fenetres (le hub ne lisait pas la reponse et redemandait). Appel deja questionne dans la
# minute et revenu sans reponse lisible = PAS de nouvelle fenetre : INDISPONIBLE (repli tray).
_DEMANDES_MRTR: dict = {}
ANTI_BOUCLE_MRTR_S = 60
LISTE_BLANCHE_MRTR = Path(__file__).resolve().parents[1] / "config" / "mrtr_liste_blanche.json"
JOURNAL_MRTR = Path(__file__).resolve().parents[1] / "sandbox" / "logs" / "mrtr.jsonl"


def liste_blanche_mrtr() -> set:
    """Agents (majuscules) dont l'accord MRTR vaut accord owner. Fichier absent ou illisible = ensemble vide (tray)."""
    try:
        d = json.loads(LISTE_BLANCHE_MRTR.read_text(encoding="utf-8"))
        return {str(a).strip().upper() for a in (d.get("agents") or []) if str(a).strip()}
    except (OSError, ValueError, AttributeError):  # muet-ok : liste illisible = personne (fail-closed, tray)
        return set()


def _empreinte(obj) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _signer(d: dict) -> str:
    import base64
    import hmac
    corps = base64.urlsafe_b64encode(json.dumps(d, sort_keys=True).encode("utf-8")).decode().rstrip("=")
    return corps + "." + hmac.new(_CLE_HMAC_MRTR, corps.encode(), "sha256").hexdigest()


def _verifier(etat: str):
    import base64
    import hmac
    try:
        corps, sig = str(etat).split(".", 1)
        if not hmac.compare_digest(hmac.new(_CLE_HMAC_MRTR, corps.encode(), "sha256").hexdigest(), sig):
            return None
        return json.loads(base64.urlsafe_b64decode(corps + "=" * (-len(corps) % 4)))
    except (ValueError, TypeError):  # muet-ok : etat mal forme = invalide, le refus est rendu par l'appelant
        return None


class ContexteMRTR:
    """Un tools/call d'un client 2026 : ce que le CLIENT a envoye (params), jamais ce que le modele a mis dans
    `arguments`. `demande` est rempli quand une confirmation est requise ; le hub le rend en input_required."""

    def __init__(self, agent, outil, params):
        p = params if isinstance(params, dict) else {}
        args = p.get("arguments") if isinstance(p.get("arguments"), dict) else {}
        self.agent = str(agent or "").upper()
        self.outil = str(outil or "")
        self.args = _empreinte({k: v for k, v in args.items() if not str(k).startswith("_")})
        self.glisse = any(k in args for k in ("inputResponses", "requestState"))
        self.reponses = p.get("inputResponses") if isinstance(p.get("inputResponses"), dict) else None
        self.etat = p.get("requestState") if isinstance(p.get("requestState"), str) else None
        self.demande = None
        self.jeton = None
        # 07/12 essai reel : 10 relances de Claude Code sans inputResponses vu -> OU sont-ils ? (noms seuls)
        try:
            meta = p.get("_meta") if isinstance(p.get("_meta"), dict) else {}
            JOURNAL_MRTR.parent.mkdir(parents=True, exist_ok=True)
            with open(JOURNAL_MRTR, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.time(), "agent": self.agent, "outil": self.outil,
                                    "cles_params": sorted(str(k) for k in p), "cles_meta": sorted(str(k) for k in meta),
                                    "cles_arguments": sorted(str(k) for k in args)[:40],
                                    "reponses": self.reponses is not None, "etat": self.etat is not None}) + "\n")
        except Exception as e:  # noqa: BLE001 - une mesure ne casse jamais un appel
            print("[mcp/mrtr] journal non ecrit (%s)" % type(e).__name__, file=sys.stderr)

    def confirmer(self, action: str, detail: str) -> dict:
        if self.agent not in liste_blanche_mrtr():
            return {"etat": INDISPONIBLE, "raison": "MRTR : client %s hors liste blanche owner (repli tray)" % self.agent}
        if self.glisse:
            return {"etat": INDISPONIBLE, "raison": "MRTR : inputResponses/requestState dans les arguments, ignores"}
        act = _empreinte([str(action), str(detail)])
        if self.reponses is None or self.etat is None:
            cle_appel = (self.agent, self.outil, self.args, act)
            maintenant = time.time()
            for k in [k for k, t in _DEMANDES_MRTR.items() if maintenant - t > ANTI_BOUCLE_MRTR_S]:
                _DEMANDES_MRTR.pop(k, None)
            if cle_appel in _DEMANDES_MRTR:
                return {"etat": INDISPONIBLE, "raison": "MRTR : relance sans reponse lisible (inputResponses absent "
                        "des params) ; pas de nouvelle fenetre, repli tray"}
            _DEMANDES_MRTR[cle_appel] = maintenant
            message = "Nokido demande votre accord : %s" % action + ("\n\n%s" % detail if detail else "")
            if len(message) > MESSAGE_MAX:
                message = message[:MESSAGE_MAX] + "\n[message tronque]"
            nonce = uuid.uuid4().hex
            self.demande = {"inputRequests": {CLE_MRTR: {"method": "elicitation/create", "params": {
                "mode": "form", "message": message, "requestedSchema": SCHEMA_CONFIRMATION}}},
                "requestState": _signer({"a": self.agent, "o": self.outil, "g": self.args, "x": act,
                                         "exp": time.time() + TTL_MRTR_S, "n": nonce})}
            return {"etat": ENTREE_REQUISE, "raison": "accord demande au client par MRTR"}
        d = _verifier(self.etat)
        if not isinstance(d, dict):
            return {"etat": REFUSE, "raison": "MRTR : requestState invalide (signature)"}
        if (d.get("a"), d.get("o"), d.get("g"), d.get("x")) != (self.agent, self.outil, self.args, act):
            return {"etat": REFUSE, "raison": "MRTR : requestState lie a un autre appel (agent, outil, arguments, action)"}
        maintenant = time.time()
        if not isinstance(d.get("exp"), (int, float)) or d["exp"] < maintenant:
            return {"etat": REFUSE, "raison": "MRTR : requestState expire"}
        for n in [n for n, e in _NONCES_MRTR.items() if e < maintenant]:
            _NONCES_MRTR.pop(n, None)
        if d.get("n") in _NONCES_MRTR:
            return {"etat": REFUSE, "raison": "MRTR : requestState deja utilise"}
        _NONCES_MRTR[d.get("n")] = d["exp"]
        _DEMANDES_MRTR.pop((self.agent, self.outil, self.args, act), None)  # echange conclu : l'appel est libre
        rep = self.reponses.get(CLE_MRTR)
        r = _interpreter({"result": rep if isinstance(rep, dict) else {}})
        if r.get("etat") == ACCEPTE and (r.get("contenu") or {}).get("confirmer") is not True:
            return {"etat": REFUSE, "raison": "formulaire valide sans cocher la confirmation"}
        return r


def ouvrir_mrtr(agent, outil, params, est_2026: bool):
    """Pose le contexte MRTR autour d'un tools/call (client 2026 seulement) ; None sinon. A FERMER par fermer_mrtr."""
    if not est_2026:
        return None
    ctx = ContexteMRTR(agent, outil, params)
    ctx.jeton = _MRTR.set(ctx)
    return ctx


def fermer_mrtr(ctx) -> None:
    if ctx is not None and ctx.jeton is not None:
        try:
            _MRTR.reset(ctx.jeton)
        except ValueError:  # muet-ok : jeton d'un autre contexte (tache SSE) -> le contexte meurt avec elle
            pass
        ctx.jeton = None


def resultat_mrtr(ctx):
    """Le `result` JSON-RPC a rendre a la place du resultat de l'outil, si une confirmation a ete demandee."""
    if ctx is None or not ctx.demande:
        return None
    return dict(resultType="input_required", **ctx.demande)

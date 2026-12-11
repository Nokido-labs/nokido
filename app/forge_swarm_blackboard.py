#!/usr/bin/env python3
"""
app/forge_swarm_blackboard.py — Tableau noir zoné souverain du swarm.

Mémoire de travail PARTAGÉE, déterministe, thread-safe. Les workers PROPOSENT
des faits (fire-and-forget) ; le hub est l'UNIQUE write-funnel → zéro contention
SQLite "database is locked" même sous N workers concurrents. La lecture se fait
PAR ZONE, condensée, pour éviter le lost-in-the-middle (le LLM ne charge que la
zone dont il a besoin, jamais tout le tableau).

Décision archi 2026-06-04 (SQLite WAL mono-writer) réalisée SANS dépendre de
forge_event_stream : ce dernier n'a pas de singleton module-level (une instance
par AgentLoop), donc le sérialiseur d'écriture est INTERNE au module —
asyncio.Lock + asyncio.to_thread (la coroutine writer unique, off l'event loop).

Zones canoniques + ACL (ring MAX autorisé à ÉCRIRE ; ring bas = plus privilégié) :
  mission             ring<=1  (planner/system)
  architecture_rules  ring<=1
  discovered_facts    ring<=2  (swarm trusted)
  active_bugs         ring<=2
  scratch             ring<=3
Lecture = toutes zones, large (ring 4).

CLI: python forge_swarm_blackboard.py --selftest
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Optional

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

# DB en realpath (évite le symlink C: non-inscriptible pour certains users) :
# on dérive le dossier RAG via forge_db_path.db_path() quand dispo.
try:  # pragma: no cover - dépend de l'env hub
    from nokido_agent.app.forge_db_path import db_path as _dbp  # type: ignore

    _DB = Path(_dbp()).resolve().parent / "swarm.db"
except Exception:  # fallback hors hub
    _DB = (Path(__file__).resolve().parent.parent / "RAG" / "swarm.db")

# override explicite (tests / sandbox sans droits sur RAG/)
_env_db = os.environ.get("FORGE_SWARM_DB")
if _env_db:
    _DB = Path(_env_db)

# zone -> ring MAX du caller autorisé à écrire (caller.ring <= valeur)
_ZONE_WRITE_RING: dict[str, int] = {
    "mission": 1,
    "architecture_rules": 1,
    "discovered_facts": 2,
    "active_bugs": 2,
    # Registre des demandes owner (tools/forge_intent_verifier.py --registre) : meme ACL que les bugs suivis.
    "demandes_owner": 2,
    "scratch": 3,
    # R0-b : GO de l'owner. Ecriture interdite a TOUT appelant du write-funnel (-1 : aucun ring ne passe) ;
    # seule `ecrire_go_owner`, appelee par le decideur du tray apres le Oui, ecrit cette zone.
    "go_owner": -1,
}
_DEFAULT_WRITE_RING = 2  # zone inconnue → trusted-only
ZONE_GO_OWNER = "go_owner"


def ecrire_go_owner(cle: str, ordre_id: str) -> dict:
    """UNIQUE chemin d'ecriture de `go_owner` : GO de l'owner accorde au tray (ordre `go-accorder`).

    Synchrone, hors write-funnel (qui refuse la zone). Provenance = ordre + horodatage. Cle hors motif -> refus."""
    import re as _re
    if not _re.fullmatch(r"[\w\-.]+", str(cle or "")):
        return {"error": "cle go_owner hors motif [\\w\\-.]+"}
    valeur = json.dumps({"ordre": str(ordre_id), "horodatage": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                         "source": "tray"}, ensure_ascii=False)
    init_db()  # IF NOT EXISTS : la premiere ecriture peut preceder toute autre
    _write_fact(ZONE_GO_OWNER, str(cle), valeur, "go_owner", 1.0, "tray")
    return {"ok": True, "zone": ZONE_GO_OWNER, "key": str(cle)}

# GC/TTL — le blackboard est une MÉMOIRE DE TRAVAIL, pas une archive. Auto-prune
# à chaque écriture : borne par âge (TTL) + cap des N plus récents par zone.
_FACT_TTL_S = 14 * 86400      # 14 jours (TTL dur)
_ZONE_MAX_FACTS = 300         # cap par zone
_TRUST_HALFLIFE_S = 7 * 86400  # demi-vie trust : un fait perd la moitié de sa confiance effective tous les 7j
_PRUNE_EVERY = 20              # amortit le prune (TTL+cap) : 1 write/20 au lieu de chaque (write ~7ms -> ~moyenne divisée)
_write_count = 0

_DDL = """
CREATE TABLE IF NOT EXISTS swarm_blackboard (
    zone        TEXT NOT NULL,
    key         TEXT NOT NULL,
    value       TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT '',
    trust       REAL NOT NULL DEFAULT 0.5,
    worker_id   TEXT NOT NULL DEFAULT 'unknown',
    updated_at  REAL NOT NULL,
    PRIMARY KEY (zone, key)
);
CREATE INDEX IF NOT EXISTS idx_bb_zone_cat ON swarm_blackboard(zone, category);
"""

_write_lock: Optional[asyncio.Lock] = None


def _conn() -> sqlite3.Connection:
    _DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(_DB), timeout=10.0, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL;")
    c.execute("PRAGMA synchronous=NORMAL;")
    c.execute("PRAGMA busy_timeout=10000;")
    return c


_writer_conn: "Optional[sqlite3.Connection]" = None


def _get_writer() -> sqlite3.Connection:
    """Connexion writer PERSISTANTE (ouverte 1×, réutilisée) — supprime le churn connect+3 PRAGMA
    +close à CHAQUE write (le vrai surcoût par-write ; busy_timeout=10s + asyncio.Lock rendaient déjà
    0 contention/0 échec, cf bench job_8397087e9236). check_same_thread=False car _write_fact tourne
    dans le pool to_thread (threads variables) ; la sérialisation est garantie par l'asyncio.Lock de
    apply_fact (un seul writer à la fois). Self-heal : sur erreur, _write_fact la réinitialise."""
    global _writer_conn
    if _writer_conn is None:
        _DB.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(_DB), timeout=10.0, isolation_level=None, check_same_thread=False)
        c.execute("PRAGMA journal_mode=WAL;")
        c.execute("PRAGMA synchronous=NORMAL;")
        c.execute("PRAGMA busy_timeout=10000;")
        _writer_conn = c
    return _writer_conn


def init_db() -> None:
    c = _conn()
    try:
        c.executescript(_DDL)
    finally:
        c.close()


def _normalize(s: str) -> str:
    """Normalise pour dédup des quasi-doublons : casse, espaces multiples,
    ponctuation de bord. (Pas de dédup sémantique embeddings — sandbox bloque
    torch ; ceci attrape les reformulations triviales casse/espaces.)"""
    import re

    return re.sub(r"\s+", " ", (s or "").lower().strip()).strip(".,;:!?-– ")


def _fact_key(fact: str, category: str) -> str:
    """Clé déterministe sur fait NORMALISÉ → re-proposer un fait quasi-identique
    (casse/espaces différents) = même clé = UPSERT idempotent + dédup des proches."""
    return hashlib.sha256(
        f"{(category or '').lower()}\x00{_normalize(fact)}".encode("utf-8")
    ).hexdigest()[:16]


def _lock() -> asyncio.Lock:
    global _write_lock
    if _write_lock is None:
        _write_lock = asyncio.Lock()
    return _write_lock


# Zones de GOUVERNANCE : ce sont des registres (roadmap/SSoT, mission, bugs suivis), pas du travail jetable.
# INCIDENT du 2026-10-13 : une ecriture banale a declenche le prune amorti sur architecture_rules et le TTL de 14 j
# a supprime 81 faits roadmap sur 103 (P0, BLOCKER, P1 encore OUVERTS) -- restaures depuis une copie prise avant.
# Le SSoT (forge_ssot_maintainer) se derive de cette zone : la soumettre au TTL effacait la roadmap par l'age.
# « Geler, jamais supprimer » : ces zones ne sont ni elaguees par TTL ni plafonnees ; on clot un fait par un
# marqueur ([CLOS]/[RESOLU]...), on ne le detruit pas.
# demandes_owner (owner 17/10 : « a l'avenir aucune demande ne doit se perdre ») : un registre elague par l'age ou
# plafonne perdrait les demandes par construction -- une demande se ferme par un marqueur, jamais par le TTL.
_ZONES_PERENNES = frozenset({"architecture_rules", "mission", "active_bugs", "demandes_owner"})


def _prune(conn: sqlite3.Connection, zone: str) -> None:
    """Borne la zone à l'écriture : TTL + cap des N plus récents (travail ≠ archive).
    Les zones de gouvernance (_ZONES_PERENNES) sont des archives : jamais elaguees."""
    if zone in _ZONES_PERENNES:
        return
    conn.execute("DELETE FROM swarm_blackboard WHERE zone=? AND updated_at < ?",
                 (zone, time.time() - _FACT_TTL_S))
    conn.execute(
        "DELETE FROM swarm_blackboard WHERE zone=? AND key NOT IN "
        "(SELECT key FROM swarm_blackboard WHERE zone=? ORDER BY updated_at DESC LIMIT ?)",
        (zone, zone, _ZONE_MAX_FACTS))


def _write_fact(zone: str, key: str, value: str, category: str,
                trust: float, worker_id: str) -> None:
    global _writer_conn, _write_count
    c = _get_writer()  # connexion PERSISTANTE (réutilisée, plus de churn connect+PRAGMA+close/write)
    try:
        c.execute(
            "INSERT INTO swarm_blackboard"
            "(zone,key,value,category,trust,worker_id,updated_at) "
            "VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(zone,key) DO UPDATE SET "
            "value=excluded.value, category=excluded.category, "
            "trust=excluded.trust, worker_id=excluded.worker_id, "
            "updated_at=excluded.updated_at",
            (zone, key, value, category, float(trust), worker_id, time.time()),
        )
        _write_count += 1
        if _write_count % _PRUNE_EVERY == 0:  # prune amorti (cap soft +N transitoire, OK)
            _prune(c, zone)
    except Exception:
        try:
            c.close()
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_swarm_blackboard.py', 204, exc_info=True)
        _writer_conn = None  # connexion cassée -> réouverte au prochain write (self-heal)
        raise


def _keeper():
    try:
        from nokido_agent.tools import forge_roadmap_keeper as _k
    except ImportError:
        from tools import forge_roadmap_keeper as _k
    return _k


def _read_zone_safe(zone: str, key: Optional[str] = None) -> list:
    """Lecture tolérante d'une zone (liste de faits), compatible avec un monkeypatch
    de `read_zone` (module) OU de `_conn().read_zone` (connexion factice)."""
    # 0) attribut sur la fonction `_conn` elle-meme (monkeypatch `_conn.read_zone`)
    try:
        rz = getattr(_conn, "read_zone", None)
        if callable(rz):
            try:
                raw = rz(zone, key=key) if key is not None else rz(zone)
            except TypeError:
                raw = rz(zone)
            if isinstance(raw, dict):
                raw = raw.get("facts", raw.get("items", []))
            return list(raw) if isinstance(raw, (list, tuple)) else ([raw] if raw else [])
    except Exception:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("garde CLOS : lecteur injecte illisible", exc_info=True)
    # 1) connexion factice éventuelle (tests qui patchent `_conn`)
    try:
        c = _conn()
        rz = getattr(c, "read_zone", None)
        if callable(rz):
            try:
                raw = rz(zone, key=key) if key is not None else rz(zone)
            except TypeError:
                raw = rz(zone)
            if isinstance(raw, dict):
                raw = raw.get("facts", raw.get("items", []))
            return list(raw) if isinstance(raw, (list, tuple)) else ([raw] if raw else [])
    except Exception:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("garde CLOS : connexion de lecture illisible", exc_info=True)
    # 2) module-level read_zone (peut être monkeypatché)
    try:
        raw = read_zone(zone, key=key) if key is not None else read_zone(zone)
    except TypeError:
        raw = read_zone(zone)
    if isinstance(raw, dict):
        raw = raw.get("facts", raw.get("items", []))
    return list(raw) if isinstance(raw, (list, tuple)) else ([raw] if raw else [])


def _garde_clos(zone: str, key: str, fact: str, category: str) -> Optional[str]:
    """Quality gate CLOS sur l'ecriture d'un item de roadmap. OBSERVATION par defaut : le refus est
    journalise (roadmap_clos_refus.log) et l'ecriture a lieu. NOKIDO_CLOS_GATE=enforce -> motif de refus.

    Perimetre = celui de `forge_ssot_maintainer.iter_roadmap_items` (zone + motif), et non plus
    seulement `category == "roadmap"` : les ROADMAP_ITEM (category `roadmap_item`) de la zone
    `roadmap` et les items roadmap des zones architecture_rules/active_bugs d'une autre categorie
    entrent aussi dans la garde. L'etat d'un ROADMAP_ITEM JSON est son champ "etat".
    """
    import re as _re
    in_perimetre = (category == "roadmap")
    if not in_perimetre and zone in ("architecture_rules", "roadmap", "active_bugs"):
        try:
            try:
                from nokido_agent.app import forge_ssot_maintainer as _ssm
            except ImportError:
                import forge_ssot_maintainer as _ssm
            alias = {}
            try:
                alias, _ = _ssm._alias_roadmap()
            except Exception:  # noqa: BLE001
                alias = {}
            permanent = False
            try:
                permanent = str(_ssm._marqueur_roadmap(fact) or "").startswith("PERMANENT")
            except Exception:  # noqa: BLE001
                permanent = False
            motif = (bool(_re.match(_ssm._RM_CLE, key or "", _re.I))
                     or bool(_re.match(r"^\s*P[0-3]\s*[:\-]", fact or ""))
                     or (key in (alias or {})))
            retenu = (not permanent) and (zone != "architecture_rules" or motif)
            in_perimetre = bool(retenu)
        except Exception:  # noqa: BLE001 -- perimetre illisible => pas de garde (observation)
            in_perimetre = False
    if not in_perimetre:
        return None
    try:
        try:
            from nokido_agent.app import forge_ssot_maintainer as _ssm
        except ImportError:
            import forge_ssot_maintainer as _ssm
        etat = _ssm.etat_roadmap_fin(fact)
    except Exception:  # noqa: BLE001
        etat = None
    if etat != "CLOS":
        return None
    # ancien etat (lecture par read_zone, jamais de sqlite brut)
    old = ""
    try:
        for it in _read_zone_safe(zone, key=key):
            if isinstance(it, dict) and (not key or str(it.get("key", "")) == str(key)):
                old = it.get("value") or it.get("fact") or ""
                break
        if not old:
            # repli : premier fait de la zone de meme cle
            for it in _read_zone_safe(zone):
                if isinstance(it, dict) and str(it.get("key", "")) == str(key):
                    old = it.get("value") or it.get("fact") or ""
                    break
    except Exception:  # noqa: BLE001
        old = ""
    try:
        ok, motif = _keeper().exiger_preuve_cloture(old if isinstance(old, str) else str(old), fact)
    except Exception:  # noqa: BLE001 -- l'observation ne casse jamais l'ecriture
        __import__("logging").getLogger(__name__).debug("garde CLOS illisible", exc_info=True)
        return None
    if not ok and os.environ.get("NOKIDO_CLOS_GATE", "").strip().lower() == "enforce":
        return "CLOS refuse (NOKIDO_CLOS_GATE=enforce) : %s" % motif
    return None


def _valider_roadmap_item(fact: str, key: str) -> str:
    """Canal M2M roadmap_item : un fait JSON ROADMAP_ITEM est valide. OBSERVATION par defaut
    (journal, ecriture faite) ; NOKIDO_ROADMAP_SCHEMA=enforce -> motif de refus. Prose legacy : ignoree."""
    s = fact.strip() if isinstance(fact, str) else ""
    if not s.startswith("{"):
        return ""
    try:
        data = __import__("json").loads(s)
    except ValueError:
        return ""
    if not isinstance(data, dict) or data.get("intent") != "ROADMAP_ITEM":
        return ""
    try:
        try:
            from nokido_agent.app.forge_m2m_protocol import validate
        except ImportError:
            from app.forge_m2m_protocol import validate
        v = validate("roadmap_item", data)
    except Exception:  # noqa: BLE001 - la validation ne casse jamais l'ecriture
        return ""
    if v.get("code") == "M2M_OK":
        return ""
    msg = "roadmap_item invalide (%s) : %s" % (key, "; ".join(v.get("violations") or [v.get("code", "?")]))
    if __import__("os").environ.get("NOKIDO_ROADMAP_SCHEMA", "").lower() == "enforce":
        return msg
    __import__("logging").getLogger(__name__).warning("OBSERVATION %s", msg)
    return ""


async def apply_fact(zone: str, fact: str, *, category: str = "", trust: float = 0.5,
                     key: Optional[str] = None, source: str = "unknown",
                     ring: int = 4) -> dict:
    """Write-funnel : ACL par ring, puis UPSERT sérialisé (single-writer).

    Retourne {ok, zone, key, trust} ou {error}. La clé est déterministe (hash du
    fait) si non fournie → idempotence via PRIMARY KEY(zone,key).
    """
    zone = (zone or "").strip()
    if not zone:
        return {"error": "zone requise"}
    if not fact:
        return {"error": "fact requis"}
    if zone == ZONE_GO_OWNER:
        return {"error": "ACL: zone 'go_owner' reservee a l'owner (ordre go-accorder, tray) ; aucun agent n'y ecrit"}
    need = _ZONE_WRITE_RING.get(zone, _DEFAULT_WRITE_RING)
    if int(ring) > need:
        return {"error": f"ACL: zone '{zone}' exige ring<={need}, appelant ring={ring}"}
    k = key or _fact_key(fact, category or "")
    if (category or "") == "roadmap":
        refus_schema = _valider_roadmap_item(fact, k)
        if refus_schema:
            return {"error": refus_schema}
    refus = await asyncio.to_thread(_garde_clos, zone, k, fact, category or "")
    if refus:
        return {"error": refus}
    async with _lock():  # un seul writer à la fois → pas de "database is locked"
        await asyncio.to_thread(_write_fact, zone, k, fact, category or "",
                                float(trust), source or "unknown")
    # Journal d'intention UNIFIE (audit-trail SSoT, forge_intention_journal) — guarded,
    # ne casse JAMAIS l'ecriture. Chaque fait blackboard = une intention tracee.
    try:
        from nokido_agent.app import forge_intention_journal as _ij
        _ij.record(agent=source or "unknown", intent_type="blackboard_write",
                   target=f"{zone}/{k}", payload={"category": category, "trust": float(trust)},
                   decision="validated")
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_swarm_blackboard.py', 237, exc_info=True)
    return {"ok": True, "zone": zone, "key": k, "trust": float(trust)}


# Taches posees par apply_fact_sync sur une boucle deja active : la reference forte
# empeche le ramasse-miettes de les detruire avant la fin de l'ecriture.
_TACHES_FOND: set = set()


def apply_fact_sync(zone: str, fact: str, **kw: Any) -> dict:
    """`apply_fact` depuis du code SYNCHRONE, qu'une boucle asyncio tourne ou non.

    `propose_fact` n'a jamais existe dans ce module : deux appelants synchrones
    (forge_comm_watch, forge_presence) l'importaient et l'ImportError tombait dans leur
    except -- aucun de leurs faits n'a jamais atteint le tableau noir (851 avertissements
    de comm_watch le 2026-10-01). Les memes parametres que `apply_fact`, `ring` compris :
    discovered_facts exige ring<=2, le defaut 4 rend {"error": "ACL..."} sans exception.

    Sans boucle (script, daemon) : asyncio.run, le resultat revient tel quel.
    Dans une boucle (hub, gate) : asyncio.run leverait RuntimeError, et une ecriture
    synchrone figerait la boucle -- la tache est posee sur la boucle courante (meme verrou
    que les autres ecritures du hub) et le retour est {"ok": None, "planifie": True} :
    DEMANDE, pas ATTEINT. Un refus ulterieur est ecrit sur stderr, jamais avale.
    """
    try:
        boucle = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(apply_fact(zone, fact, **kw))
    tache = boucle.create_task(apply_fact(zone, fact, **kw))
    _TACHES_FOND.add(tache)
    tache.add_done_callback(_fin_tache_fond)
    return {"ok": None, "planifie": True, "zone": zone}


def _fin_tache_fond(tache: "asyncio.Task") -> None:
    _TACHES_FOND.discard(tache)
    if tache.cancelled():
        r: Any = {"error": "tache annulee avant l'ecriture"}
    elif tache.exception() is not None:
        e = tache.exception()
        r = {"error": f"{type(e).__name__}: {e}"}
    else:
        r = tache.result()
    if not (r or {}).get("ok"):
        print(f"[blackboard] fait planifie NON ecrit : {str(r)[:200]}", file=sys.stderr, flush=True)


def read_zone(zone: str, *, category: Optional[str] = None,
              min_trust: Optional[float] = None, limit: int = 200,
              key: Optional[str] = None, key_prefix: Optional[str] = None) -> list[dict]:
    """Lecture condensée d'UNE zone (anti lost-in-the-middle).

    `key` (exacte) ou `key_prefix` ciblent un fait : sans eux, une zone de plus de
    `limit` faits ne rendait que les plus recents et un fait ancien paraissait
    ABSENT (defaut mesure le 25/10 : constat homeostat illisible au tableau noir).
    """
    zone = (zone or "").strip()
    if not zone:
        return []
    q = ("SELECT key,value,category,trust,worker_id,updated_at "
         "FROM swarm_blackboard WHERE zone=?")
    args: list[Any] = [zone]
    if category:
        q += " AND category=?"
        args.append(category)
    if min_trust is not None:
        q += " AND trust>=?"
        args.append(float(min_trust))
    if key:
        q += " AND key=?"
        args.append(str(key))
    elif key_prefix:
        # Bornes de plage plutot que LIKE : les jokers '%' '_' d'une cle restent litteraux.
        q += " AND key>=? AND key<?"
        args.extend([str(key_prefix), str(key_prefix) + "\U0010ffff"])
    q += " ORDER BY updated_at DESC LIMIT ?"
    args.append(int(limit))
    c = _conn()
    try:
        rows = c.execute(q, args).fetchall()
    finally:
        c.close()
    now = time.time()

    def _epoch(v) -> float:
        """`updated_at` en epoch, quelle que soit sa forme stockee.

        ZONE MORTE MESUREE (2026-07-26) : cinq faits ecrits le 2026-07-05 portent
        un horodatage TEXTE ISO au lieu d'un flottant. `now - r[5]` levait alors
        TypeError et faisait echouer la lecture de la zone ENTIERE ; comme
        l'appelant (`forge_ssot_maintainer._read_arch_rules`) enveloppe tout dans
        un `except`, le domaine `rules` du SSoT ne contenait plus qu'une erreur
        -- silencieusement, depuis trois semaines. Cinq lignes mal typees
        aveuglaient 412 faits.
        On REPARE LE LECTEUR plutot que de reecrire l'historique : les donnees
        anciennes restent intactes et lisibles. Illisible malgre tout -> age 0,
        donc trust plein : on n'invente pas une vetuste qu'on ne sait pas mesurer.
        """
        if isinstance(v, (int, float)):
            return float(v)
        try:
            from datetime import datetime as _dt

            return _dt.fromisoformat(str(v)).timestamp()
        except Exception:  # noqa: BLE001
            return now

    # trust EFFECTIF = trust stocké × décroissance exponentielle (demi-vie 7j).
    # Non destructif : trust brut conservé en DB, le decay est calculé au read.
    out = []
    for r in rows:
        _ts = _epoch(r[5])
        out.append(
            {"key": r[0], "value": r[1], "category": r[2], "trust": r[3],
             "effective_trust": round((r[3] or 0.0) * (0.5 ** ((now - _ts) / _TRUST_HALFLIFE_S)), 3),
             "age_days": round((now - _ts) / 86400, 2),
             "worker_id": r[4], "updated_at": r[5]}
        )
    return out


def list_zones() -> list[dict]:
    c = _conn()
    try:
        rows = c.execute(
            "SELECT zone, COUNT(*), MAX(updated_at) FROM swarm_blackboard "
            "GROUP BY zone ORDER BY 3 DESC"
        ).fetchall()
    finally:
        c.close()
    return [{"zone": r[0], "facts": r[1], "last_update": r[2]} for r in rows]


def gc(zone: str | None = None, max_age_days: float | None = None,
       min_trust: float | None = None) -> dict:
    """Purge ciblée (manuelle/daemon) : par zone, âge (jours), et/ou trust mini.
    L'auto-prune à l'écriture borne déjà les zones ; gc = nettoyage explicite."""
    cond: list[str] = []
    args: list = []
    if zone:
        cond.append("zone=?"); args.append(zone)
    if max_age_days is not None:
        cond.append("updated_at < ?"); args.append(time.time() - max_age_days * 86400)
    if min_trust is not None:
        cond.append("trust < ?"); args.append(float(min_trust))
    if not cond:
        return {"deleted": 0, "note": "aucun critère"}
    if zone in _ZONES_PERENNES:
        return {"deleted": 0, "note": "zone perenne (%s) : jamais purgee, clore par marqueur" % zone}
    # Sans zone explicite, la purge par age ou confiance epargne les zones de gouvernance (incident du 2026-10-13).
    cond.append("zone NOT IN (%s)" % ",".join("?" * len(_ZONES_PERENNES)))
    args.extend(sorted(_ZONES_PERENNES))
    c = _conn()
    try:
        before = c.execute("SELECT COUNT(*) FROM swarm_blackboard").fetchone()[0]
        c.execute("DELETE FROM swarm_blackboard WHERE " + " AND ".join(cond), args)
        after = c.execute("SELECT COUNT(*) FROM swarm_blackboard").fetchone()[0]
    finally:
        c.close()
    return {"deleted": before - after}


# ── Board des DIRECTIONS de recherche (décision owner 26/11, construit 29/11) ─────────────────────────────────────
# NR tests/nr/test_board_directions_cycle_de_vie_nr.py. Décidé le 26/11 (fiche_evolution_agentique_colonies) et jamais
# construit : la colonie n'avait aucun organe pour dire quelle direction est ouverte, prise, stagnante ou morte.
# Zone du tableau noir (PAS une 2e mémoire) ; seule la PUBLICATION est privée (filtre au point de publication).
# Chaque mise à jour est un compare-and-set ATOMIQUE entre processus (BEGIN IMMEDIATE) : le verrou asyncio
# d'apply_fact est local à un processus et ne suffit pas à un claim exclusif entre exécuteurs.
ZONE_DIRECTIONS = "directions"
DIRECTION_PATIENCE = 5          # évaluations sans amélioration avant la mort (owner 26/11)
DIRECTION_SEUIL_STAGNE = 3      # à partir de 3 : `stagne` (signal au pilote, la direction vit encore)
_RING_DIRECTIONS = 2
_ZONE_WRITE_RING.setdefault(ZONE_DIRECTIONS, _RING_DIRECTIONS)


def _resultat_verifie(res: dict) -> bool:
    """Seule une mesure du JUGE, admissible, chiffrée, compte. Refusé / erreur / non jugé = jamais une découverte."""
    return (isinstance(res, dict) and res.get("statut") == "VALEUR" and res.get("admissible") is True
            and isinstance(res.get("cycles"), (int, float)))


def _direction_cas(did: str, ring: int, source: str, transform) -> dict:
    """Lecture-modification-écriture atomique d'une direction. `transform(d)` rend (d_nouveau | None, extra)."""
    if int(ring) > _RING_DIRECTIONS:
        return {"error": f"ACL: zone '{ZONE_DIRECTIONS}' exige ring<={_RING_DIRECTIONS}, appelant ring={ring}"}
    c = _conn()
    nouveau, d = None, None
    try:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT value FROM swarm_blackboard WHERE zone=? AND key=?", (ZONE_DIRECTIONS, did)).fetchone()
        d = json.loads(row[0]) if row else None
        nouveau, extra = transform(d)
        if nouveau is not None:
            c.execute(
                "INSERT INTO swarm_blackboard(zone,key,value,category,trust,worker_id,updated_at) VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(zone,key) DO UPDATE SET value=excluded.value, category=excluded.category, "
                "trust=excluded.trust, worker_id=excluded.worker_id, updated_at=excluded.updated_at",
                (ZONE_DIRECTIONS, did, json.dumps(nouveau, ensure_ascii=False), "direction", 0.9, source, time.time()))
        c.execute("COMMIT")
    except Exception:
        try:
            c.execute("ROLLBACK")
        except Exception:  # noqa: BLE001 - transaction déjà close
            __import__("logging").getLogger(__name__).debug("rollback sans transaction", exc_info=True)
        raise
    finally:
        c.close()
    out = dict(nouveau if nouveau is not None else (d or {}))
    out.update(extra or {})
    return out


def _transition(d: dict, vers: str, raison: str) -> None:
    if d.get("etat") != vers:
        d.setdefault("historique", []).append({"ts": time.time(), "de": d.get("etat"), "vers": vers, "raison": raison})
        d["etat"] = vers


def direction_lire(did: str) -> Optional[dict]:
    rows = read_zone(ZONE_DIRECTIONS, key=did, limit=1)
    return json.loads(rows[0]["value"]) if rows else None


def direction_ouvrir(did: str, titre: str, hypothese: str, *, provenance: str, identite: str,
                     mission: str = "takehome", ring: int = 4) -> dict:
    """Ouvre une direction (état `ouverte`). Une direction existante n'est jamais écrasée."""
    def t(d):
        if d is not None:
            return None, {"error": f"direction '{did}' existe deja (etat {d.get('etat')})"}
        n = {"id": did, "mission": mission, "titre": titre, "hypothese": hypothese, "provenance": provenance,
             "identite_auteur": identite, "etat": None, "claim": None, "sans_amelioration": 0, "meilleur": None,
             "historique": [], "tentatives": []}
        _transition(n, "ouverte", "ouverture")
        return n, {}
    return _direction_cas(did, ring, identite, t)


def direction_claim(did: str, agent: str, *, ring: int = 4) -> dict:
    """Claim EXCLUSIF : une seule identité travaille une direction ; une direction morte ne se reprend pas."""
    def t(d):
        if d is None:
            return None, {"refus": "DIRECTION_INCONNUE"}
        if d["etat"] == "morte":
            return None, {"refus": "DIRECTION_MORTE"}
        if d.get("claim") and d["claim"] != agent:
            return None, {"refus": "CLAIM_EXCLUSIF"}
        d["claim"] = agent
        if d["etat"] == "ouverte":
            _transition(d, "en_cours", f"claim {agent}")
        return d, {}
    return _direction_cas(did, ring, agent, t)


def direction_liberer(did: str, agent: str, *, raison: str = "liberation", ring: int = 4) -> dict:
    """Le détenteur libère son claim. 29/11 (owner, NR test_direction_liberer_nr) : le PILOTE (ring <= 1) libère aussi
    le claim d'AUTRUI — vague LAT job_6dd16b81365c, 3 directions tenues par des fournisseurs en échec sans tentative
    jugée — avec un motif obligatoire, l'historique nommant qui libère le claim de qui (CONTROL ≠ OWNERSHIP : dit)."""
    def t(d):
        if d is None or not d.get("claim"):
            return None, {"refus": "SANS_CLAIM"}
        detenteur = d.get("claim")
        motif = raison
        if detenteur != agent:
            if int(ring) > 1:
                return None, {"refus": "SANS_CLAIM"}
            if not str(raison or "").strip():
                return None, {"refus": "MOTIF_REQUIS"}
            motif = "claim %s libere par %s (pilote) : %s" % (detenteur, agent, str(raison).strip())
        d["claim"] = None
        if d["etat"] == "en_cours":
            _transition(d, "ouverte", motif)
        return d, {}
    return _direction_cas(did, ring, agent, t)


def direction_evaluer(did: str, agent: str, resultat: dict, *, preuve: str = "", ring: int = 4) -> dict:
    """Enregistre une évaluation. Amélioration = mesure VÉRIFIÉE strictement meilleure (cycles plus bas) ; sinon la
    patience se consomme : `stagne` à DIRECTION_SEUIL_STAGNE, `morte` à DIRECTION_PATIENCE (claim libéré)."""
    def t(d):
        if d is None:
            return None, {"refus": "DIRECTION_INCONNUE"}
        if d.get("claim") != agent:
            return None, {"refus": "SANS_CLAIM"}
        if d["etat"] == "morte":
            return None, {"refus": "DIRECTION_MORTE"}
        verifie = _resultat_verifie(resultat)
        best = (d.get("meilleur") or {}).get("cycles")
        ameliore = verifie and (best is None or resultat["cycles"] < best)
        d.setdefault("tentatives", []).append({"ts": time.time(), "agent": agent, "verifie": verifie,
                                               "ameliore": ameliore, "preuve": preuve,
                                               "resultat": {k: resultat.get(k) for k in ("statut", "cycles", "admissible")}})
        if ameliore:
            d["meilleur"] = {"cycles": resultat["cycles"], "preuve": preuve, "ts": time.time()}
            d["sans_amelioration"] = 0
            _transition(d, "en_cours", f"amelioration {resultat['cycles']}")
        else:
            d["sans_amelioration"] = int(d.get("sans_amelioration", 0)) + 1
            n = d["sans_amelioration"]
            if n >= DIRECTION_PATIENCE:
                d["claim"] = None
                _transition(d, "morte", f"patience epuisee ({n} sans amelioration)")
            elif n >= DIRECTION_SEUIL_STAGNE:
                _transition(d, "stagne", f"{n} sans amelioration")
        return d, {}
    return _direction_cas(did, ring, agent, t)


def decider_relance(
    direction: dict,
    historique: list,
    *,
    patience: int = DIRECTION_PATIENCE,
    seuil_stagne: int = DIRECTION_SEUIL_STAGNE,
) -> dict:
    """Fonction pure de décision de relance à partir de l'état du tableau noir.

    Ne produit aucun effet de bord et ne modifie jamais `direction` ni `historique`.
    Seuils par défaut = constantes du tableau noir (consigne exp P1 lot 2, point 3) ; pivot à
    min(patience, seuil_stagne). Direction NEUVE (`ouverte`, ou `en_cours` sans compteur) -> continuer, pas ILLISIBLE.
    """
    if not isinstance(direction, dict) or not isinstance(historique, (list, tuple)):
        return {"action": "continuer", "raison": "ILLISIBLE: direction ou historique invalide", "axe_suivant": None}
    etat = direction.get("etat")
    if not isinstance(etat, str) or not etat.strip():
        return {"action": "continuer", "raison": "ILLISIBLE: etat absent ou invalide", "axe_suivant": None}
    if etat not in {"ouverte", "en_cours", "stagne", "morte"}:
        return {"action": "continuer", "raison": f"ILLISIBLE: etat inconnu ({etat})", "axe_suivant": None}

    if isinstance(patience, bool) or isinstance(seuil_stagne, bool):
        return {"action": "continuer", "raison": "ILLISIBLE: seuil non entier", "axe_suivant": None}
    try:
        patience_int = int(patience)
        seuil_stagne_int = int(seuil_stagne)
    except (TypeError, ValueError):
        return {"action": "continuer", "raison": "ILLISIBLE: seuil non entier", "axe_suivant": None}
    if patience_int <= 0 or seuil_stagne_int <= 0:
        return {"action": "continuer", "raison": "ILLISIBLE: patience ou seuil invalide", "axe_suivant": None}

    brut_compteur = direction.get("sans_amelioration")
    if brut_compteur is None:
        if etat in {"ouverte", "en_cours"}:
            return {"action": "continuer", "raison": f"direction neuve ({etat})", "axe_suivant": None}
        sans_amelioration = 0
    else:
        if isinstance(brut_compteur, bool):
            return {"action": "continuer", "raison": "ILLISIBLE: compteur non entier", "axe_suivant": None}
        try:
            sans_amelioration = int(brut_compteur)
        except (TypeError, ValueError):
            return {"action": "continuer", "raison": "ILLISIBLE: compteur non entier", "axe_suivant": None}
        if sans_amelioration < 0:
            return {"action": "continuer", "raison": "ILLISIBLE: compteur negatif", "axe_suivant": None}

    axe_suivant = direction.get("axe_suivant")
    if not isinstance(axe_suivant, str) or not axe_suivant.strip():
        axe_suivant = None

    if etat == "morte":
        return {"action": "pivoter", "raison": "direction morte", "axe_suivant": axe_suivant}
    if etat == "ouverte":
        return {"action": "continuer", "raison": "direction ouverte", "axe_suivant": None}

    seuil_pivot = min(patience_int, seuil_stagne_int)
    if etat == "stagne" or sans_amelioration >= seuil_pivot:
        return {
            "action": "pivoter",
            "raison": f"stagnation ({sans_amelioration}/{seuil_pivot} sans amelioration)",
            "axe_suivant": axe_suivant,
        }
    if sans_amelioration == 0:
        return {"action": "continuer", "raison": "progression recente", "axe_suivant": None}
    seuil_consolider = max(1, min(seuil_pivot - 1, max(2, patience_int // 2)))
    if sans_amelioration >= seuil_consolider:
        return {
            "action": "consolider",
            "raison": f"palier intermediaire ({sans_amelioration}/{seuil_pivot} sans amelioration)",
            "axe_suivant": None,
        }
    return {
        "action": "reflechir",
        "raison": f"ralentissement ({sans_amelioration}/{seuil_pivot} sans amelioration)",
        "axe_suivant": None,
    }


def _selftest() -> int:
    global _ZONE_MAX_FACTS
    init_db()

    async def _checks():
        ok = await apply_fact(
            "discovered_facts", "API changed: UserEvent->SystemEvent",
            category="api", trust=0.9, source="tester", ring=2)
        reject = await apply_fact("mission", "tentative non autorisée", ring=3)
        again = await apply_fact(
            "discovered_facts", "API changed: UserEvent->SystemEvent",
            category="api", trust=0.9, source="tester", ring=2)
        for i in range(25):  # déborde le cap → teste l'auto-prune
            await apply_fact("scratch", f"fact numero {i}", category="t", ring=3)
        return ok, reject, again

    _ZONE_MAX_FACTS = 20  # cap abaissé pour le test
    try:
        ok, reject, again = asyncio.run(_checks())
        scratch = read_zone("scratch", limit=1000)
    finally:
        _ZONE_MAX_FACTS = 300

    assert ok.get("ok"), ok
    assert "error" in reject and "ACL" in reject["error"], reject
    assert ok["key"] == again["key"], (ok, again)  # idempotent
    assert len(scratch) <= 20, f"auto-prune cap KO: {len(scratch)}"

    rows = read_zone("discovered_facts", category="api")
    assert any("UserEvent" in r["value"] for r in rows), rows
    dup = [r for r in rows if r["key"] == ok["key"]]
    assert len(dup) == 1, f"idempotence cassée: {len(dup)} copies"

    g = gc(zone="scratch")
    print("SELFTEST OK", json.dumps(
        {"wrote": ok, "acl_reject": reject["error"], "scratch_capped": len(scratch),
         "gc_scratch_deleted": g, "zones": list_zones()}, ensure_ascii=False))
    return 0


# init idempotent à l'import (côté hub) — CREATE IF NOT EXISTS, coût négligeable.
# Best-effort : un contexte sans droits d'écriture ne doit pas casser l'import.
try:
    init_db()
except Exception:
    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_swarm_blackboard.py', 431, exc_info=True)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    print(__doc__)

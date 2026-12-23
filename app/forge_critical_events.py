"""
forge_critical_events.py — Append-only SQLite log for events qui doivent
survivre a un restart hub.

Phase 12 (2026-05-24). Nokido accepte la perte d'events SSE/pub-sub
volatiles sur restart hub (local-first, restart <5s). EXCEPTION : events
de classe 'critical' (quarantine, cve_detected, security_breach,
adrenaline>=0.9, cortisol>=0.9) doivent persister sur disque pour que
le sentinel au boot suivant puisse les consulter et re-armer.

Schema SQLite (sandbox/critical_events.db) :
    id INTEGER PK AUTOINCREMENT
    ts REAL                  -- unix seconds
    kind TEXT                -- 'hormone' | 'quarantine' | 'cve' | 'security_breach' ...
    severity TEXT            -- 'warn' | 'error' | 'critical'
    payload TEXT             -- JSON serialise
    processed_at REAL        -- NULL si pas encore consomme par un sentinel

API :
    persist(kind, severity, payload) -> id
    unprocessed(limit=100) -> list[dict]
    mark_processed(ids: list[int]) -> int
    purge_older_than(days=7) -> int    # nettoyage routine NREM3 (glymphatic)
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

logger = logging.getLogger("forge_critical_events")

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "sandbox" / "critical_events.db"
_LOCK = threading.Lock()
_INITIALIZED = False


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(str(DB_PATH), timeout=5.0)
    c.row_factory = sqlite3.Row
    return c


def _init_db() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    with _LOCK:
        if _INITIALIZED:
            return
        with _conn() as c:
            # Phase 22 (2026-05-24) durabilite : synchronous=FULL force fsync sur
            # chaque commit. Cout = ~10ms par insert. Pour events critiques
            # survie-restart, vaut largement le coup vs perte sur power loss.
            c.execute("PRAGMA synchronous=FULL")
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("""
                CREATE TABLE IF NOT EXISTS forge_critical_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    kind TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    processed_at REAL
                )
            """)
            c.execute("""
                CREATE INDEX IF NOT EXISTS idx_unprocessed
                ON forge_critical_events(processed_at, ts)
                WHERE processed_at IS NULL
            """)
            c.execute("""
                CREATE INDEX IF NOT EXISTS idx_critical_events_dedup
                ON forge_critical_events(kind, severity, payload)
                WHERE processed_at IS NULL
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS alertes_owner (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL, sujet TEXT NOT NULL, gravite TEXT NOT NULL, detail TEXT NOT NULL, emetteur TEXT,
                    vu_demarrage REAL, vu_tray REAL
                )
            """)
            c.execute("CREATE TABLE IF NOT EXISTS alertes_etat (sujet TEXT PRIMARY KEY, dernier_ts REAL NOT NULL, gravite TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS alertes_flaps (jour TEXT NOT NULL, service TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (jour, service))")
            _migrer_alertes(c)
        _INITIALIZED = True


# Colonnes ajoutees APRES la creation des bases en service. `CREATE TABLE IF NOT EXISTS` ne touche jamais une table
# existante (revue refusee de 41d1105d7 : « no such column » en production) : chaque colonne passe par ALTER TABLE,
# idempotent (PRAGMA table_info d'abord ; « duplicate column » d'un processus concurrent = deja fait).
_COLONNES_ALERTES = (("resolu_ts", "REAL"), ("resolution", "TEXT"))


def _migrer_alertes(c: sqlite3.Connection) -> None:
    presentes = {r[1] for r in c.execute("PRAGMA table_info(alertes_owner)")}
    for nom, typ in _COLONNES_ALERTES:
        if nom in presentes:
            continue
        try:
            c.execute("ALTER TABLE alertes_owner ADD COLUMN %s %s" % (nom, typ))
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise
    # Cloture par sujet : index partiel sur les seules alertes ouvertes (cree APRES la colonne qu'il cite).
    c.execute("CREATE INDEX IF NOT EXISTS idx_alertes_owner_ouvertes ON alertes_owner(sujet) WHERE resolu_ts IS NULL")


def backup(suffix: str | None = None) -> dict[str, Any]:
    """Phase 22 — backup rotatif. SQLite .backup() API = consistent snapshot
    pendant que la DB est utilisee (pas un cp brut qui risque corruption).
    Retourne {ok, path, size_mb}."""
    import time as _t

    try:
        _init_db()
        suffix = suffix or _t.strftime("%Y%m%d")
        bak_path = DB_PATH.parent / f"critical_events.bak.{suffix}.db"
        with _conn() as src:
            bak = sqlite3.connect(str(bak_path), timeout=10.0)
            try:
                src.backup(bak)
            finally:
                bak.close()
        sz = bak_path.stat().st_size
        return {"ok": True, "path": str(bak_path), "size_mb": round(sz / 1024 / 1024, 2)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:200]}


def rotate_backups(keep_last: int = 7) -> int:
    """Garde les keep_last backups les plus recents, supprime les anciens."""
    try:
        baks = sorted(DB_PATH.parent.glob("critical_events.bak.*.db"))
        if len(baks) <= keep_last:
            return 0
        removed = 0
        for old in baks[:-keep_last]:
            try:
                old.unlink()
                removed += 1
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_critical_events.py', 124, exc_info=True)
        return removed
    except Exception:
        return 0


# 18/11 (contradiction ChatGPT ring 2, verifiee) : la nociception ne s'habitue pas -- une gravite critique est toujours
# evaluee a plein. Decision owner 18/11 (option 1) : HIGH aussi -- pas de preuve de resolution, pas d'habituation
# (processed_at = consomme ; 97,6 % des recurrences apres consommation). NR tests/nr/test_amygdale_habituation_consequences_nr.py
_SEVERITES_SANS_HABITUATION = frozenset({"HIGH", "CRITICAL", "FATAL", "EMERGENCY"})


def _incident_ouvert(kind: str, avant_id: int) -> bool:
    """Un evenement ANTERIEUR du meme genre est-il encore non CONSOMME par une sentinelle (processed_at NULL) ?
    Illisible -> True : le doute ne range jamais du cote calme (constitution du 05/09).
    LIMITE CONNUE (contradiction ChatGPT 18/11) : consomme != resolu (ACCEPTED != ACHIEVED) -- aucun champ ne dit
    qu'un incident est RESOLU ; un incident consomme mais persistant redevient habituable. Mesure par le rejeu
    (docs/rapports/amygdale_replay_seuils_20261118.md : recurrences d'un genre apres consommation)."""
    try:
        borne = int(avant_id or 0) or 2 ** 62
        with _conn() as c:
            r = c.execute("SELECT 1 FROM forge_critical_events WHERE kind=? AND processed_at IS NULL AND id<? LIMIT 1",
                          (kind, borne)).fetchone()
        return r is not None
    except Exception:  # noqa: BLE001
        return True


def _cle_habituation(kind: str, severity: str, row_id: int):
    """Cle d'habituation, ou None (aucune). Habituation = stimulus repete SANS consequence : jamais tant que le meme
    genre reste non consomme (sensibilisation), jamais pour une gravite critique ; la gravite fait partie de la cle.
    Consomme n'est pas resolu : voir `_incident_ouvert`."""
    if str(severity or "").strip().upper() in _SEVERITES_SANS_HABITUATION:
        return None
    if _incident_ouvert(kind, row_id):
        return None
    return "%s|%s" % (kind, str(severity or "").strip().lower())


def _plancher_par_gravite(gravite: str) -> float | None:
    """Plancher de salience voie haute selon la gravite : critical/fatal/emergency -> 1.0, high -> 0.6, autre -> None."""
    g = str(gravite or "").strip().lower()
    if g in ("critical", "fatal", "emergency"):
        return 1.0
    if g == "high":
        return 0.6
    return None


def _voie_haute_amygdale(kind: str, severity: str, payload: dict, row_id: int = 0) -> None:
    """VOIE HAUTE (cortex -> amygdale, LeDoux) : l'evenement deja TRAITE et NOMME par le corps est evalue, payload
    deja expurge (DLP), plancher plus haut que la voie basse, HABITUATION par genre ET gravite, seulement pour une
    repetition sans consequence (`_cle_habituation`).

    18/11 (B1c, owner) : capteur de couplage = 0 emission de threat_salience, jamais ; l'amygdale n'etait raccordee
    a aucun parcours vivant. Ne leve jamais, et APRES l'ecriture : l'evaluation affective ne perd jamais un evenement."""
    try:
        from nokido_agent.app import forge_amygdala as _am

        _am.appraise_and_publish("%s %s %s" % (kind, severity, json.dumps(payload, default=str)[:600]),
                                 floor=0.6, source="critical_events",
                                 habituation=_cle_habituation(kind, severity, row_id),
                                 plancher_salience=_plancher_par_gravite(severity))
    except Exception as e:  # noqa: BLE001
        logger.debug("[critical_events] amygdale indisponible (%s) : evenement garde, non evalue", type(e).__name__)


def persist(kind: str, severity: str, payload: dict | None = None) -> int:
    """Append event. Returns row id. Never raises (fail-safe)."""
    try:
        _init_db()
        payload = dict(payload or {})
        # DLP log Tier 1 : scrub PII/secrets du payload incident avant persist
        try:
            from nokido_agent.app.forge_semantic_firewall import redact_for_log as _scrub

            payload = _scrub(payload)
        except Exception as e:  # noqa: BLE001
            import logging as _lg

            # CONTOURNEMENT DE PROTECTION DES DONNEES. Si le scrub echoue, le payload
            # part en base TEL QUEL : PII et secrets compris. Le silence faisait
            # passer un incident non expurge pour un incident expurge.
            _lg.getLogger(__name__).error(
                "[critical_events] scrub DLP IMPOSSIBLE (%s: %s) — le payload est "
                "persiste NON EXPURGE | consequence: cet enregistrement peut contenir "
                "des donnees personnelles ou des secrets, le traiter comme sensible",
                type(e).__name__, str(e)[:100])
        if "trace_id" not in payload:
            try:
                from nokido_agent.app.forge_trace_context import get_trace_id

                payload["trace_id"] = get_trace_id()
            except Exception as e:  # noqa: BLE001
                import logging as _lg

                _lg.getLogger(__name__).warning(
                    "[critical_events] trace_id absent (%s: %s) | consequence: cet "
                    "evenement ne pourra pas etre rattache a la chaine d'appels qui "
                    "l'a produit", type(e).__name__, str(e)[:90])
        payload_json = json.dumps(payload, sort_keys=True, default=str)
        with _conn() as c:
            existing = c.execute(
                "SELECT id FROM forge_critical_events "
                "WHERE kind = ? AND severity = ? AND processed_at IS NULL AND payload = ? "
                "LIMIT 1",
                (kind, severity, payload_json),
            ).fetchone()
            nouveau = existing is None
            if nouveau:
                cur = c.execute(
                    "INSERT INTO forge_critical_events (ts, kind, severity, payload) VALUES (?, ?, ?, ?)",
                    (time.time(), kind, severity, payload_json),
                )
                row_id = cur.lastrowid
            else:
                row_id = existing[0]
        # E-004 : un incident EST un evenement ; la repetition dedupliquee ici reste un fait au journal.
        journaliser(kind, "forge_critical_events", {"incident_id": row_id, "severity": severity})
        if not nouveau:
            return row_id
        logger.info("persist kind=%s severity=%s id=%s", kind, severity, row_id)
        _voie_haute_amygdale(kind, severity, payload, row_id or 0)
        return row_id or 0
    except Exception as exc:
        logger.error("persist fail (event lost): %s", exc)
        return 0


# --- E-004 (matrice bus du corps, 16/12) : journal d'evenements du corps ---------------------------------------
# Distinct de la file d'incidents ci-dessus : append-only, SANS dedup, SANS amygdale, jamais purge par
# purge_older_than ; `seq` (id autoincrement) est l'ordre durable. Enveloppe : docs/gouvernance/MATRICE_BUS_CORPS §4.
EPISTEMIQUES = frozenset({"OBSERVATION", "HYPOTHESIS", "PROOF", "DECISION"})
_JOURNAL_PRET: str | None = None  # chemin de la base ou la table existe ; DB_PATH redirige (tests) = a refaire


def _init_journal() -> None:
    """Initialisation propre au journal : un processus deja vivant a `_INITIALIZED` vrai sans la table."""
    global _JOURNAL_PRET
    if _JOURNAL_PRET == str(DB_PATH):
        return
    _init_db()
    with _LOCK:
        if _JOURNAL_PRET == str(DB_PATH):
            return
        with _conn() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS journal_corps (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    ts TEXT NOT NULL,
                    ts_unix REAL NOT NULL,
                    kind TEXT NOT NULL,
                    producer TEXT NOT NULL,
                    execution_id TEXT,
                    parent_execution_id TEXT,
                    target_id TEXT,
                    spec_sha TEXT,
                    epistemic TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_journal_corps_kind ON journal_corps(kind, seq)")
            # E-006 : evenement CONDUIT depuis une source afferente (ex. tasks.db:task_transitions) -- la cle
            # (source, source_seq) rend le relais idempotent, meme a plusieurs relais concurrents.
            cols = {r[1] for r in c.execute("PRAGMA table_info(journal_corps)")}
            if "source" not in cols:
                c.execute("ALTER TABLE journal_corps ADD COLUMN source TEXT")
            if "source_seq" not in cols:
                c.execute("ALTER TABLE journal_corps ADD COLUMN source_seq INTEGER")
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_journal_corps_source "
                      "ON journal_corps(source, source_seq) WHERE source IS NOT NULL")
            # BUS-T10 : magasin du canal STATE (derniere valeur par cle), table soeur du journal.
            c.execute("CREATE TABLE IF NOT EXISTS etat_corps (organe TEXT NOT NULL, nom TEXT NOT NULL, "
                      "ver INTEGER NOT NULL, ts_unix REAL NOT NULL, epistemic TEXT NOT NULL, payload TEXT NOT NULL, "
                      "PRIMARY KEY (organe, nom))")
        _JOURNAL_PRET = str(DB_PATH)


def curseur_source(source: str) -> int:
    """Plus grand `source_seq` deja conduit depuis `source` (0 si aucun) : lu par l'index (source, source_seq)."""
    _init_journal()
    with _conn() as c:
        row = c.execute("SELECT MAX(source_seq) FROM journal_corps WHERE source = ?", (source,)).fetchone()
    return int(row[0] or 0)


def journaliser(
    kind: str,
    producer: str,
    payload: dict | None = None,
    *,
    execution_id: str | None = None,
    parent_execution_id: str | None = None,
    target_id: str | None = None,
    spec_sha: str | None = None,
    epistemic: str = "OBSERVATION",
    source: str | None = None,
    source_seq: int | None = None,
) -> int:
    """Ajoute un evenement au journal du corps et rend son `seq` (0 si l'ecriture a echoue, journalise).

    Entree invalide (kind/producer vides, epistemic hors liste blanche) : ValueError -- erreur d'appelant, jamais
    avalee. Par defaut `OBSERVATION` : un rendu de LLM n'est jamais une preuve par son seul transport.
    """
    if not isinstance(kind, str) or not kind.strip():
        raise ValueError("journaliser : kind vide")
    if not isinstance(producer, str) or not producer.strip():
        raise ValueError("journaliser : producer vide")
    if epistemic not in EPISTEMIQUES:
        raise ValueError(f"journaliser : epistemic hors liste blanche {sorted(EPISTEMIQUES)}")
    try:
        _init_journal()
        corps = dict(payload or {})
        try:
            from nokido_agent.app.forge_semantic_firewall import redact_for_log as _scrub

            corps = _scrub(corps)
        except Exception as e:  # noqa: BLE001
            logger.error("[journal_corps] scrub DLP IMPOSSIBLE (%s) -- evenement persiste NON EXPURGE, "
                         "le traiter comme sensible", type(e).__name__)
        maintenant = datetime.now(timezone.utc)
        with _conn() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO journal_corps (event_id, ts, ts_unix, kind, producer, execution_id, "
                "parent_execution_id, target_id, spec_sha, epistemic, payload, source, source_seq) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (str(uuid.uuid4()), maintenant.isoformat(), maintenant.timestamp(), kind, producer, execution_id,
                 parent_execution_id, target_id, spec_sha, epistemic,
                 json.dumps(corps, sort_keys=True, default=str, ensure_ascii=False), source, source_seq),
            )
            if cur.rowcount == 0 and source is not None:  # deja conduit : rendre le seq existant, jamais un doublon
                row = c.execute("SELECT seq FROM journal_corps WHERE source = ? AND source_seq = ?",
                                (source, source_seq)).fetchone()
                return int(row[0]) if row else 0
            return cur.lastrowid or 0
    except Exception as exc:  # noqa: BLE001
        logger.error("[journal_corps] evenement PERDU kind=%s producer=%s : %s", kind, producer, exc)
        return 0


def purger_journal(jours: int = 90) -> int:
    """Retention PROPRE au journal (cycle NREM3, forge_glymphatic_gc) : l'historique vit plus que les incidents
    traites (7 j) sans croitre sans fin. Rend le nombre de lignes retirees ; 0 et journalise en cas d'echec."""
    try:
        _init_journal()
        with _conn() as c:
            cur = c.execute("DELETE FROM journal_corps WHERE ts_unix < ?", (time.time() - int(jours) * 86400,))
            return cur.rowcount or 0
    except Exception as exc:  # noqa: BLE001
        logger.error("[journal_corps] purge impossible : %s", exc)
        return 0


# --- BUS-C01 (matrice bus §8quater ; docs/gouvernance/CONCEPTION_BUS_C01_ADMISSION_2026-12-16.md) -----------------
# Admission UNIQUE d'un evenement de SURFACE au journal (racine dorsale). `journaliser` direct reste reserve aux
# organes internes. Bloquante d'emblee : aucune voie fail-open heritee de LAFORGE_M2M_MODE.
CANAUX_BUS = frozenset({"EVENTS", "STATE", "CONTROL", "TELEMETRY"})
# Support reel au 16/12 : EVENTS -> journal_corps. STATE (magasin a derniere valeur BUS-T10), CONTROL (transport) et
# TELEMETRY (ephemere, ne doit pas inonder le journal) n'ont pas encore de support : refus DIT, jamais un faux ACK.
CANAUX_RACCORDES = frozenset({"EVENTS", "STATE"})  # STATE : magasin etat_corps (BUS-T10)
KINDS_FIABLES = frozenset({"CLAIM", "SPEC_REF", "NEED_LEDGER", "NEED_GROUND", "GROUND_RESULT", "REPLAN_HOP",
                           "DECISION", "TACHE_TRANSITION", "LEDGER_SHA_CHANGED", "ACK", "CANCEL",
                           "PROPOSITION", "FACT_PROPOSED", "PREUVE_NR", "LEDGER"})
# BUS-T03 : liste BLANCHE des kinds ephemeres (seul ce qui est declare ici peut voyager en datagramme/telemetrie).
# CHARGE_CPU : mesure de charge (deja employee par le NR d'admission C01 sur TELEMETRY).
KINDS_EPHEMERES = frozenset({"EPHEMERE", "HEARTBEAT", "METRIC", "TELEMETRY_SAMPLE", "CHARGE_CPU"})


def trame_ndjson(evenement: dict) -> bytes:
    """BUS-T02 : UNE trame NDJSON par evenement -- JCS RFC 8785, une ligne, LF final.

    Fonction unique : tout adaptateur de transport emet ces octets sans les retoucher. La canonisation reste celle
    du registre (meme empreinte que l'enveloppe M2M), importee paresseusement pour ne pas charger le registre a
    l'import du bus. Livraison AGY (4db54d439/6737598b1), deplacee ici depuis le registre a la relecture.
    """
    try:
        from nokido_agent.app.forge_mcp_registry import canonique_rfc8785
    except ImportError:  # lance depuis la racine du depot
        from app.forge_mcp_registry import canonique_rfc8785
    return canonique_rfc8785(evenement) + b"\n"


def adaptateur_stdio(evenement: dict, flux) -> bytes:
    """Emet la trame telle quelle sur un flux binaire (ex. sys.stdout.buffer)."""
    trame = trame_ndjson(evenement)
    flux.write(trame)
    return trame


def adaptateur_http(evenement: dict, ecrire) -> bytes:
    """Emet la trame telle quelle comme corps ou morceau HTTP via `ecrire(bytes)`."""
    trame = trame_ndjson(evenement)
    ecrire(trame)
    return trame
CHAMPS_RESERVES = ("producer", "seq", "event_id", "ts", "epistemic", "source", "source_seq")
CHAMPS_ADMIS = frozenset({"kind", "channel", "payload", "execution_id", "parent_execution_id", "target_id",
                          "spec_sha", "ver"})  # ver : STATE seulement
# Ring maximal admis par canal, echelle IntegrityRing (app/forge_integrity.py L120-125 : MASTER -1, SYSTEM 0, DEV 1,
# TRUSTED 2, COLLAB 3, UNTRUSTED 4). EVENTS/STATE = COLLAB, comme la RBAC de l'outil `event` (forge_mcp_rbac) ;
# CONTROL = DEV (CONTROL != OWNERSHIP) ; TELEMETRY = toute surface identifiee.
RING_MAX_PAR_CANAL = {"EVENTS": 3, "STATE": 3, "CONTROL": 1, "TELEMETRY": 4}


def _refus(code: str, motif: str) -> dict:
    return {"ack": False, "code": code, "motif": motif}


def admettre(enveloppe: Any, identite: Any) -> dict:
    """Admet un evenement de surface : {"ack": True, "seq": n} ou {"ack": False, "code", "motif"}. Ne leve jamais.

    `identite` = identite PROUVEE par le transport ({"nom", "ring", "llm"}), jamais lue dans le message.
    """
    if not isinstance(identite, dict) or not isinstance(identite.get("nom"), str) or not identite["nom"].strip() \
            or not isinstance(identite.get("ring"), int) or isinstance(identite.get("ring"), bool):
        return _refus("BUS_ERR_IDENTITE", "identite non prouvee (nom et ring entier requis)")
    if not isinstance(enveloppe, dict):
        return _refus("BUS_ERR_SCHEMA", "enveloppe non objet")
    for champ in CHAMPS_RESERVES:
        if champ in enveloppe:
            return _refus("BUS_ERR_CHAMP_INTERDIT", champ)
    inconnus = sorted(set(enveloppe) - CHAMPS_ADMIS)
    if inconnus:
        return _refus("BUS_ERR_SCHEMA", "champ inconnu : " + ", ".join(inconnus))
    kind, canal, payload = enveloppe.get("kind"), enveloppe.get("channel"), enveloppe.get("payload", {})
    if not isinstance(kind, str) or not kind.strip():
        return _refus("BUS_ERR_SCHEMA", "kind vide")
    if not isinstance(payload, dict):
        return _refus("BUS_ERR_SCHEMA", "payload non objet")
    if canal not in CANAUX_BUS:
        return _refus("BUS_ERR_CANAL", f"canal hors liste {sorted(CANAUX_BUS)}")
    if "ver" in enveloppe and canal != "STATE":
        return _refus("BUS_ERR_SCHEMA", "ver reserve au canal STATE")
    if canal == "TELEMETRY" and kind in KINDS_FIABLES:  # BUS-T08 : la telemetrie n'usurpe jamais un fait fiable
        return _refus("BUS_ERR_KIND_FIABLE_TELEMETRY", kind)
    if canal == "TELEMETRY" and kind not in KINDS_EPHEMERES:  # BUS-T03 : kind inconnu jamais range ephemere
        return _refus("BUS_ERR_KIND_INCONNU_DATAGRAMME", kind)
    if identite["ring"] > RING_MAX_PAR_CANAL[canal]:
        return _refus("BUS_ERR_RING", f"ring {identite['ring']} > {RING_MAX_PAR_CANAL[canal]} pour {canal}")
    if canal == "STATE":
        return _admettre_state(enveloppe, identite)
    if canal not in CANAUX_RACCORDES:
        return _refus("BUS_ERR_CANAL_NON_RACCORDE", f"{canal} sans support reel (voir matrice BUS-T10/T07)")
    seq = journaliser(kind, identite["nom"], payload,
                      execution_id=enveloppe.get("execution_id"),
                      parent_execution_id=enveloppe.get("parent_execution_id"),
                      target_id=enveloppe.get("target_id"), spec_sha=enveloppe.get("spec_sha"),
                      epistemic="HYPOTHESIS" if identite.get("llm") else "OBSERVATION")
    if not seq:
        return _refus("BUS_ERR_JOURNAL", "ecriture du journal perdue")
    return {"ack": True, "seq": seq}


def _admettre_state(enveloppe: dict, identite: dict) -> dict:
    """BUS-T10 : ecrit la derniere valeur de (organe prouve, kind) si `ver` depasse la version courante.

    R2 rejet atomique (UPDATE conditionnel) ; R5/R7 ni cloture ni battement sur STATE ; R6 un changement de valeur
    emet STATE_CHANGED sur EVENTS (metadonnee seule), une valeur identique ou un rejet n'emettent rien."""
    kind, ver = enveloppe["kind"], enveloppe.get("ver")
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        return _refus("BUS_ERR_SCHEMA", "ver entier >= 1 requis sur STATE")
    if kind in KINDS_FIABLES or kind.lower().startswith(("heartbeat", "pouls")):
        return _refus("BUS_ERR_STATE_KIND", f"{kind} : ni cloture ni battement sur STATE (R5/R7)")
    organe = identite["nom"]
    epistemic = "HYPOTHESIS" if identite.get("llm") else "OBSERVATION"
    corps = dict(enveloppe.get("payload") or {})
    try:
        from nokido_agent.app.forge_semantic_firewall import redact_for_log as _scrub

        corps = _scrub(corps)
    except Exception as e:  # noqa: BLE001
        logger.error("[etat_corps] scrub DLP IMPOSSIBLE (%s) -- etat persiste NON EXPURGE", type(e).__name__)
    valeur = json.dumps(corps, sort_keys=True, default=str, ensure_ascii=False)
    try:
        _init_journal()
        with _conn() as c:
            row = c.execute("SELECT ver, payload FROM etat_corps WHERE organe = ? AND nom = ?",
                            (organe, kind)).fetchone()
            if row is not None and ver <= int(row[0]):
                return _refus("BUS_ERR_STATE_VERSION_ANCIENNE", f"ver {ver} <= {int(row[0])}")
            cur = c.execute(
                "INSERT INTO etat_corps (organe, nom, ver, ts_unix, epistemic, payload) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(organe, nom) DO UPDATE SET ver = excluded.ver, ts_unix = excluded.ts_unix, "
                "epistemic = excluded.epistemic, payload = excluded.payload WHERE excluded.ver > etat_corps.ver",
                (organe, kind, ver, time.time(), epistemic, valeur))
            if cur.rowcount == 0:
                return _refus("BUS_ERR_STATE_VERSION_ANCIENNE", "version depassee entre-temps")
            change = row is None or row[1] != valeur
    except Exception as exc:  # noqa: BLE001
        logger.error("[etat_corps] etat PERDU %s/%s : %s", organe, kind, exc)
        return _refus("BUS_ERR_JOURNAL", "ecriture de l'etat perdue")
    seq = None
    if change:
        seq = journaliser("STATE_CHANGED", organe, {"nom": kind, "ver": ver}, target_id=kind,
                          epistemic=epistemic) or None
        if seq is None:
            logger.warning("[etat_corps] STATE_CHANGED %s/%s v%s NON emis (R6)", organe, kind, ver)
    return {"ack": True, "ver": ver, "seq": seq}


def purger_etats(jours: int = 90) -> int:
    """Retention d'etat_corps (garde firehose) : retire les cles muettes depuis plus de `jours` -- un organe disparu,
    comme les noeuds froids de `edges`. Une cle vive n'est jamais touchee. La purge est DITE au journal (STATE_PURGE,
    nombre de cles) : un etat retire n'est pas un etat qui n'a jamais existe. Rend le nombre retire."""
    try:
        _init_journal()
        with _conn() as c:
            n = c.execute("DELETE FROM etat_corps WHERE ts_unix < ?", (time.time() - jours * 86400,)).rowcount
    except Exception as exc:  # noqa: BLE001
        logger.error("[etat_corps] purge IMPOSSIBLE : %s", exc)
        return 0
    if n:
        journaliser("STATE_PURGE", "forge_critical_events", {"n": n, "jours": jours})
    return n


def etat_snapshot(stale_s: float = 600.0) -> dict:
    """BUS-T10 R3/R4 : toutes les cles STATE + le seq courant du journal (reprise : snapshot, puis deltas EVENTS
    apres ce seq). Age porte, fraicheur FRAIS|STALE -- jamais DEAD : un etat perime n'est pas une mort."""
    _init_journal()
    with _conn() as c:
        seq = c.execute("SELECT MAX(seq) FROM journal_corps").fetchone()[0] or 0
        rows = c.execute("SELECT organe, nom, ver, ts_unix, epistemic, payload FROM etat_corps "
                         "ORDER BY organe, nom").fetchall()
    maintenant = time.time()
    etats = []
    for organe, nom, ver, ts_u, ep, pl in rows:
        try:
            valeur, lisible = json.loads(pl), True
        except Exception:  # noqa: BLE001 - muet-ok : rendu explicitement (lisible=False)
            valeur, lisible = None, False
        age = max(0.0, maintenant - float(ts_u))
        etats.append({"organe": organe, "nom": nom, "ver": int(ver), "ts_unix": float(ts_u), "age_s": age,
                      "fraicheur": "STALE" if age >= stale_s else "FRAIS", "epistemic": ep,
                      "payload": valeur, "lisible": lisible})
    return {"seq": int(seq), "etats": etats}


def admettre_depuis_hub(args: dict, agent: Any, ring: Any) -> str:
    """Outil hub `event` avec `channel` : identite = (agent, ring) du DISPATCH du hub, prouvee par le transport ;
    une surface MCP est un client LLM -> HYPOTHESIS. Rend l'ACK {ack, seq} ou le refus, en JSON."""
    # Champs de TRANSPORT du hub, pas du message (essai reel 16/12 : refuses en BUS_ERR_SCHEMA) : `action`,
    # `explanation` (contrat de tout outil), `_br_*` (pont). Tout AUTRE champ inconnu reste refuse par admettre.
    # NR : tests/nr/test_event_hub_champs_transport_nr.py
    enveloppe = {k: v for k, v in (args or {}).items()
                 if k not in ("action", "explanation") and not str(k).startswith("_br_")}
    # Essai reel post-restart 2 (16/12) : un client MCP au schema en cache envoie `payload` en CHAINE JSON. On ne
    # decode qu'un OBJET JSON ; toute autre chaine reste telle quelle et sera refusee par admettre (payload non objet).
    if isinstance(enveloppe.get("payload"), str):
        try:
            _decode = json.loads(enveloppe["payload"])
        except ValueError:
            _decode = None
        if isinstance(_decode, dict):
            enveloppe["payload"] = _decode
    ring_prouve = ring if isinstance(ring, int) and not isinstance(ring, bool) else None
    return json.dumps(admettre(enveloppe, {"nom": agent, "ring": None if ring_prouve is None else int(ring_prouve),
                                           "llm": True}), ensure_ascii=False, default=str)


def historique_depuis_hub(args: dict) -> str:
    """Outil hub `event` action=history avec `channel` : relecture du journal par seq (reprise apres le dernier ACK)."""
    args = args or {}
    if args.get("channel") == "STATE":  # BUS-T10 : reprise = snapshot + seq, puis deltas EVENTS apres ce seq
        return json.dumps({"canal": "STATE", **etat_snapshot()}, ensure_ascii=False, default=str)
    if args.get("channel") not in CANAUX_RACCORDES:
        return json.dumps({"etat": "NON_RACCORDE", "canal": args.get("channel"),
                           "raccordes": sorted(CANAUX_RACCORDES)}, ensure_ascii=False)
    try:
        apres = int(args.get("apres_seq") or 0)
        limite = min(max(int(args.get("limit") or 100), 1), 500)
    except (TypeError, ValueError):
        return json.dumps({"etat": "ILLISIBLE", "raison": "apres_seq ou limit invalide"}, ensure_ascii=False)
    evs = lire_journal(apres_seq=apres, limit=limite, kind=args.get("kind") or None)
    return json.dumps({"canal": args.get("channel"), "evenements": evs}, ensure_ascii=False, default=str)


def lire_journal(apres_seq: int = 0, limit: int = 100, kind: str | None = None) -> list[dict[str, Any]]:
    """Evenements de `seq` > apres_seq, ordre croissant ; `kind` filtre DANS la requete (index kind, seq)."""
    _init_journal()
    sql = ("SELECT seq, event_id, ts, kind, producer, execution_id, parent_execution_id, target_id, spec_sha, "
           "epistemic, payload FROM journal_corps WHERE seq > ?")
    args: list[Any] = [int(apres_seq)]
    if kind is not None:
        sql += " AND kind = ?"
        args.append(kind)
    sql += " ORDER BY seq ASC LIMIT ?"
    args.append(max(0, int(limit)))
    with _conn() as c:
        rows = c.execute(sql, args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["payload"] = json.loads(d["payload"])
        out.append(d)
    return out


_CURSEUR_PORTE = "porte_thalamique"
_SEUIL_PORTE = 0.4


def _amygdale_porte():
    """Module amygdale (appraise, _habituer) ; seam de test."""
    try:
        from nokido_agent.app import forge_amygdala as _am
    except Exception:  # noqa: BLE001
        import forge_amygdala as _am  # type: ignore
    return _am


def _lire_curseur_porte(c) -> int:
    c.execute("CREATE TABLE IF NOT EXISTS curseurs (nom TEXT PRIMARY KEY, seq INTEGER NOT NULL)")
    # Revue 16/12 : ce qui monte reste visible une fenetre, pour TOUS les lecteurs du percept (pas consomme).
    c.execute("CREATE TABLE IF NOT EXISTS porte_montes (seq INTEGER PRIMARY KEY, saillance REAL NOT NULL, "
              "ts_unix REAL NOT NULL)")
    r = c.execute("SELECT seq FROM curseurs WHERE nom = ?", (_CURSEUR_PORTE,)).fetchone()
    return int(r[0]) if r else 0


FACTEUR_SOMMEIL = 0.5  # BUS-C03 : en sommeil, la saillance non-alarme est attenuee (journal inchange)


def monter_vers_cognition(limite: int = 200, *, sommeil: bool = False) -> list[dict[str, Any]]:
    """PORTE THALAMIQUE (BUS-C03) : rend les evenements du journal qui PASSENT vers la cognition, chacun avec sa
    `saillance` et son `epistemic` intact. Alarme critical/fatal/emergency : toujours, jamais habituee. Sinon
    saillance = max(appraise, plancher) x habituation, au-dessus du seuil. Le curseur (`curseurs.porte_thalamique`)
    avance au dernier seq EXAMINE, APRES traitement : une exception le laisse inchange. Ne decide rien, n'ecrit
    que le curseur ; le journal garde tout."""
    _init_journal()
    with _conn() as c:
        curseur = _lire_curseur_porte(c)
    evts = lire_journal(apres_seq=curseur, limit=limite)
    if not evts:
        return []
    am = _amygdale_porte()
    montes: list[dict[str, Any]] = []
    for e in evts:
        p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        grav = str(p.get("severity") or p.get("gravite") or p.get("severite") or "").strip()
        plancher = _plancher_par_gravite(grav)
        if grav.upper() in ("CRITICAL", "FATAL", "EMERGENCY"):
            saillance = 1.0
        else:
            texte = "%s %s %s" % (e["kind"], grav, json.dumps(p, default=str)[:600])
            s = float(am.appraise(texte).salience)
            if plancher is not None:
                s = max(s, plancher)
            cle = _cle_habituation(e["kind"], grav, int(e["seq"]))
            if cle:
                s *= float(am._habituer(cle))
            if sommeil:
                s *= FACTEUR_SOMMEIL  # attenue le routage seulement ; l'alarme (ci-dessus) passe toujours
            saillance = round(s, 3)
            if saillance < _SEUIL_PORTE and not (not sommeil and plancher is not None and plancher >= 0.6):
                continue
        montes.append({**e, "saillance": saillance})
    dernier = int(evts[-1]["seq"])
    maintenant = time.time()
    with _conn() as c:
        c.executemany("INSERT OR REPLACE INTO porte_montes (seq, saillance, ts_unix) VALUES (?, ?, ?)",
                      [(int(m["seq"]), float(m["saillance"]), maintenant) for m in montes])
        c.execute("DELETE FROM porte_montes WHERE ts_unix < ?", (maintenant - _RETENTION_MONTES_S,))
        c.execute("INSERT INTO curseurs (nom, seq) VALUES (?, ?) "
                  "ON CONFLICT(nom) DO UPDATE SET seq = excluded.seq", (_CURSEUR_PORTE, dernier))
    return montes


_RETENTION_MONTES_S = 3600.0


def graines_porte(graph: dict, montes: list[dict[str, Any]]) -> dict[str, Any]:
    """Graines PPR (reseau de saillance) = evenements montes : {target_id (sinon producer): saillance max}.
    Une cible absente du graphe n'est pas inventee (ppr_multi rend UNKNOWN/PARTIAL). Ne decide rien."""
    try:
        from nokido_agent.app.forge_graph_ppr import ppr_multi
    except Exception:  # noqa: BLE001
        from forge_graph_ppr import ppr_multi  # type: ignore
    graines: dict[str, float] = {}
    for m in montes:
        cible = m.get("target_id") or m.get("producer")
        if cible:
            graines[str(cible)] = max(graines.get(str(cible), 0.0), float(m.get("saillance") or 0.0))
    return ppr_multi(graph, graines)


def montes_recents(fenetre_s: float = 900.0, limite: int = 8) -> list[dict[str, Any]]:
    """Ce que la porte a fait monter depuis `fenetre_s`, plus recent d'abord, avec sa saillance. LECTURE seule :
    plusieurs lecteurs du percept voient la meme chose (la porte, elle, n'avance qu'une fois). Le journal garde tout."""
    _init_journal()
    with _conn() as c:
        _lire_curseur_porte(c)
        rows = c.execute("SELECT seq, saillance FROM porte_montes WHERE ts_unix >= ? ORDER BY seq DESC LIMIT ?",
                         (time.time() - fenetre_s, max(1, int(limite)))).fetchall()
    out = []
    for seq, saillance in rows:
        (e,) = lire_journal(apres_seq=int(seq) - 1, limit=1) or [None]
        if e is not None and int(e["seq"]) == int(seq):
            out.append({**e, "saillance": float(saillance)})
    return out


def unprocessed(limit: int = 100, sauf_severites: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Plus anciens d'abord. `sauf_severites` filtre DANS la requete : filtrer apres coup
    laisserait des evenements ecartes occuper la fenetre `limit` devant une vraie panne."""
    try:
        _init_db()
        sauf = tuple(sauf_severites)
        filtre = (" AND severity NOT IN (%s)" % ",".join("?" * len(sauf))) if sauf else ""
        with _conn() as c:
            rows = c.execute(
                "SELECT id, ts, kind, severity, payload FROM forge_critical_events "
                "WHERE processed_at IS NULL" + filtre + " ORDER BY id ASC LIMIT ?",
                (*sauf, int(limit)),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            try:
                payload = json.loads(r["payload"])
            except Exception:
                payload = {"_raw": r["payload"][:200]}
            out.append(
                {
                    "id": r["id"],
                    "ts": r["ts"],
                    "kind": r["kind"],
                    "severity": r["severity"],
                    "payload": payload,
                }
            )
        return out
    except Exception as exc:
        logger.error("unprocessed fail: %s", exc)
        return []


def mark_processed(ids: list[int]) -> int:
    if not ids:
        return 0
    try:
        _init_db()
        now = time.time()
        with _conn() as c:
            cur = c.executemany(
                "UPDATE forge_critical_events SET processed_at = ? WHERE id = ?",
                [(now, int(i)) for i in ids],
            )
            return cur.rowcount or 0
    except Exception as exc:
        logger.error("mark_processed fail: %s", exc)
        return 0


def purge_older_than(days: int = 7) -> int:
    try:
        _init_db()
        cutoff = time.time() - days * 86400
        with _conn() as c:
            cur = c.execute(
                "DELETE FROM forge_critical_events WHERE processed_at IS NOT NULL AND ts < ?",
                (cutoff,),
            )
            return cur.rowcount or 0
    except Exception as exc:
        logger.error("purge fail: %s", exc)
        return 0


# Alertes destinees a l'owner (choix du 4/11, sur volume mesure). COAGULATION et ORGAN_PULSE appelaient notify sans
# destinataire : ~480 NEED_HUMAN_APPROVAL par jour finissaient dans EVENTBUS_ARCHIVE pendant que l'emetteur journalisait
# « delivree ». Ici : resume quotidien des flaps, hors flap une alerte par sujet avec 24 h de silence, soit ~4 par jour.
_GRAVITE_RANG = {"info": 0, "warn": 1, "error": 2, "high": 2, "critical": 3}
_SILENCE_ALERTE_S = 86400.0
_SURFACES = {"demarrage": "vu_demarrage", "tray": "vu_tray"}


def _jour(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(t))


def _rang(gravite: str) -> int:
    return _GRAVITE_RANG.get(str(gravite).lower(), 1)


def _resumer_flaps(c: sqlite3.Connection, maintenant: float) -> None:
    """Un jour termine devient UNE alerte : le nombre de services et les plus instables. Les evenements restent en base."""
    lignes = c.execute("SELECT jour, service, n FROM alertes_flaps WHERE jour < ? ORDER BY jour, n DESC", (_jour(maintenant),)).fetchall()
    jours: dict = {}
    for r in lignes:
        jours.setdefault(r["jour"], []).append((r["service"], r["n"]))
    for jour, services in jours.items():
        noms = ", ".join("%s (%d)" % s for s in services[:12])
        reste = len(services) - 12
        detail = "%d services ont flappe le %s : %s%s" % (len(services), jour, noms, " et %d autres" % reste if reste > 0 else "")
        c.execute("INSERT INTO alertes_owner (ts, sujet, gravite, detail, emetteur) VALUES (?, ?, 'warn', ?, 'COAGULATION')",
                  (maintenant, "flaps:%s" % jour, detail))
        c.execute("DELETE FROM alertes_flaps WHERE jour = ?", (jour,))


def alerter_owner(sujet: str, gravite: str, detail: str, emetteur: str = "?", maintenant: float | None = None) -> str:
    """Rend emise | silence | regroupee | echec, et ne leve jamais : l'appelant journalise ce qui s'est vraiment passe.
    Une gravite qui monte est un changement d'etat : elle passe le silence."""
    t = time.time() if maintenant is None else float(maintenant)
    sujet, c = str(sujet), None
    try:
        _init_db()
        c = _conn()
        with c:
            if "flap:" in sujet:
                service = sujet.split("flap:", 1)[1][:80]
                c.execute("INSERT INTO alertes_flaps (jour, service, n) VALUES (?, ?, 1) "
                          "ON CONFLICT (jour, service) DO UPDATE SET n = n + 1", (_jour(t), service))
                _resumer_flaps(c, t)
                return "regroupee"
            _resumer_flaps(c, t)
            prec = c.execute("SELECT dernier_ts, gravite FROM alertes_etat WHERE sujet = ?", (sujet,)).fetchone()
            if prec and t - prec["dernier_ts"] < _SILENCE_ALERTE_S and _rang(gravite) <= _rang(prec["gravite"]):
                return "silence"
            try:
                from nokido_agent.app.forge_semantic_firewall import redact_for_log as _scrub

                detail = _scrub({"detail": str(detail)})["detail"]
            except Exception as e:  # noqa: BLE001
                logger.error("[alertes] scrub DLP impossible (%s) : detail remplace, jamais stocke non expurge", type(e).__name__)
                detail = "detail non expurge, voir critical_events"
            c.execute("INSERT INTO alertes_owner (ts, sujet, gravite, detail, emetteur) VALUES (?, ?, ?, ?, ?)",
                      (t, sujet, str(gravite), str(detail)[:500], str(emetteur)))
            c.execute("INSERT INTO alertes_etat (sujet, dernier_ts, gravite) VALUES (?, ?, ?) "
                      "ON CONFLICT (sujet) DO UPDATE SET dernier_ts = excluded.dernier_ts, gravite = excluded.gravite",
                      (sujet, t, str(gravite)))
        return "emise"
    except Exception as exc:  # noqa: BLE001
        logger.error("[alertes] alerte PERDUE (%s: %s) : %s", type(exc).__name__, str(exc)[:120], sujet)
        return "echec"
    finally:
        if c is not None:
            c.close()


def resoudre_alerte(sujet: str, raison: str, emetteur: str = "?", maintenant: float | None = None,
                    sous_sujets: bool = False) -> int:
    """Clot les alertes OUVERTES de ce SUJET (jamais par id : un sujet est l'etat surveille, un id une emission).
    `sous_sujets` clot aussi « sujet:… » (ex. organ_pulse:heartbeat:ram). Une alerte resolue n'est plus montree ni au
    tray ni a Claude (alertes_en_attente, alertes_recentes). L'etat de silence du sujet est oublie : une nouvelle panne
    est un nouvel etat et realerte aussitot. Rend le nombre d'alertes closes ; -1 si la base est illisible (ne leve pas)."""
    t = time.time() if maintenant is None else float(maintenant)
    sujet, c = str(sujet), None
    filtre, args = "sujet = ?", [sujet]
    if sous_sujets:
        prefixe = sujet + ":"
        filtre, args = "(sujet = ? OR substr(sujet, 1, ?) = ?)", [sujet, len(prefixe), prefixe]
    motif = ("%s (%s)" % (str(raison), str(emetteur)))[:300]
    try:
        _init_db()
        c = _conn()
        with c:
            n = c.execute("UPDATE alertes_owner SET resolu_ts = ?, resolution = ? WHERE resolu_ts IS NULL AND " + filtre,
                          (t, motif, *args)).rowcount
            c.execute("DELETE FROM alertes_etat WHERE " + filtre, tuple(args))
        if n:
            logger.info("[alertes] %d alerte(s) %s RESOLUE(S) : %s", n, sujet, motif)
        return n or 0
    except Exception as exc:  # noqa: BLE001
        logger.error("[alertes] resolution IMPOSSIBLE (%s: %s) : %s reste ouverte", type(exc).__name__, str(exc)[:120], sujet)
        return -1
    finally:
        if c is not None:
            c.close()


def alertes_recentes(limit: int = 20, gravite_min: str = "info") -> dict[str, Any]:
    """Alertes OUVERTES les plus recentes, pour tout client : n'ecrit RIEN, ni `vu_*` ni resume de flaps (seule la
    migration de schema, idempotente) ; ce qui est coupe se compte, les resolues aussi."""
    try:
        _init_db()   # premier lecteur possible du processus (hub action=alertes) : base ancienne -> colonne ajoutee
        c = _conn()
        try:
            lignes = c.execute("SELECT id, ts, sujet, gravite, detail, emetteur FROM alertes_owner "
                               "WHERE resolu_ts IS NULL ORDER BY id DESC").fetchall()
            resolues = c.execute("SELECT COUNT(*) FROM alertes_owner WHERE resolu_ts IS NOT NULL").fetchone()[0]
        finally:
            c.close()
    except sqlite3.Error as exc:
        return {"etat": "ILLISIBLE", "raison": f"{type(exc).__name__}: {str(exc)[:120]}"}
    filtrees = [dict(r) for r in lignes if _rang(r["gravite"]) >= _rang(gravite_min)]
    borne = max(1, min(int(limit), 100))
    return {"etat": "OK", "total": len(filtrees), "coupees": max(0, len(filtrees) - borne), "resolues": resolues,
            "alertes": filtrees[:borne]}


def alertes_en_attente(surface: str, gravite_min: str = "info", limit: int = 20, maintenant: float | None = None) -> list[dict[str, Any]]:
    """Alertes non encore montrees a cette surface. Une surface inconnue leve : la colonne vient de cette table fermee."""
    if surface not in _SURFACES:
        raise ValueError("surface inconnue : %s" % surface)
    t = time.time() if maintenant is None else float(maintenant)
    _init_db()
    c = _conn()
    try:
        with c:
            _resumer_flaps(c, t)
        lignes = c.execute("SELECT id, ts, sujet, gravite, detail, emetteur FROM alertes_owner "
                           "WHERE %s IS NULL AND resolu_ts IS NULL ORDER BY id" % _SURFACES[surface]).fetchall()
    finally:
        c.close()
    return [dict(r) for r in lignes if _rang(r["gravite"]) >= _rang(gravite_min)][:int(limit)]


def marquer_vues(ids: list[int], surface: str, maintenant: float | None = None) -> None:
    if surface not in _SURFACES:
        raise ValueError("surface inconnue : %s" % surface)
    t = time.time() if maintenant is None else float(maintenant)
    c = _conn()
    try:
        with c:
            c.executemany("UPDATE alertes_owner SET %s = ? WHERE id = ?" % _SURFACES[surface], [(t, int(i)) for i in ids])
    finally:
        c.close()


def purger_alertes(jours: int = 30, maintenant: float | None = None) -> int:
    """Retire les alertes anciennes deja vues par les surfaces qui les concernent. Une alerte jamais vue n'est jamais purgee.
    Le tray ne montre que high et critical : un `warn` n'attend donc pas sa lecture. Rend le nombre d'alertes retirees."""
    coupure = (time.time() if maintenant is None else float(maintenant)) - int(jours) * 86400
    try:
        _init_db()
        c = _conn()
        try:
            with c:
                # Une alerte RESOLUE n'attend plus aucune lecture : purgeable meme jamais vue.
                n = c.execute("DELETE FROM alertes_owner WHERE ts < ? AND (resolu_ts IS NOT NULL OR (vu_demarrage IS NOT NULL "
                              "AND (vu_tray IS NOT NULL OR gravite NOT IN ('high', 'error', 'critical'))))", (coupure,)).rowcount
                c.execute("DELETE FROM alertes_etat WHERE dernier_ts < ?", (coupure,))
            return n or 0
        finally:
            c.close()
    except Exception as exc:  # noqa: BLE001
        logger.error("[alertes] purge impossible (%s: %s)", type(exc).__name__, str(exc)[:120])
        return 0


def stats() -> dict[str, Any]:
    try:
        _init_db()
        with _conn() as c:
            total = c.execute("SELECT COUNT(*) FROM forge_critical_events").fetchone()[0]
            unproc = c.execute("SELECT COUNT(*) FROM forge_critical_events WHERE processed_at IS NULL").fetchone()[0]
            by_kind = c.execute("SELECT kind, COUNT(*) FROM forge_critical_events GROUP BY kind").fetchall()
        return {
            "db_path": str(DB_PATH),
            "total": total,
            "unprocessed": unproc,
            "by_kind": {r[0]: r[1] for r in by_kind},
        }
    except Exception as exc:
        return {"error": str(exc)[:200]}


if __name__ == "__main__":
    print(json.dumps(stats(), indent=2))


# --- BUS-E01 / E02 / E04 (lot L4, liaison edge) -------------------------------------------------------------------
# L'edge est un RELAIS : il emet des trames NDJSON (`trame_ndjson`, jamais une seconde serialisation) que le PC
# admet par `admettre`. L'identite vient du JETON DE NOEUD verifie ici, jamais d'un champ du message.
# Frontiere testable : la socket TCP initiee par l'edge et la machine edge reelle ne sont PAS livrees (reste E01).
KINDS_CLOTURE_HUB = frozenset({"TACHE_TRANSITION", "CLOTURE", "TASK_DONE", "TASK_CLOSED"})  # BUS-E02
LIMITES_EDGE = {"rss_octets": 512 * 1024 * 1024, "disque_octets": 2 * 1024 ** 3}  # BUS-E04 (SHOULD), defaut


def identite_noeud(jeton: Any, registre: Any) -> Any:
    """Jeton de noeud -> {"nom","ring","llm":False} ou None. `registre` = {nom: {"sha256": hex, "ring": int}}
    (le registre vient du coffre, jamais en clair). Ne leve jamais."""
    import hashlib
    import hmac
    if not isinstance(jeton, str) or not jeton or not isinstance(registre, dict):
        return None
    h = hashlib.sha256(jeton.encode("utf-8")).hexdigest()
    for nom, fiche in registre.items():
        if not isinstance(fiche, dict) or not isinstance(fiche.get("sha256"), str):
            continue
        ring = fiche.get("ring")
        if hmac.compare_digest(h, fiche["sha256"].lower()) and isinstance(ring, int) and not isinstance(ring, bool):
            return {"nom": str(nom), "ring": ring, "llm": False}
    return None


def admettre_edge(trame: Any, jeton: Any, registre: Any) -> dict:
    """BUS-E01/E02 : admet une trame NDJSON venue d'un edge. `producer` = nom du noeud authentifie ; une cloture
    emise par l'edge est refusee (BUS_ERR_CLOTURE_EDGE) : seul le hub clot (tasks.db). Ne leve jamais."""
    identite = identite_noeud(jeton, registre)
    if identite is None:
        return _refus("BUS_ERR_IDENTITE", "jeton de noeud inconnu ou invalide")
    try:
        texte = trame.decode("utf-8") if isinstance(trame, (bytes, bytearray)) else trame
        enveloppe = json.loads(texte)
    except (ValueError, AttributeError):
        return _refus("BUS_ERR_SCHEMA", "trame NDJSON illisible")
    kind = enveloppe.get("kind") if isinstance(enveloppe, dict) else None
    if isinstance(kind, str) and kind in KINDS_CLOTURE_HUB:  # un kind non hachable (liste) ne fait jamais lever
        return _refus("BUS_ERR_CLOTURE_EDGE", kind)
    return admettre(enveloppe, identite)


def budget_edge(mesure: Any, limites: Any = None) -> dict:
    """BUS-E04 : {"ok": bool, "depassements": [...]} . Mesure absente/illisible = depassement (UNKNOWN != OK).
    `mesure` = {"rss_octets", "disque_octets", "modele_lourd": bool}."""
    lim = dict(LIMITES_EDGE, **(limites or {}))
    m = mesure if isinstance(mesure, dict) else {}
    dep = []
    for cle in ("rss_octets", "disque_octets"):
        v = m.get(cle)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            dep.append(f"{cle}:illisible")
        elif v > lim[cle]:
            dep.append(f"{cle}:{int(v)}>{int(lim[cle])}")
    if m.get("modele_lourd") is not False:
        dep.append("modele_lourd")
    return {"ok": not dep, "depassements": dep}

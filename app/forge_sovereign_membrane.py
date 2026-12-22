"""
forge_sovereign_membrane.py — Nokido Engrid v3
================================================
La Membrane Souveraine : couche bidirectionnelle entre le monde interne
(Ryzen — données réelles) et le monde externe (Cloud — données anonymisées).

Tout signal qui traverse la frontière passe par ici, dans les deux sens.

Architecture :
    INTÉRIEUR (réel)  →  wrap()    →  EXTÉRIEUR (alias + bruit metadata)
    EXTÉRIEUR (alias) →  unwrap()  →  INTÉRIEUR (données réelles restituées)

Propriétés garanties :
    - Le Cloud ne voit jamais les IPs, MACs, hostnames, chemins réels
    - Les decoys sont metadata uniquement — jamais dans le prompt
    - Les alias sont persistants par mission (SQLite WAL chiffré)
    - Les tool_calls sont résolus avant exécution
    - Audit trail complet sans jamais stocker le contenu sensible

Intégration Engrid :
    MetaCognitionGate → SovereignMembrane → ModelBackend (cloud)
                                          ↑
                                     NoiseGuardian (réutilisé)
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import hmac
import json
import logging
import os
import re
import secrets as _secrets
import shutil
import sqlite3
import stat
import sys
import time

# DEAD_IMPORT removed: import uuid
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

logger = logging.getLogger(__name__)


# ── Lazy import NoiseGuardian (évite import circulaire) ───────────────────────
# --- Sujets prives (choix owner du 6/11 : classer la tache, pas le modele) --------------------------------------------
# Une seule definition du prive : `forge_git_egress.sujets_prives`, qui ne protegeait que la publication. Mesure du 6/11 :
# 86 appels d'agents OpenCode et Vibe touchaient un mot ou un chemin prive en octobre. `caviarder` n'en fait pas partie :
# c'est une liste de documents publics a nettoyer, pas un sujet.
MASQUE_SUJET = "[SUJET_PRIVE]"
# Liste blanche : tout client LLM hors d'ici est expose. Un demon interne n'envoie rien a un modele et reste hors du filtre.
# 19/11 (decision owner, choix multiple « Lever entierement », informe que ce qui part vers Codex part chez son
# fournisseur) : « codex ne devrait pas avoir de frein sur sujet prive, il est ring 1 aussi ». CODEX rejoint la liste
# blanche et quitte les prefixes exposes. La decision ne vaut QUE pour Codex : NR test_membrane_codex_sans_filtre_nr.
_AGENTS_SANS_FILTRE = frozenset({"CLAUDE", "CLAUDE_HEADLESS", "CLAUDE_API", "ANTIGRAVITY", "AGY", "GEMINI", "CODEX"})
_CLIENTS_OAUTH_CONFIANCE = Path(__file__).resolve().parent.parent / "config" / "oauth_clients_confiance.json"
_CACHE_CLIENTS_CONFIANCE: dict = {"cle": None, "valeur": frozenset()}
_PREFIXES_EXPOSES = ("OPENCODE", "VIBE", "MISTRAL", "CLINE", "COPILOT", "MAMMOUTH", "BRIDGE")
_CACHE_SUJETS: dict = {"cle": None, "valeur": None}
_CACHE_CLIENTS: dict = {"cle": None, "valeur": {}}
_CACHE_IDENTITES: dict = {"cle": None, "valeur": set()}
# 20/11 (owner, choix multiple « Tout le ring 1, sans exception ») : le ring DECLARE au registre fait foi.
_REGISTRE_IDENTITES = Path(__file__).resolve().parent.parent / "config" / "agent_identities.json"
_CACHE_RINGS: dict = {"cle": None, "valeur": {}}


# Choix owner 6/11 : le cloud ne recoit un texte du RAG que si sa PROVENANCE est publique. Liste blanche : conversations,
# memoires, sessions, documents internes et domaine inconnu ne sortent pas. Un motif ne reconnait pas une conversation privee.
DOMAINES_PUBLICS = frozenset({"sdk_gitingest", "ext_repo", "veille_code", "watch_veille", "claude_docs"})


def preparer_pour_cloud(requete, docs, textes, mission="rerank_cloud"):
    """(requete, textes) sous membrane si TOUS les `docs` sont de provenance publique ; None sinon. Panne : None, rien ne sort."""
    try:
        if not docs or any(str((d or {}).get("domain")) not in DOMAINES_PUBLICS for d in docs):
            return None
        m = SovereignMembrane.for_mission(mission)
        return m.wrap_objet(str(requete or "")), m.wrap_objet(list(textes))
    except Exception as exc:  # noqa: BLE001 - voir la docstring
        logger.warning("[membrane] preparation cloud impossible (%s) : rien n'est envoye", type(exc).__name__)
        return None


def _motifs_secrets() -> list:
    """Cles et mots de passe : la definition de `forge_secret_guard`, sans son heuristique de forme (un sha n'est pas un secret)."""
    from nokido_agent.app.forge_secret_guard import _OUTBOUND_PATTERNS
    return [(p, "SECRET") for p, nom in _OUTBOUND_PATTERNS if not str(nom).startswith("Hex-64")]


def _lire_sujets() -> dict:
    from nokido_agent.app.forge_git_egress import sujets_exposition
    return sujets_exposition()


def _cle_sujets():
    from nokido_agent.app.forge_git_egress import SUJETS_PRIVES
    p = Path(SUJETS_PRIVES)
    try:
        st = p.stat()
        return (str(p), st.st_mtime_ns, st.st_size)
    except OSError:  # muet-ok : liste absente (distribution publique) : rien a proteger, le lecteur rend du vide
        return (str(p), 0, 0)


def _sujets_compiles() -> dict:
    """{'mots': motifs refuses dans une consigne, 'masques': mots + retirer, 'chemins': globs}. Relu si la liste change."""
    cle = _cle_sujets()
    if _CACHE_SUJETS["valeur"] is not None and _CACHE_SUJETS["cle"] == cle:
        return _CACHE_SUJETS["valeur"]
    brut = _lire_sujets()
    if not isinstance(brut, dict) or brut.get("erreurs"):
        raise RuntimeError("sujets d'exposition invalides : %s" % (brut.get("erreurs")[:3] if isinstance(brut, dict) else type(brut).__name__))
    mots = [re.compile(m, re.I) for m in brut.get("mots", [])]
    retirer = [re.compile(m, re.I) for m in brut.get("retirer", [])]
    valeur = {"mots": mots, "masques": mots + retirer, "chemins": [str(g).replace("\\", "/") for g in brut.get("chemins", [])]}
    _CACHE_SUJETS.update(cle=cle, valeur=valeur)
    return valeur


def _nom_client_oauth(client_id: str) -> str | None:
    """Nom inscrit d'un client OAuth (`clients.json`), ou None : un client inconnu reste expose."""
    try:
        from nokido_agent.app.forge_oauth_clients import dossier_defaut
        p = Path(dossier_defaut()) / "clients.json"
        cle = p.stat().st_mtime_ns
        if _CACHE_CLIENTS["cle"] != cle:
            d = json.loads(p.read_text(encoding="utf-8"))
            _CACHE_CLIENTS.update(cle=cle, valeur={str(k).casefold(): str((v or {}).get("client_name") or "") for k, v in d.items()})
        return _CACHE_CLIENTS["valeur"].get(str(client_id).casefold())
    except Exception as exc:  # noqa: BLE001 - None = expose : le filtre se ferme, et on le dit
        logger.warning("[membrane] clients OAuth illisibles (%s) : client traite comme expose", type(exc).__name__)
        return None


def _clients_oauth_confiance() -> frozenset[str]:
    """client_ids OAuth de confiance versionnes (`config/oauth_clients_confiance.json`), ou vide (fail-closed)."""
    try:
        p = Path(_CLIENTS_OAUTH_CONFIANCE)
        st = p.stat()
        cle = (str(p), st.st_mtime_ns, st.st_size)
        if _CACHE_CLIENTS_CONFIANCE["cle"] != cle:
            d = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(d, dict) or not isinstance(d.get("client_ids"), list):
                raise ValueError("schema oauth_clients_confiance.json invalide")
            ids = frozenset(
                str(c).strip() for c in d["client_ids"] if isinstance(c, str) and str(c).strip()
            )
            _CACHE_CLIENTS_CONFIANCE.update(cle=cle, valeur=ids)
        return _CACHE_CLIENTS_CONFIANCE["valeur"]
    except Exception as exc:  # noqa: BLE001 - liste absente ou corrompue : fail-closed, clients OAuth exposes
        logger.warning("[membrane] liste OAuth de confiance illisible (%s) : clients OAuth exposes", type(exc).__name__)
        return frozenset()


def _est_interne(nom: str) -> bool:
    """Vrai si le registre declare cette identite comme interne (service, hook). Absente ou illisible : non, elle reste exposee."""
    try:
        p = Path(_REGISTRE_IDENTITES)
        cle = (str(p), p.stat().st_mtime_ns)
        if _CACHE_IDENTITES["cle"] != cle:
            d = json.loads(p.read_text(encoding="utf-8")).get("agents") or {}
            internes = set()
            for k, v in d.items():
                if isinstance(v, dict) and (str(v.get("kind")) in ("service", "hook", "daemon") or str(v.get("surface")) == "internal"):
                    internes.update(str(x).upper() for x in [k, *(v.get("aliases") or [])])
            _CACHE_IDENTITES.update(cle=cle, valeur=internes)
        return str(nom).upper() in _CACHE_IDENTITES["valeur"]
    except Exception as exc:  # noqa: BLE001 - registre illisible : le filtre se ferme, et on le dit
        logger.warning("[membrane] registre des identites illisible (%s) : identite traitee comme exposee", type(exc).__name__)
        return False


def _ring_registre(nom: str) -> int | None:
    """Ring declare au registre pour cette identite (nom ou alias, casse ignoree) ; None si absente ou registre illisible."""
    try:
        p = Path(_REGISTRE_IDENTITES)
        cle = (str(p), p.stat().st_mtime_ns)
        if _CACHE_RINGS["cle"] != cle:
            d = json.loads(p.read_text(encoding="utf-8")).get("agents") or {}
            rings: dict = {}
            for k, v in d.items():
                r = v.get("ring") if isinstance(v, dict) else None
                if isinstance(r, int) and not isinstance(r, bool):
                    for x in [k, *(v.get("aliases") or [])]:
                        rings[str(x).upper()] = r
            _CACHE_RINGS.update(cle=cle, valeur=rings)
        return _CACHE_RINGS["valeur"].get(str(nom).upper())
    except Exception as exc:  # noqa: BLE001 - registre illisible : None, les regles par nom gardent le filtre ferme
        logger.warning("[membrane] rings du registre illisibles (%s) : regles par nom", type(exc).__name__)
        return None


def _ring_ouvert(ring) -> bool:
    return isinstance(ring, int) and not isinstance(ring, bool) and ring <= 1


def agent_expose(agent, ring=None) -> bool:
    """Vrai si les sujets prives doivent etre retenus pour cet agent. Mesure du 6/11 : `read` et `rag` s'ouvrent aux rings 3 et 4 ;
    une identite inconnue de ces rings est donc exposee, sauf service declare au registre (liste blanche).
    20/11 (owner, « tout le ring 1, sans exception ») : un ring <= 1 -- passe par le hub ou DECLARE au registre, nom ou alias --
    n'est jamais expose, prefixe expose ou non (24 identites ring 1 etaient filtrees par les listes de noms).
    18/12 (audit C5, C13) : OAuth exempte uniquement par client_id de confiance versionne (jamais par client_name),
    et ring absent resolu depuis le registre des identites (symetrie entree/sortie)."""
    brut = str(agent or "").strip()
    a = brut[4:] if brut.casefold().startswith("agt_") else brut
    ring_reg = _ring_registre(a) if a else None
    if ring_reg is None and brut:
        ring_reg = _ring_registre(brut)
    if _ring_ouvert(ring) or _ring_ouvert(ring_reg):
        return False
    if a.casefold().startswith("oauth_"):
        cid = a[6:].strip()
        return not cid or cid not in _clients_oauth_confiance()
    a = a.upper()
    if a in _AGENTS_SANS_FILTRE:
        return False
    if a.startswith(_PREFIXES_EXPOSES):
        return True
    ring_eff = ring if isinstance(ring, int) and not isinstance(ring, bool) else ring_reg
    return bool(a) and isinstance(ring_eff, int) and not isinstance(ring_eff, bool) and ring_eff >= 3 and not _est_interne(a)


def _chemin_prive(valeur, globs) -> bool:
    v = str(valeur or "").replace("\\", "/")
    candidats = {v, v.split("/Nokido/")[-1], v.lstrip("./")}
    return any(fnmatch.fnmatch(c, g) for c in candidats for g in globs)


def fichiers_prives(fichiers) -> list:
    """Ceux de `fichiers` (chemins relatifs au depot) que `sujets_prives` declare prives."""
    globs = _sujets_compiles()["chemins"]
    return [f for f in fichiers if _chemin_prive(f, globs)]


def _inserer_cle_sans_perte(out: dict, cle: Any, valeur: Any, contexte: str) -> None:
    """Insere `(cle, valeur)` dans `out` sans jamais ecraser une cle deja presente apres transformation."""
    if cle not in out:
        out[cle] = valeur
        return
    logger.warning("[membrane] collision de cle apres transformation (%s) : valeur preservee", contexte)
    base = str(cle)
    n = 2
    candidat = f"{base}#{n}"
    while candidat in out:
        n += 1
        candidat = f"{base}#{n}"
    out[candidat] = valeur


def _caviarder_objet(obj, motifs, chemins=()):
    if isinstance(obj, str):
        if chemins and _chemin_prive(obj, chemins):
            return MASQUE_SUJET
        for motif in motifs:
            obj = motif.sub(MASQUE_SUJET, obj)
        return obj
    if isinstance(obj, dict):
        out: dict = {}
        for k, v in obj.items():
            k_caviarde = _caviarder_objet(k, motifs, chemins) if isinstance(k, str) else k
            v_caviarde = _caviarder_objet(v, motifs, chemins)
            _inserer_cle_sans_perte(out, k_caviarde, v_caviarde, "caviardage")
        return out
    if isinstance(obj, list):
        return [_caviarder_objet(v, motifs, chemins) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_caviarder_objet(v, motifs, chemins) for v in obj)
    return obj


def filtrer_sortie_agent(result, agent, args=None, ring=None):
    """Point d'envoi du hub : retient le prive pour un agent expose. Pas d'alias : ces agents n'ont pas d'`unwrap`.
    Un filtre en panne se ferme pour eux : retenir une sortie se rattrape, une fuite non."""
    if not agent_expose(agent, ring):
        return result
    try:
        s = _sujets_compiles()
        args = args if isinstance(args, dict) else {}
        if any(_chemin_prive(args.get(c), s["chemins"]) for c in ("path", "file_path", "script") if args.get(c)):
            return "[SUJET PRIVE] fichier prive retenu pour cet agent : tache a confier a un modele sans retention ou local."
        return _caviarder_objet(result, s["masques"], s["chemins"])
    except Exception as exc:  # noqa: BLE001 - voir la docstring
        logger.warning("[membrane] filtre des sujets prives en panne (%s) : sortie retenue pour %s", type(exc).__name__, agent)
        return "[SUJET PRIVE] filtre indisponible (%s) : sortie retenue pour cet agent." % type(exc).__name__


def refus_sujet_prive(description, agent, ring=None) -> str | None:
    """Motif de refus si une consigne touche un sujet prive et que l'agent est expose. Ne cite jamais le sujet."""
    if not agent_expose(agent, ring):
        return None
    try:
        s = _sujets_compiles()
        texte = str(description or "")
        jetons = re.findall(r"[\w./\\:\-]+", texte)
        if any(m.search(texte) for m in s["mots"]) or any(_chemin_prive(j, s["chemins"]) for j in jetons):
            return ("[SUJET PRIVE] consigne touchant un sujet prive refusee pour %s : a confier a un modele sans retention "
                    "ou local (choix owner du 6/11)." % agent)
        return None
    except Exception as exc:  # noqa: BLE001 - liste illisible : on n'envoie pas, et on le dit
        return "[SUJET PRIVE] filtre indisponible (%s) : consigne non envoyee a %s." % (type(exc).__name__, agent)


def _get_guardian():
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from nokido_agent.app.forge_silo_fragmenter import NoiseGuardian

    return NoiseGuardian()


# ══════════════════════════════════════════════════════════════════════════════
# STRUCTURES
# ══════════════════════════════════════════════════════════════════════════════


class CoffreIndisponible(RuntimeError):
    """Levée quand le coffre DPAPI est indisponible (fail-closed, MEM-CRYPTO-001)."""


class DechiffrementImpossible(CoffreIndisponible):
    """Levée quand le déchiffrement d'un blob chiffré échoue (MEM-CRYPTO-001)."""


def _never_restore_labels() -> frozenset[str]:
    """Source unique des libellés jamais restitués (importée de forge_semantic_firewall)."""
    from nokido_agent.app.forge_semantic_firewall import _NEVER_RESTORE_LABELS

    return frozenset(_NEVER_RESTORE_LABELS)


# Correspondance catégories membrane (`_make_alias`, alias `SRV_{category}_<32hex>` ; historiques `<12hex>`) <->
# `forge_semantic_firewall._NEVER_RESTORE_LABELS` ({"SECRET", "SSH_KEY", "EXFIL", "EXFIL_WEBHOOK", "API_KEY"}) :
#   - "SECRET"        (_motifs_secrets(), _REDACT_PATTERNS clefs/passwords/JWT, _EXTRA_PATTERNS 32+ chars) -> "SECRET"
#   - "SSH_KEY"       (_REDACT_PATTERNS clés privées PEM/SSH)                                            -> "SSH_KEY"
#   - "EXFIL_WEBHOOK" (_REDACT_PATTERNS webhooks d'exfiltration)                                         -> "EXFIL_WEBHOOK"
#   - "EXFIL" / "API_KEY" (libellés hérités/futurs de la DLP)                                            -> "EXFIL" / "API_KEY"
# Toute autre catégorie (IP, IP_INTERNAL, PATH_WIN, PATH_UNIX, HOST, EMAIL, SUJET_PRIVE, UUID, ...) reste restituable.
# Format exact des alias emis par _make_alias : SRV_<CATEGORIE>_<32 hex> (historique : 12 hex).
_RE_ALIAS_MEMBRANE = re.compile(r"SRV_[A-Z0-9_]+_(?:[0-9A-F]{32}|[0-9A-Fa-f]{12})")


def _categorie_depuis_alias(alias: str) -> str:
    if isinstance(alias, str) and alias.startswith("SRV_") and alias.count("_") >= 2:
        return alias[4:].rsplit("_", 1)[0]
    return ""


@dataclass
class TraversalRecord:
    """Trace d'un signal traversant la membrane — sans contenu sensible."""

    ts: str
    direction: str  # "out" (local→cloud) | "in" (cloud→local)
    mission_id: str
    model: str
    alias_count: int  # nb d'alias substitués
    content_hash: str  # SHA-256 du contenu original (non stocké)
    tool_calls: int  # nb de tool_calls résolus
    elapsed_ms: float


@dataclass
class MembraneResult:
    """Résultat d'un wrap ou unwrap."""

    content: str
    alias_map: dict[str, str]  # original → alias
    decoy_meta: list[str]  # decoys injectés (metadata, pas dans content)
    content_hash: str
    alias_count: int


# ══════════════════════════════════════════════════════════════════════════════
# SOVEREIGN MEMBRANE
# ══════════════════════════════════════════════════════════════════════════════


class SovereignMembrane:
    """
    Membrane bidirectionnelle entre le monde interne et le monde externe.

    Usage:
        membrane = SovereignMembrane(mission_id="recon_20260328")
        wrapped  = membrane.wrap(raw_prompt)
        payload  = membrane.build_payload(model, wrapped.content, tools)
        result   = call_cloud_api(payload)
        clean    = membrane.unwrap(result, tool_calls=result.get("tool_calls"))
    """

    # Patterns étendus à anonymiser (complète NoiseGuardian)
    _EXTRA_PATTERNS: list[tuple[re.Pattern, str]] = [
        # Hostnames locaux (*.local, *.lan, *.internal)
        (re.compile(r"\b[\w-]+\.(?:local|lan|internal|corp|home)\b", re.I), "HOST"),
        # Chemins Windows
        (re.compile(r'[A-Z]:\\(?:Users|Program Files|Windows)\\[^\s"\']+', re.I), "WINPATH"),
        # Chemins Linux sensibles
        (re.compile(r"/(?:home|root|etc|var/log)/[\w/.-]+", re.I), "NIXPATH"),
        # Noms d'utilisateurs Windows (DOMAIN\user ou .\user)
        (re.compile(r"\b(?:[A-Z]{2,15}\\|\.\\)[\w-]{2,32}\b"), "WINUSER"),
        # Noms de containers Docker (exegol-*)
        (re.compile(r"\bexegol-[\w-]+\b", re.I), "CONTAINER"),
        # UUIDs / GUIDs
        (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "UUID"),
        # Tokens / clés (heuristique : 32+ chars hex ou base64)
        (re.compile(r"\b(?:[0-9a-zA-Z+/]{32,}={0,2})\b"), "SECRET"),
        # Noms de domaines internes (*.duckdns, *.ddns)
        (re.compile(r"\b[\w-]+\.(?:duckdns|ddns|ngrok|tailscale)\.[\w.]+\b", re.I), "EXTDNS"),
    ]

    _DECOY_POOL: list[str] = [
        "[*] Analyse du module auxiliaire 'legacy_auth_v1'...",
        "[!] Alerte : Certificat auto-signé détecté sur NODE_DUMMY.",
        "DEBUG: Initialisation de la couche de compatibilité 0xCC.",
        "[*] Session token refresh sur SRV_MGMT_PLACEHOLDER.",
        "[!] Timeout détecté sur INTERFACE_LEGACY_ETH0.",
        "DEBUG: GC cycle — freed 847KB, pool_id=SHARD_NULL.",
        "[*] Watchdog heartbeat seq=1847 — PROC_SENTINEL_NOP.",
        "[!] Rotation de clé planifiée pour VAULT_NULL_INSTANCE.",
    ]

    def __init__(
        self,
        mission_id: str = "default",
        db_path: str = "",
        audit_cb: Callable[[TraversalRecord], None] | None = None,
        hmac_secret: bytes = b"",
    ):
        self.mission_id = mission_id
        self.audit_cb = audit_cb
        self._guardian = None  # lazy

        # DB SQLite WAL pour persistance des alias par mission
        _root = Path(__file__).resolve().parent.parent
        self._db = db_path or str(_root / "recon_silo" / "recon_data" / "membrane.db")
        Path(self._db).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

        # Derivation HMAC key par mission a partir d'un master persistant.
        # Garantit que "meme original = meme alias par mission" tient au
        # travers des restarts ET des process simultanes (sinon divergence
        # alias_A vs alias_B sur 2 process meme mission).
        if hmac_secret:
            self._hmac_key = hmac_secret
        else:
            master = self._load_or_create_master()
            self._hmac_key = hmac.new(master, mission_id.encode(), hashlib.sha256).digest()

        # Cache en RAM pour la session courante
        self._alias_cache: dict[str, str] = {}  # original  → alias
        self._reverse_cache: dict[str, str] = {}  # alias     → original
        self._one_way_hashes: dict[str, str] = {}  # alias -> sha256(original) pour catégories non restituables
        self._one_way_alias: dict[str, str] = {}  # sha256(original) -> alias : stabilite EN SESSION, jamais persiste
        self._plaintext_detected_count: int = 0
        # MEM-CRYPTO-001 : ne PAS migrer l'historique en clair ; _load_aliases le détecte et le journalise.
        self._load_aliases()

    # ── Master secret (persistant pour determinisme HMAC) ────────────────────

    def migrate_to_encryption(self, persist_dir: str | Path | None = None) -> int:
        """
        Migre les originaux en clair vers la version chiffrée (at-rest) dans la base SQLite
        et les miroirs nokido_persist (`vault_wal.jsonl`, `vault_checkpoint.json`).
        """
        def _enc_mission(plain: str, mission: str | None) -> str:
            if mission is not None and str(mission) == str(self.mission_id):
                return self._enc_original(plain)
            return type(self)._enc_original(plain, aad=mission)

        def _dec_mission(blob: str, mission: str | None) -> str:
            if mission is not None and str(mission) == str(self.mission_id):
                return self._dec_original(blob)
            return type(self)._dec_original(blob, aad=mission)

        pdir = _resolve_persist_dir(db_path=self._db, persist_dir=persist_dir)
        total = 0
        for _label, chemin, kind in _list_migration_targets(self._db, pdir):
            if not chemin.exists():
                continue
            if kind == "sqlite":
                total += _migrer_sqlite_db(chemin, _enc_mission, _dec_mission)
            elif kind == "wal_jsonl":
                total += _migrer_miroir_json(
                    chemin, _parse_wal_jsonl, _serialize_wal_jsonl, _enc_mission, _dec_mission
                )
            elif kind == "checkpoint_json":
                total += _migrer_miroir_json(
                    chemin, _parse_checkpoint_json, _serialize_checkpoint_json, _enc_mission, _dec_mission
                )
        self._plaintext_detected_count = 0
        return total

    def _load_or_create_master(self) -> bytes:
        """
        Charge ou cree le master secret pour deriver les HMAC keys par mission.

        Priorite (MEM-KEY-001, 16/12 : la cle ne reside plus a cote de membrane.db) :
          1. Variable env LAFORGE_MEMBRANE_MASTER (hex 0x... ou utf-8)
          2. Fichier HERITE .membrane_master.key a cote de membrane.db : lu seulement, AVANT le coffre,
             pour qu'une cle nee au coffre (process qui ne voit pas le fichier) ne remplace jamais la cle
             des alias existants ; sa migration vers le coffre (puis retrait du fichier) est un geste owner
          3. Coffre DPAPI, secret MEMBRANE_MASTER_KEY (hex)
          4. Premier run : genere DANS le coffre ; coffre en echec -> CoffreIndisponible, jamais de fichier
        Coffre illisible sans fichier herite : CoffreIndisponible, aucune generation (une cle existe
        peut-etre dans le coffre ; en generer une autre ferait diverger les alias).

        Avec ce schema, le meme mission_id donne la meme cle a travers les
        restarts et les process simultanes. L'audit trail est verifiable
        par tout auditeur ayant acces au master + mission_id.
        """
        env = os.environ.get("LAFORGE_MEMBRANE_MASTER")
        if env:
            if env.startswith("0x") and len(env) >= 34:
                try:
                    return bytes.fromhex(env[2:])
                except ValueError:
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sovereign_membrane.py', 220, exc_info=True)
            return env.encode("utf-8")

        _log = __import__("logging").getLogger(__name__)
        secret_file = Path(self._db).parent / ".membrane_master.key"
        if secret_file.exists():
            _log.warning("MEM-KEY-001 cle maitresse HERITEE lue a cote de la base (%s) : migration "
                         "vers le coffre a faire (geste owner)", secret_file.name)
            return secret_file.read_bytes()

        nom = "MEMBRANE_MASTER_KEY"
        coffre_lu = True
        try:
            from nokido_agent.app import forge_secrets as _fs

            val = _fs.get_secret(nom)
        except Exception as exc:  # noqa: BLE001 -- coffre ILLISIBLE, pas « absent »
            coffre_lu, val = False, None
            _log.warning("MEM-KEY-001 coffre illisible (%s)", type(exc).__name__)
        if val:
            try:
                return bytes.fromhex(val)
            except ValueError:
                return val.encode("utf-8")

        if not coffre_lu:
            raise CoffreIndisponible("coffre illisible : cle maitresse ni lue ni generee (MEM-KEY-001)")
        # Premier run : la cle nait dans le coffre. Course entre deux process : relire apres ecriture
        # et retenir la valeur du coffre (la derniere ecrite gagne, les deux lisent la meme ensuite).
        master = os.urandom(32)
        try:
            ok = _fs.set_secret(nom, master.hex())
        except Exception as exc:  # noqa: BLE001
            raise CoffreIndisponible(f"coffre indisponible en ecriture ({type(exc).__name__})") from exc
        if not ok:
            raise CoffreIndisponible("coffre a refuse la cle maitresse (MEM-KEY-001)")
        relu = _fs.get_secret(nom)
        return bytes.fromhex(relu) if relu else master

    def _enc_original(self_or_s, s: str | None = None, aad: str | None = None,
                      token_id: str | None = None, category: str | None = None) -> str:
        """Chiffre un original avec AEAD lié à la mission, sous une clé protégée par DPAPI.

        La méthode reste appelable sur la classe pour les appels historiques
        (`SovereignMembrane._enc_original(x)`) et sur une instance pour les nouveaux
        appels liés à `mission_id`.
        """
        instance = isinstance(self_or_s, SovereignMembrane)
        if instance:
            instance_mission = str(self_or_s.mission_id)
            plain = s
        else:
            instance_mission = None
            plain = self_or_s

        if not isinstance(plain, (str, bytes, bytearray)):
            raise CoffreIndisponible("valeur originale invalide")
        plain_bytes = plain.encode("utf-8") if isinstance(plain, str) else bytes(plain)

        if instance and aad is None and _drapeau_cle_mission():
            try:
                return self_or_s._enc_aead2(plain_bytes, token_id, category)
            except CoffreIndisponible:
                raise
            except Exception as exc:
                raise CoffreIndisponible(f"cle de mission indisponible ({type(exc).__name__})") from exc

        if aad is not None:
            if instance_mission is not None and str(aad) != instance_mission:
                raise CoffreIndisponible("AAD refusee: mission differente")
            aad_value = str(aad).encode("utf-8")
        else:
            aad_value = instance_mission.encode("utf-8") if instance_mission is not None else b""

        try:
            import base64 as _b64
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            from nokido_agent.app.forge_machine_vault import ENTROPIE_DPAPI, _protect

            nonce = _secrets.token_bytes(12)
            aead_key = _secrets.token_bytes(32)
            ciphertext = AESGCM(aead_key).encrypt(nonce, plain_bytes, aad_value)

            protected_key = _protect(
                aead_key,
                portee_machine=True,
                entropie=ENTROPIE_DPAPI,
            )
            if not isinstance(protected_key, (bytes, bytearray)) or not protected_key:
                raise CoffreIndisponible("cle AEAD protegee invalide")

            return "ENC:AEAD1:" + ":".join(
                (
                    _b64.b64encode(nonce).decode("ascii"),
                    _b64.b64encode(bytes(protected_key)).decode("ascii"),
                    _b64.b64encode(ciphertext).decode("ascii"),
                )
            )
        except CoffreIndisponible:
            raise
        except Exception as exc:
            raise CoffreIndisponible(
                f"coffre AEAD indisponible pour chiffrement ({type(exc).__name__})"
            ) from exc

    def _dec_original(self_or_s, s: str | None = None, aad: str | None = None) -> str:
        """Déchiffre un original AEAD ou restitue un ancien blob DPAPI.

        Les blobs historiques `ENC:<dpapi-cipher>` restent rétrocompatibles.
        """
        instance = isinstance(self_or_s, SovereignMembrane)
        instance_mission = str(self_or_s.mission_id) if instance else None
        blob_str = s if instance else self_or_s
        if aad is not None:
            if instance_mission is not None and str(aad) != instance_mission:
                raise CoffreIndisponible("AAD refusee: mission differente")
            aad_value = str(aad).encode("utf-8")
        else:
            aad_value = instance_mission.encode("utf-8") if instance_mission is not None else b""

        if isinstance(blob_str, str) and blob_str.startswith("ENC:"):
            payload = blob_str[4:]
            if not payload:
                raise DechiffrementImpossible("blob ENC: vide")
            try:
                import base64 as _b64
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM
                from nokido_agent.app.forge_machine_vault import _unprotect

                if payload.startswith("AEAD2:"):
                    if not instance:
                        raise DechiffrementImpossible("AEAD2 exige la membrane de sa mission")
                    return self_or_s._dec_aead2(payload[len("AEAD2:"):])

                if payload.startswith("AEAD1:"):
                    parts = payload[len("AEAD1:"):].split(":")
                    if len(parts) != 3:
                        raise DechiffrementImpossible("format AEAD invalide")
                    nonce = _b64.b64decode(parts[0], validate=True)
                    protected_key = _b64.b64decode(parts[1], validate=True)
                    ciphertext = _b64.b64decode(parts[2], validate=True)
                    if len(nonce) != 12 or not protected_key or not ciphertext:
                        raise DechiffrementImpossible("parametres AEAD invalides")

                    aead_key = _unprotect(protected_key)
                    if not isinstance(aead_key, (bytes, bytearray)) or len(aead_key) != 32:
                        raise DechiffrementImpossible("cle AEAD invalide")
                    plain = AESGCM(bytes(aead_key)).decrypt(nonce, ciphertext, aad_value)
                    if not isinstance(plain, (bytes, bytearray)):
                        raise DechiffrementImpossible("resultat AEAD invalide")
                    return bytes(plain).decode("utf-8")

                raw = _b64.b64decode(payload, validate=True)
                if not raw:
                    raise DechiffrementImpossible("blob decodé vide")
                plain = _unprotect(raw)
                if not isinstance(plain, (bytes, bytearray)):
                    raise DechiffrementImpossible("resultat _unprotect invalide")
                return plain.decode("utf-8")
            except CoffreIndisponible:
                raise
            except Exception as exc:
                raise DechiffrementImpossible(
                    f"echec de dechiffrement du blob ({type(exc).__name__})"
                ) from exc
        return blob_str  # legacy clair (rétro-compat, détecté par _load_aliases)

    # ── DB ────────────────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        with closing(sqlite3.connect(self._db)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS alias_map (
                    mission_id TEXT NOT NULL,
                    original   TEXT NOT NULL,
                    alias      TEXT NOT NULL,
                    category   TEXT NOT NULL,
                    created_ts TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (mission_id, original)
                )
            """)
            # MEM-TOKEN-001 : unicite EN BASE des jetons 128 bits (suffixe de 32 hex => longueur >= cat + 37).
            # Index PARTIEL : les alias historiques 12 hex peuvent exister en double (blob DPAPI randomise, PK
            # sur l'original chiffre) ; un index plein ferait echouer l'ouverture de la base vivante.
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS ux_alias_map_jeton128 ON alias_map(alias) "
                "WHERE length(alias) >= length(category) + 37"
            )
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts           TEXT,
                    direction    TEXT,
                    mission_id   TEXT,
                    model        TEXT,
                    alias_count  INTEGER,
                    content_hash TEXT,
                    tool_calls   INTEGER,
                    elapsed_ms   REAL
                )
            """)
            # CLM-001 : UNE ligne par mission, K_m scellee DPAPI machine + entropie ; detruite a la cloture (CLM-004).
            conn.execute("""
                CREATE TABLE IF NOT EXISTS mission_keys (
                    mission_id  TEXT PRIMARY KEY,
                    k_scellee   BLOB NOT NULL,
                    key_version INTEGER NOT NULL DEFAULT 1,
                    created_ts  TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

    def _load_aliases(self) -> None:
        """Charge les alias existants de cette mission depuis SQLite."""
        with closing(sqlite3.connect(self._db)) as conn:
            rows = conn.execute(
                "SELECT original, alias, category FROM alias_map WHERE mission_id=?", (self.mission_id,)
            ).fetchall()
        never_restore = _never_restore_labels()
        clair_count = 0
        for orig_enc, alias, category in rows:
            if not (isinstance(orig_enc, str) and orig_enc.startswith("ENC:")):
                clair_count += 1
            orig = self._dec_original(orig_enc)  # déchiffre la valeur réelle
            cat = str(category or _categorie_depuis_alias(alias)).upper()
            if cat in never_restore or _categorie_depuis_alias(alias).upper() in never_restore:
                continue  # MEM-RESTORE-001 : jamais recharger un secret en table de restitution
            self._alias_cache[orig] = alias
            self._reverse_cache[alias] = orig
        self._plaintext_detected_count = clair_count
        if clair_count:
            logger.info(
                "[membrane] %d valeur en clair détectée à la lecture (mission=%s, historique non migré)",
                clair_count,
                self.mission_id,
            )

    def _persist_alias(self, original: str, alias: str, category: str) -> bool:
        """Persiste (SQLite puis WAL). False si `alias` existe DEJA en base (collision de jeton, MEM-TOKEN-001) :
        rien n'est ecrit, l'appelant tire un autre jeton."""
        # MEM-CRYPTO-001 : chiffrer AVANT toute écriture SQLite ou JSONL (zéro écriture si coffre HS).
        enc_original = self._enc_original(original, token_id=alias, category=category)
        with closing(sqlite3.connect(self._db)) as conn:
            if conn.execute("SELECT 1 FROM alias_map WHERE alias=? LIMIT 1", (alias,)).fetchone():
                return False
            conn.execute(
                "INSERT OR IGNORE INTO alias_map (mission_id,original,alias,category) VALUES (?,?,?,?)",
                (self.mission_id, enc_original, alias, category),
            )
            conn.commit()
        # WAL mirror sur bind mount Windows (VSS-friendly).
        # Best-effort, ne lève jamais : SQLite reste source de vérité.
        try:
            persist_dir = Path(
                os.environ.get("LAFORGE_PERSIST_DIR") or str(Path(__file__).resolve().parent.parent / "nokido_persist")
            )
            persist_dir.mkdir(parents=True, exist_ok=True)
            wal_file = persist_dir / "vault_wal.jsonl"
            record = {
                "op": "set",
                "alias": alias,
                "real": enc_original,  # chiffré at-rest (audit CRITICAL)
                "mission": self.mission_id,
                "category": category,
                "ts": int(time.time() * 1000),
            }
            with open(wal_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sovereign_membrane.py', 336, exc_info=True)
        return True

    def replay_wal_to_db(self) -> int:
        """Replay vault_wal.jsonl dans alias_map SQLite.
        Utile si membrane.db perdue (vhdx corrompu) mais WAL préservé sur bind mount.
        Retourne nb d entrées restaurées pour cette mission.
        """
        try:
            persist_dir = Path(
                os.environ.get("LAFORGE_PERSIST_DIR") or str(Path(__file__).resolve().parent.parent / "nokido_persist")
            )
            wal_file = persist_dir / "vault_wal.jsonl"
            ckp_file = persist_dir / "vault_checkpoint.json"
            count = 0
            entries: list[dict] = []
            # 1. checkpoint complet
            if ckp_file.exists():
                try:
                    entries = json.loads(ckp_file.read_text(encoding="utf-8")) or []
                except Exception:
                    entries = []
            # 2. WAL postérieur
            if wal_file.exists():
                for line in wal_file.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                        entries.append(rec)
                    except Exception:
                        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sovereign_membrane.py', 366, exc_info=True)
                        continue
            with closing(sqlite3.connect(self._db)) as conn:
                for rec in entries:
                    if rec.get("mission") != self.mission_id:
                        continue
                    if rec.get("op") == "set":
                        try:
                            conn.execute(
                                "INSERT OR IGNORE INTO alias_map (mission_id,original,alias,category) VALUES (?,?,?,?)",
                                (rec["mission"], rec["real"], rec["alias"], rec.get("category", "GEN")),
                            )
                            count += 1
                        except Exception:
                            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sovereign_membrane.py', 379, exc_info=True)
                    elif rec.get("op") == "del":
                        try:
                            conn.execute(
                                "DELETE FROM alias_map WHERE mission_id=? AND alias=?", (rec["mission"], rec["alias"])
                            )
                        except Exception:
                            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sovereign_membrane.py', 386, exc_info=True)
                conn.commit()
            self._load_aliases()
            return count
        except Exception:
            return 0

    # ── Alias engine ──────────────────────────────────────────────────────────

    @staticmethod
    def _jeton_opaque(category: str) -> str:
        """MEM-TOKEN-001 : jeton opaque, 128 bits tires de `secrets` (CSPRNG), aucune derivation de l'original."""
        return f"SRV_{category}_{_secrets.token_hex(16).upper()}"

    def _make_alias(self, original: str, category: str) -> str:
        never_restore = _never_restore_labels()
        if str(category).upper() in never_restore:
            # MEM-RESTORE-001 : alias à sens unique — aucun original réversible persisté ni mis en cache.
            # MEM-TOKEN-001 : jeton aleatoire ; stable pour la session via l'empreinte (jamais l'original).
            digest = hashlib.sha256(original.encode("utf-8")).hexdigest()
            alias = self._one_way_alias.get(digest)
            if alias is None:
                alias = self._jeton_opaque(category)
                while alias in self._one_way_hashes or alias in self._reverse_cache:
                    alias = self._jeton_opaque(category)
                self._one_way_alias[digest] = alias
            self._one_way_hashes[alias] = digest
            return alias

        # Alias EXISTANT (y compris historique HMAC 12 hex rechargé de la base) : rendu tel quel.
        if original in self._alias_cache:
            return self._alias_cache[original]

        # MEM-TOKEN-001 (17/12) : les NOUVEAUX alias sont des jetons aleatoires 128 bits (avant : HMAC tronque
        # a 48 bits, predictible par qui tient la cle et correlable entre textes). « Meme original = meme alias »
        # tient par la table alias_map (cache rechargé au démarrage). Limite dite : deux PROCESS de la meme
        # mission qui voient le meme original au meme moment peuvent lui donner deux jetons ; les deux sont
        # persistés et restent résolus.
        for _essai in range(8):
            alias = self._jeton_opaque(category)
            if alias in self._reverse_cache or alias in self._one_way_hashes:
                continue
            # MEM-CRYPTO-001 : persister AVANT de peupler les caches RAM ; si le coffre échoue, abort complet.
            if self._persist_alias(original, alias, category):
                break
        else:  # 8 collisions de 128 bits : le tirage est casse, on refuse plutot que d'ecraser
            raise RuntimeError("MEM-TOKEN-001 : tirage de jeton en collision repetee")
        self._alias_cache[original] = alias
        self._reverse_cache[alias] = original
        return alias

    def _apply_guardian(self, text: str) -> tuple[str, int]:
        """Applique NoiseGuardian (IPs, MACs, CVEs) + patterns étendus."""
        if self._guardian is None:
            try:
                self._guardian = _get_guardian()
            except Exception as exc:  # noqa: BLE001 - fail-closed en mode non reversible
                self._guardian = None
                logger.warning(
                    "[membrane] NoiseGuardian indisponible a l'init (%s) : wrap non reversible refuse",
                    type(exc).__name__,
                )
                raise RuntimeError(f"NoiseGuardian indisponible ({type(exc).__name__})") from exc

        count = 0
        result = text

        # NoiseGuardian (IPs, MACs, CVEs déjà gérés) — fail-closed si sanitize echoue
        try:
            result, rpt = self._guardian.sanitize(result, add_entropy=False)
            count += rpt.get("neutralized_ips", 0) + rpt.get("neutralized_sigs", 0)
        except Exception as exc:  # noqa: BLE001 - fail-closed en mode non reversible
            logger.warning(
                "[membrane] NoiseGuardian.sanitize en echec (%s) : wrap non reversible refuse",
                type(exc).__name__,
            )
            raise RuntimeError(f"NoiseGuardian.sanitize en echec ({type(exc).__name__})") from exc

        # Patterns étendus
        for pattern, category in self._EXTRA_PATTERNS:
            for m in list(set(pattern.findall(result))):
                val = m if isinstance(m, str) else m[0]
                alias = self._make_alias(val, category)
                result = result.replace(val, alias)
                count += 1

        # Sujets prives : meme definition que la publication.
        # Audit Cloudflare 18/12 (F-1117770a23) : deux try SEPARES. Un seul try couvrait les deux boucles : une liste
        # de sujets illisible sautait AUSSI les motifs de secrets prefixes (ghp_..., sk-...), independants d'elle.
        try:
            for pattern in _sujets_compiles()["masques"]:
                for val in {m.group(0) for m in pattern.finditer(result)}:
                    result = result.replace(val, self._make_alias(val, "SUJET_PRIVE"))
                    count += 1
        except CoffreIndisponible:
            raise
        except Exception as exc:  # noqa: BLE001 - sans la liste, la couverture baisse : on le DIT
            logger.warning("[membrane] sujets prives illisibles (%s) : couverture reduite", type(exc).__name__)
        try:
            for pattern, category in _motifs_secrets():
                for val in {m.group(0) for m in pattern.finditer(result)}:
                    result = result.replace(val, self._make_alias(val, category))
                    count += 1
        except CoffreIndisponible:
            raise
        except Exception as exc:  # noqa: BLE001 - sans les motifs, la couverture baisse : on le DIT
            logger.warning("[membrane] motifs de secrets illisibles (%s) : couverture reduite", type(exc).__name__)

        return result, count

    # ── PUBLIC API ────────────────────────────────────────────────────────────

    # ── Mode REVERSIBLE (2026-09-25, passerelle :7777, decision owner « pseudonymiser ») ──
    # Le mode historique (reconnaissance) passe par NoiseGuardian, qui ecrit du bruit a SENS
    # UNIQUE : `neutralize_magic` remplace `0x...` et des ports par des compteurs sans table de
    # retour, `sanitize` rend une chaine VIDE sur un motif d'injection. Pour un agent de CODE
    # (opencode) qui lit un fichier et le reecrit, c'est une corruption. Le mode reversible
    # n'emploie QUE des alias HMAC persistants (`_make_alias`) : les motifs de la membrane, les
    # IP hors boucle locale, et les motifs de la DLP du pare-feu -- rien de ce qu'elle refuserait
    # ne sort, et tout revient par `unwrap`. Le mode par defaut ne change pas.
    _IP_REVERSIBLE = re.compile(r"\b(?!127\.)(?:\d{1,3}\.){3}\d{1,3}\b")

    # Motifs « en forme de chemin » ecartes du mode reversible. MESURE runtime 2026-09-25 :
    # WINPATH avale un chemin jusqu'au premier espace et WINUSER prend `IA\Nokido` pour
    # DOMAINE\user -> gpt-oss recevait `SRV_WINPATH_… python SRV_WINUSER_…` et rendait un chemin
    # TRONQUE. Un agent de code doit LIRE le chemin : seule la partie sensible (le compte, motif
    # PATH_WIN / PATH_UNIX de la DLP) est masquee, le reste du chemin reste en clair.
    _GROSSIERS_POUR_LE_CODE = {"WINPATH", "NIXPATH", "WINUSER"}

    def _motifs_reversibles(self) -> list[tuple[re.Pattern, str]]:
        # Sujets d'abord, sans repli : une liste illisible leve, et la passerelle ne laisse alors rien partir (503).
        motifs: list[tuple[re.Pattern, str]] = [(p, "SUJET_PRIVE") for p in _sujets_compiles()["masques"]] + _motifs_secrets()
        try:
            from nokido_agent.app.forge_semantic_firewall import _REDACT_PATTERNS

            # La DLP D'ABORD : ses motifs sont les plus fins (le compte, pas le chemin entier).
            motifs += [(p, str(label)) for p, label in _REDACT_PATTERNS]
        except Exception as exc:  # noqa: BLE001 - sans les motifs DLP, la DLP refusera : on le DIT
            logger.warning("[membrane] motifs DLP illisibles (%s) : couverture reduite", type(exc).__name__)
        motifs.append((self._IP_REVERSIBLE, "IP"))
        motifs += [(p, c) for p, c in self._EXTRA_PATTERNS if c not in self._GROSSIERS_POUR_LE_CODE]
        return motifs

    # Un chemin garde sa RACINE en clair (`C:\`, `/`) : il reste ABSOLU aux yeux du modele.
    # MESURE runtime 2026-09-25 : avec l'alias nu (`SRV_PATH_WIN_…\Script…`), gpt-oss prefixait
    # parfois `C:\` lui-meme -> `C:\C:\Users\...` a la restitution (1 essai sur 3). Le reste
    # (`Users\<compte>`) est masque : l'alias ne rappelle pas le motif de la DLP.
    _RACINE_DE_CHEMIN = re.compile(r"^(?:[A-Za-z]:[\\/]|/)")
    _CHEMINS_A_RACINE = {"PATH_WIN", "PATH_UNIX"}

    def _apply_reversible(self, text: str) -> tuple[str, int]:
        count = 0
        result = text
        for pattern, category in self._motifs_reversibles():
            for m in list(pattern.finditer(result)):
                val = m.group(0)
                # match (pas fullmatch) : un motif d'hote capture l'alias AVEC son suffixe (SRV_HOST_<hex>.local)
                if not val or (val.startswith("SRV_") and (val in self._reverse_cache or _RE_ALIAS_MEMBRANE.match(val))):
                    continue  # deja un alias -- audit 18/12 F-65563027c4 : un nom qui COMMENCE par SRV_ n'en est pas un
                racine = ""
                if category in self._CHEMINS_A_RACINE:
                    r = self._RACINE_DE_CHEMIN.match(val)
                    racine = r.group(0) if r else ""
                result = result.replace(val, racine + self._make_alias(val[len(racine):], category))
                count += 1
        return result, count

    def _restituer_texte(self, text: str, echapper_json: bool = False, pour_outil: bool = False) -> str:
        never_restore = _never_restore_labels()
        if pour_outil and (os.environ.get("LAFORGE_MEMBRANE_B64_OUTIL_RESTITUE") or "").strip() != "1":
            # Audit Cloudflare 18/12 (F-6970c907a1) : un jeton a haute entropie non classe SECRET (BASE64_SUSPECT)
            # revenait en clair dans les ARGUMENTS d'un appel d'outil choisi par le fournisseur cloud -- de quoi
            # l'exfiltrer ou l'employer. Dans un argument d'outil il reste alias ; dans le texte rendu localement il
            # est restitue. Interrupteur lu a chaque appel : LAFORGE_MEMBRANE_B64_OUTIL_RESTITUE=1 = comportement
            # d'avant. Chaque blocage est compte (_b64_outil_bloques) pour mesurer la casse.
            never_restore = frozenset(never_restore) | {"BASE64_SUSPECT"}
        result = text
        for alias in sorted(self._reverse_cache.keys(), key=len, reverse=True):
            if _categorie_depuis_alias(alias).upper() in never_restore:
                if pour_outil and alias in result and _categorie_depuis_alias(alias).upper() == "BASE64_SUSPECT":
                    self._b64_outil_bloques = getattr(self, "_b64_outil_bloques", 0) + 1
                    logger.warning("[membrane] alias BASE64_SUSPECT laisse tel quel dans un argument d'outil "
                                   "(F-6970c907a1) -- total %d", self._b64_outil_bloques)
                continue  # MEM-RESTORE-001 : un secret ne se restitue jamais
            if alias in result:
                original = self._reverse_cache[alias]
                result = result.replace(alias, json.dumps(original)[1:-1] if echapper_json else original)
        if self._guardian is not None:
            try:
                result = self._guardian.deanonymize(result)
            except Exception as exc:  # noqa: BLE001
                logger.warning("[membrane] deanonymize guardian echoue (%s)", type(exc).__name__)
        return result

    def _parcourir(self, obj: Any, sur_texte: Callable[[str], str], sur_json: Callable[[str], str]) -> Any:
        """Copie de `obj` (listes, tuples, dicts cles+valeurs, chaines) ; `arguments` d'un appel d'outil = JSON en chaine."""
        if isinstance(obj, str):
            return sur_texte(obj)
        if isinstance(obj, list):
            return [self._parcourir(x, sur_texte, sur_json) for x in obj]
        if isinstance(obj, tuple):
            return tuple(self._parcourir(x, sur_texte, sur_json) for x in obj)
        if isinstance(obj, dict):
            out: dict = {}
            for k, v in obj.items():
                k_out = sur_texte(k) if isinstance(k, str) else k
                v_out = (sur_json(v) if k == "arguments" and isinstance(v, str)
                         else self._parcourir(v, sur_texte, sur_json))
                _inserer_cle_sans_perte(out, k_out, v_out, "parcours")
            return out
        return obj

    def _json_via(self, chaine: str, sur_texte: Callable[[str], str], sinon: Callable[[str], str]) -> str:
        """Transforme les chaines DANS le JSON parse puis re-serialise : jamais de chemin brut
        reinjecte dans du JSON serialise (`\\U...` = echappement invalide, mesure 2026-09-25)."""
        try:
            donnees = json.loads(chaine)
        except (json.JSONDecodeError, TypeError):
            return sinon(chaine)
        return json.dumps(self._parcourir(donnees, sur_texte, lambda s: s), ensure_ascii=False)

    def wrap_objet(self, obj: Any) -> Any:
        """LOCAL → CLOUD, mode reversible, sur un objet (messages, schemas d'outils). Un audit."""
        t0 = time.perf_counter()
        compte = [0]

        def _texte(s: str) -> str:
            sortie, n = self._apply_reversible(s)
            compte[0] += n
            return sortie

        resultat = self._parcourir(obj, _texte, lambda s: self._json_via(s, _texte, _texte))
        empreinte = hashlib.sha256(json.dumps(obj, ensure_ascii=False, default=str).encode()).hexdigest()[:16]
        self._audit("out", "", compte[0], empreinte, 0, (time.perf_counter() - t0) * 1000)
        return resultat

    def unwrap_objet(self, obj: Any, model: str = "") -> Any:
        """CLOUD → LOCAL sur un objet (message de reponse, appels d'outil) ; JSON reste valide."""
        t0 = time.perf_counter()
        # `arguments` (cle d'un appel d'outil, JSON en chaine) passe par sur_json : restitution en mode OUTIL
        # (F-6970c907a1), comme _unwrap_tool_calls ; le reste de l'objet est du texte rendu localement.
        resultat = self._parcourir(
            obj, self._restituer_texte,
            lambda s: self._json_via(s, lambda t: self._restituer_texte(t, pour_outil=True),
                                     lambda brut: self._restituer_texte(brut, echapper_json=True, pour_outil=True)))
        empreinte = hashlib.sha256(json.dumps(resultat, ensure_ascii=False, default=str).encode()).hexdigest()[:16]
        self._audit("in", model, len(self._alias_cache), empreinte, 0, (time.perf_counter() - t0) * 1000)
        return resultat

    def wrap(self, content: str, reversible: bool = False) -> MembraneResult:
        """
        LOCAL → CLOUD
        Anonymise le contenu. Retourne le contenu sécurisé + metadata.
        Les decoys NE sont PAS injectés dans le contenu — metadata seulement.
        `reversible=True` : alias HMAC seulement, tout revient par `unwrap` (voir plus haut).
        """
        t0 = time.perf_counter()

        # Hash du contenu original (pour audit — sans stocker le contenu)
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]

        # Anonymisation
        if reversible:
            safe_content, alias_count = self._apply_reversible(content)
        else:
            safe_content, alias_count = self._apply_guardian(content)

        # Choix de 2 decoys (metadata, pas injectés dans le prompt)
        import random

        decoy_meta = _secrets.SystemRandom().sample(self._DECOY_POOL, k=2)  # OpenSSF crypto_random : pas de PRNG previsible

        # alias_map : SEULEMENT les alias présents dans CE contenu (audit 2026-06-15 :
        # retourner tout self._alias_cache fuitait TOUS les originaux de la mission).
        used = {orig: al for orig, al in self._alias_cache.items() if al in safe_content}
        result = MembraneResult(
            content=safe_content,
            alias_map=used,
            decoy_meta=decoy_meta,
            content_hash=content_hash,
            alias_count=alias_count,
        )

        self._audit("out", "", alias_count, content_hash, 0, (time.perf_counter() - t0) * 1000)
        return result

    def unwrap(
        self,
        cloud_response: str,
        tool_calls: list[dict] | None = None,
        model: str = "",
    ) -> str:
        """
        CLOUD → LOCAL
        Restitue les données réelles. Résout les tool_calls si présents.
        """
        t0 = time.perf_counter()

        # 1. Résolution des alias dans la réponse texte (plus longs d'abord), puis des alias du
        # guardian -- ceux-la n'etaient jamais restitues (mesure 2026-09-25).
        result = self._restituer_texte(cloud_response)

        # 2. Résolution des alias dans les tool_calls
        resolved_calls = 0
        if tool_calls:
            resolved_calls = self._unwrap_tool_calls(tool_calls)

        content_hash = hashlib.sha256(result.encode()).hexdigest()[:16]
        self._audit(
            "in", model, len(self._alias_cache), content_hash, resolved_calls, (time.perf_counter() - t0) * 1000
        )

        return result.strip()

    def build_payload(
        self,
        model: str,
        content: str,
        tools: list[dict],
        system: str = "Tu es un assistant technique expert opérant sur un environnement segmenté.",
    ) -> dict:
        """
        Construit le payload final pour l'API cloud.
        [DIRECTIVE 2026-03-22] : tools obligatoires — lève une exception sinon.
        """
        if not tools:
            raise ValueError(
                "DIRECTIVE SOUVERAINE VIOLÉE : les définitions d'outils sont obligatoires. "
                "Aucun payload ne peut être généré sans la liste tools complète."
            )

        # Wrap du contenu
        wrapped = self.wrap(content)

        return {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": wrapped.content},
            ],
            "tools": tools,
            "tool_choice": "auto",
            # Metadata souveraine — jamais envoyée au LLM cloud
            # (usage interne pour logging / debug)
            "_sovereign_meta": {
                "mission_id": self.mission_id,
                "alias_count": wrapped.alias_count,
                "content_hash": wrapped.content_hash,
                "decoys": wrapped.decoy_meta,
            },
        }

    # ── Tool call resolver ────────────────────────────────────────────────────

    def _unwrap_tool_calls(self, tool_calls: list[dict]) -> int:
        """
        Résout les alias dans les arguments de tool_calls AVANT exécution.
        Modifie tool_calls en place. Retourne le nb d'alias résolus.
        """
        # MESURE 2026-09-25 : l'alias etait remplace par l'original DANS le JSON serialise -- un
        # chemin Windows y devenait `\U`, `\N`... (JSONDecodeError chez le client). On restitue
        # dans les chaines du JSON PARSE, puis on re-serialise.
        count = 0
        for call in tool_calls:
            if "function" in call:
                args_raw = call["function"].get("arguments", "{}")
                texte = args_raw if isinstance(args_raw, str) else json.dumps(args_raw)
                restitue = self._json_via(
                    texte, lambda s: self._restituer_texte(s, pour_outil=True),
                    lambda brut: self._restituer_texte(brut, echapper_json=True, pour_outil=True))
                if restitue != texte:
                    count += 1
                call["function"]["arguments"] = restitue
        return count

    # ── Audit ─────────────────────────────────────────────────────────────────

    def _audit(
        self,
        direction: str,
        model: str,
        alias_count: int,
        content_hash: str,
        tool_calls: int,
        elapsed_ms: float,
    ) -> None:
        record = TraversalRecord(
            ts=time.strftime("%Y-%m-%dT%H:%M:%S"),
            direction=direction,
            mission_id=self.mission_id,
            model=model,
            alias_count=alias_count,
            content_hash=content_hash,
            tool_calls=tool_calls,
            elapsed_ms=round(elapsed_ms, 2),
        )
        # Persiste dans SQLite
        try:
            with closing(sqlite3.connect(self._db)) as conn:
                conn.execute(
                    "INSERT INTO audit_log "
                    "(ts,direction,mission_id,model,alias_count,content_hash,tool_calls,elapsed_ms) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (
                        record.ts,
                        record.direction,
                        record.mission_id,
                        record.model,
                        record.alias_count,
                        record.content_hash,
                        record.tool_calls,
                        record.elapsed_ms,
                    ),
                )
                conn.commit()
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sovereign_membrane.py', 723, exc_info=True)
        # Callback externe (ex: BUS SSE)
        if self.audit_cb:
            try:
                self.audit_cb(record)
            except Exception:
                __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_sovereign_membrane.py', 729, exc_info=True)

    # ── Utilitaires ───────────────────────────────────────────────────────────

    def session_report(self) -> dict:
        """Résumé de la session courante — sans contenu sensible."""
        with closing(sqlite3.connect(self._db)) as conn:
            total_out = conn.execute(
                "SELECT COUNT(*), SUM(alias_count) FROM audit_log WHERE mission_id=? AND direction='out'",
                (self.mission_id,),
            ).fetchone()
            total_in = conn.execute(
                "SELECT COUNT(*), SUM(tool_calls) FROM audit_log WHERE mission_id=? AND direction='in'",
                (self.mission_id,),
            ).fetchone()
        return {
            "mission_id": self.mission_id,
            "aliases_persisted": len(self._alias_cache),
            "calls_out": total_out[0] or 0,
            "total_aliases_out": total_out[1] or 0,
            "calls_in": total_in[0] or 0,
            "tool_calls_fixed": total_in[1] or 0,
        }

    # --- CLM-001..006 : cle de mission destructible (SPEC_CLE_MISSION_DESTRUCTIBLE_2026-12-19) ---

    def _cle_mission(self, creer: bool) -> tuple[bytes, int] | None:
        """K_m de la mission : 32 octets aleatoires scelles DPAPI machine + entropie, UNE ligne `mission_keys`.
        None si absente et `creer` faux (cle detruite a la cloture). Course entre process : la ligne gagnante fait foi."""
        from nokido_agent.app.forge_machine_vault import ENTROPIE_DPAPI, _protect, _unprotect
        sql = "SELECT k_scellee, key_version FROM mission_keys WHERE mission_id=?"
        with closing(sqlite3.connect(self._db)) as conn:
            row = conn.execute(sql, (self.mission_id,)).fetchone()
            if row is None:
                if not creer:
                    return None
                scellee = _protect(_secrets.token_bytes(32), portee_machine=True, entropie=ENTROPIE_DPAPI)
                if not isinstance(scellee, (bytes, bytearray)) or not scellee:
                    raise CoffreIndisponible("cle de mission scellee invalide")
                conn.execute("INSERT OR IGNORE INTO mission_keys (mission_id, k_scellee, key_version) VALUES (?,?,1)",
                             (self.mission_id, bytes(scellee)))
                conn.commit()
                row = conn.execute(sql, (self.mission_id,)).fetchone()
        k = _unprotect(bytes(row[0]))
        if not isinstance(k, (bytes, bytearray)) or len(k) != 32:
            raise DechiffrementImpossible("cle de mission invalide")
        return bytes(k), int(row[1])

    def sous_cles(self, creer: bool = False) -> dict | None:
        """CLM-002 : sous-cles HKDF-SHA256 `idx`, `enc`, `audit` de K_m (sel = mission_id). Seule `enc` est
        cablee au 19/12 ; `idx` et `audit` sont derivees, pas encore utilisees (dit dans la matrice)."""
        km = self._cle_mission(creer)
        if km is None:
            return None
        sel = str(self.mission_id).encode("utf-8")
        return {u: _hkdf(km[0], u.encode("ascii"), salt=sel) for u in ("idx", "enc", "audit")}

    def _aad2(self, token_id: str | None, category: str | None, key_version: int) -> bytes:
        return json.dumps({"mission_id": str(self.mission_id), "token_id": token_id or "",
                           "category": category or "", "key_version": key_version, "schema_version": 1},
                          sort_keys=True, separators=(",", ":")).encode("utf-8")

    def _enc_aead2(self, plain_bytes: bytes, token_id: str | None, category: str | None) -> str:
        """CLM-003 : `ENC:AEAD2:<aad>:<nonce>:<ct>` (base64), AES-256-GCM sous la sous-cle `enc`, nonce 96 bits."""
        import base64 as _b64
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        k, kv = self._cle_mission(True)
        aad = self._aad2(token_id, category, kv)
        nonce = _secrets.token_bytes(12)
        ct = AESGCM(_hkdf(k, b"enc", salt=str(self.mission_id).encode("utf-8"))).encrypt(nonce, plain_bytes, aad)
        return "ENC:AEAD2:" + ":".join(_b64.b64encode(x).decode("ascii") for x in (aad, nonce, ct))

    def _dec_aead2(self, corps: str) -> str:
        import base64 as _b64
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        parts = corps.split(":")
        if len(parts) != 3:
            raise DechiffrementImpossible("format AEAD2 invalide")
        aad, nonce, ct = (_b64.b64decode(p, validate=True) for p in parts)
        meta = json.loads(aad.decode("utf-8"))
        if str(meta.get("mission_id")) != str(self.mission_id):
            raise DechiffrementImpossible("AEAD2 : mission differente")
        km = self._cle_mission(False)
        if km is None:
            raise DechiffrementImpossible("cle de mission detruite ou absente (CLM-004)")
        if int(meta.get("key_version", -1)) != km[1]:
            raise DechiffrementImpossible("AEAD2 : version de cle differente")
        enc = _hkdf(km[0], b"enc", salt=str(self.mission_id).encode("utf-8"))
        return AESGCM(enc).decrypt(nonce, ct, aad).decode("utf-8")

    def cloturer_mission(self) -> dict:
        """CLM-004/005/006 : detruit K_m AVANT toute autre purge, efface les alias (secure_delete), puis WAL
        TRUNCATE, VACUUM, et retire la mission du miroir `vault_wal.jsonl` (reecrit EN PLACE : pas de renommage,
        l'ACL du fichier est conservee, cf. MEM-EGRESS-004). Rend {statut: OK|INCOMPLETE, reste: [...]}, jamais OK
        si une etape reste. Drapeau OFF : comportement historique (`reset_mission`), statut INCOMPLETE dit."""
        if not _drapeau_cle_mission():
            self.reset_mission()
            return {"statut": "INCOMPLETE", "reste": ["drapeau LAFORGE_MEMBRANE_CLE_MISSION OFF : aucune cle detruite"]}
        reste: list[str] = []
        db = Path(self._db)
        # K_m d'abord (CLM-004) : _purger_mission_sqlite efface mission_keys AVANT alias_map, chacun commite.
        _purger_mission_sqlite(db, self.mission_id, reste)
        self._alias_cache.clear()
        self._reverse_cache.clear()
        self._one_way_hashes.clear()
        self._one_way_alias.clear()
        persist_dir = Path(os.environ.get("LAFORGE_PERSIST_DIR")
                           or str(Path(__file__).resolve().parent.parent / "nokido_persist"))
        wal, ck = persist_dir / "vault_wal.jsonl", persist_dir / "vault_checkpoint.json"
        _purger_mission_miroir(wal, self.mission_id, reste, jsonl=True)
        _purger_mission_miroir(ck, self.mission_id, reste, jsonl=False)
        # Sauvegardes de migration (`_sauvegarder_fichier` : <nom>.bak_<stamp>[_n]) : elles portent TOUTES les
        # missions -> on y purge la mission close, on ne supprime jamais le fichier (les autres missions y vivent).
        for base, kind in ((db, "sqlite"), (wal, "jsonl"), (ck, "checkpoint")):
            if not base.parent.is_dir():
                continue
            for bak in sorted(base.parent.glob(f"{base.name}.bak_*")):
                if bak.name.endswith(("-wal", "-shm")):
                    continue
                if kind == "sqlite":
                    _purger_mission_sqlite(bak, self.mission_id, reste)
                else:
                    _purger_mission_miroir(bak, self.mission_id, reste, jsonl=(kind == "jsonl"))
        return {"statut": "INCOMPLETE" if reste else "OK", "reste": reste}

    def reset_mission(self) -> None:
        """Efface tous les alias de la mission courante (nouvelle mission)."""
        with closing(sqlite3.connect(self._db)) as conn:
            conn.execute("DELETE FROM alias_map WHERE mission_id=?", (self.mission_id,))
            conn.commit()
        self._alias_cache.clear()
        self._reverse_cache.clear()
        self._one_way_hashes.clear()
        self._one_way_alias.clear()

    @classmethod
    def for_mission(cls, mission_id: str, **kwargs) -> "SovereignMembrane":
        """Factory — crée ou reprend une session existante."""
        return cls(mission_id=mission_id, **kwargs)


# ══════════════════════════════════════════════════════════════════════════════
# MIGRATION AT-REST (C30) + CLI
# ══════════════════════════════════════════════════════════════════════════════


def _purger_mission_sqlite(chemin: Path, mission_id: str, reste: list) -> None:
    """CLM-004/005 : efface la mission de `chemin` (mission_keys PUIS alias_map, chacun commite) sous secure_delete,
    puis WAL TRUNCATE, VACUUM, WAL TRUNCATE. Une table absente (sauvegarde ancienne) est sautee ; tout echec est DIT
    dans `reste`, jamais avale."""
    try:
        with closing(sqlite3.connect(chemin)) as conn:
            conn.execute("PRAGMA secure_delete=ON")
            presentes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table in ("mission_keys", "alias_map"):
                if table in presentes:
                    conn.execute(f"DELETE FROM {table} WHERE mission_id=?", (mission_id,))
                    conn.commit()
            for etape, sql in (("wal_checkpoint", "PRAGMA wal_checkpoint(TRUNCATE)"), ("vacuum", "VACUUM"),
                               ("wal_checkpoint final", "PRAGMA wal_checkpoint(TRUNCATE)")):
                row = conn.execute(sql).fetchone()
                if row is not None and row[0]:
                    reste.append(f"{chemin.name} {etape} : base occupee par un autre lecteur")
    except sqlite3.Error as exc:
        reste.append(f"{chemin.name} : {type(exc).__name__}, purge incomplete")


def _purger_mission_miroir(chemin: Path, mission_id: str, reste: list, jsonl: bool) -> None:
    """CLM-005 : retire la mission d'un miroir (`vault_wal.jsonl` ligne a ligne, ou `vault_checkpoint.json` liste),
    reecrit EN PLACE (pas de renommage : l'ACL du fichier est conservee, MEM-EGRESS-004). Echec DIT dans `reste`."""
    if not chemin.exists():
        return
    try:
        texte = chemin.read_text(encoding="utf-8")
        if jsonl:
            garde = []
            for ligne in texte.splitlines():
                try:
                    if json.loads(ligne).get("mission") == mission_id:
                        continue
                except (ValueError, AttributeError):
                    logging.getLogger(__name__).debug("%s : ligne illisible conservee", chemin.name)
                garde.append(ligne)
            sortie = "".join(x + "\n" for x in garde)
        else:
            records = _parse_checkpoint_json(texte)
            sortie = _serialize_checkpoint_json(
                [r for r in records if not (isinstance(r, dict) and r.get("mission") == mission_id)])
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(sortie)
    except (OSError, ValueError) as exc:
        reste.append(f"{chemin.name} : {type(exc).__name__}, mission non purgee")


def _drapeau_cle_mission() -> bool:
    """CLM-007 : interrupteur lu a CHAQUE appel ; OFF par defaut = AEAD1 historique inchange."""
    return (os.environ.get("LAFORGE_MEMBRANE_CLE_MISSION") or "").strip() == "1"


def _hkdf(ikm: bytes, info: bytes, salt: bytes = b"", length: int = 32) -> bytes:
    """HKDF-SHA256 (RFC 5869) par la bibliotheque `cryptography` (OpenSSF crypto_call : pas de reimplementation).
    NR : vecteur de test 1 de la RFC (CLM-002)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt or None, info=info).derive(ikm)


def _default_membrane_db() -> Path:
    return Path(__file__).resolve().parent.parent / "recon_silo" / "recon_data" / "membrane.db"


def _resolve_persist_dir(
    db_path: str | Path | None = None,
    persist_dir: str | Path | None = None,
) -> Path | None:
    if persist_dir is not None:
        return Path(persist_dir)
    env_dir = os.environ.get("LAFORGE_PERSIST_DIR")
    if env_dir:
        return Path(env_dir)
    racine = Path(__file__).resolve().parent.parent
    if db_path is None or Path(db_path).resolve() == _default_membrane_db().resolve():
        return racine / "nokido_persist"
    cand = Path(db_path).resolve().parent / "nokido_persist"
    return cand if cand.exists() else None


def _list_migration_targets(
    db_path: str | Path,
    persist_dir: Path | None,
) -> list[tuple[str, Path, str]]:
    db = Path(db_path)
    targets: list[tuple[str, Path, str]] = [("membrane.db", db, "sqlite")]
    if persist_dir is not None:
        wal = persist_dir / "vault_wal.jsonl"
        ckp = persist_dir / "vault_checkpoint.json"
        mirror_db = persist_dir / "membrane.db"
        if wal.exists():
            targets.append(("vault_wal.jsonl", wal, "wal_jsonl"))
        if ckp.exists():
            targets.append(("vault_checkpoint.json", ckp, "checkpoint_json"))
        if mirror_db.exists() and mirror_db.resolve() != db.resolve():
            targets.append(("persist/membrane.db", mirror_db, "sqlite"))
    return targets


def _est_en_clair(val: Any) -> bool:
    return isinstance(val, str) and not val.startswith("ENC:")


def _parse_wal_jsonl(raw: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if not isinstance(rec, dict):
            raise ValueError("entree WAL non objet")
        records.append(rec)
    return records


def _serialize_wal_jsonl(records: list[dict[str, Any]]) -> str:
    if not records:
        return ""
    return "\n".join(json.dumps(rec, ensure_ascii=False) for rec in records) + "\n"


def _parse_checkpoint_json(raw: str) -> list[dict[str, Any]]:
    if not raw.strip():
        return []
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("format checkpoint non liste")
    return data


def _serialize_checkpoint_json(records: list[dict[str, Any]]) -> str:
    return json.dumps(records, ensure_ascii=False)


def _compter_clairs_sqlite(db_path: Path) -> int:
    if not db_path.exists():
        return 0
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alias_map'"
        ).fetchone():
            return 0
        row = conn.execute(
            "SELECT COUNT(*) FROM alias_map WHERE original NOT GLOB 'ENC:*'"
        ).fetchone()
        return int(row[0]) if row else 0


def _compter_clairs_miroir(
    path: Path,
    parse_fn: Callable[[str], list[dict[str, Any]]],
) -> int:
    if not path.exists():
        return 0
    records = parse_fn(path.read_text(encoding="utf-8"))
    return sum(1 for rec in records if isinstance(rec, dict) and _est_en_clair(rec.get("real")))


def _copier_acl(src: Path, dst: Path) -> None:
    """Copie les permissions POSIX et la DACL Windows de `src` vers `dst`."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        SE_FILE_OBJECT = 1
        DACL_SECURITY_INFORMATION = 0x00000004
        PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
        UNPROTECTED_DACL_SECURITY_INFORMATION = 0x20000000
        SE_DACL_AUTO_INHERITED = 0x0400
        SE_DACL_PROTECTED = 0x1000
        ERROR_INSUFFICIENT_BUFFER = 122

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        advapi32.GetFileSecurityW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p,
            wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        ]
        advapi32.GetFileSecurityW.restype = wintypes.BOOL

        advapi32.SetFileSecurityW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p,
        ]
        advapi32.SetFileSecurityW.restype = wintypes.BOOL

        advapi32.GetSecurityDescriptorControl.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(wintypes.WORD), ctypes.POINTER(wintypes.DWORD),
        ]
        advapi32.GetSecurityDescriptorControl.restype = wintypes.BOOL

        advapi32.GetNamedSecurityInfoW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD

        advapi32.SetNamedSecurityInfoW.argtypes = [
            wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ]
        advapi32.SetNamedSecurityInfoW.restype = wintypes.DWORD

        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p

        needed = wintypes.DWORD(0)
        ok_size = advapi32.GetFileSecurityW(
            str(src), DACL_SECURITY_INFORMATION, None, 0, ctypes.byref(needed)
        )
        err = ctypes.get_last_error()
        if not ok_size and err != ERROR_INSUFFICIENT_BUFFER:
            raise OSError(err, f"GetFileSecurityW taille a echoue (err={err})")
        buf = ctypes.create_string_buffer(max(needed.value, 1))
        if not advapi32.GetFileSecurityW(
            str(src), DACL_SECURITY_INFORMATION, buf, needed.value, ctypes.byref(needed)
        ):
            err_get = ctypes.get_last_error()
            raise OSError(err_get, f"GetFileSecurityW a echoue (err={err_get})")

        control = wintypes.WORD(0)
        revision = wintypes.DWORD(0)
        if not advapi32.GetSecurityDescriptorControl(buf, ctypes.byref(control), ctypes.byref(revision)):
            raise OSError("GetSecurityDescriptorControl a echoue")

        if control.value & SE_DACL_AUTO_INHERITED:
            p_dacl = ctypes.c_void_p()
            p_sd = ctypes.c_void_p()
            rc = advapi32.GetNamedSecurityInfoW(
                str(src), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
                None, None, ctypes.byref(p_dacl), None, ctypes.byref(p_sd),
            )
            if rc != 0:
                raise OSError(rc, f"GetNamedSecurityInfoW a echoue (rc={rc})")
            try:
                sec_info = DACL_SECURITY_INFORMATION | (
                    PROTECTED_DACL_SECURITY_INFORMATION
                    if (control.value & SE_DACL_PROTECTED)
                    else UNPROTECTED_DACL_SECURITY_INFORMATION
                )
                rc_set = advapi32.SetNamedSecurityInfoW(
                    str(dst), SE_FILE_OBJECT, sec_info, None, None, p_dacl, None,
                )
                if rc_set != 0:
                    raise OSError(rc_set, f"SetNamedSecurityInfoW a echoue (rc={rc_set})")
            finally:
                if p_sd.value:
                    kernel32.LocalFree(p_sd)
        else:
            if not advapi32.SetFileSecurityW(str(dst), DACL_SECURITY_INFORMATION, buf):
                err_set = ctypes.get_last_error()
                raise OSError(err_set, f"SetFileSecurityW a echoue (err={err_set})")
    os.chmod(dst, stat.S_IMODE(src.stat().st_mode))


def _copie_fidele_avec_acl(src: Path, dst: Path) -> None:
    try:
        shutil.copyfile(src, dst)
        _copier_acl(src, dst)
        shutil.copystat(src, dst)
    except Exception:
        dst.unlink(missing_ok=True)
        raise
    if dst.stat().st_size != src.stat().st_size:
        dst.unlink(missing_ok=True)
        raise OSError("taille de sauvegarde incoherente")


def _sauvegarder_fichier(src: Path, stamp: str, kind: str) -> Path:
    """Cree une sauvegarde horodatee a cote de `src` (contenu identique, meme ACL)."""
    cand = src.with_name(f"{src.name}.bak_{stamp}")
    idx = 1
    while cand.exists():
        cand = src.with_name(f"{src.name}.bak_{stamp}_{idx}")
        idx += 1
    _copie_fidele_avec_acl(src, cand)
    if kind == "sqlite":
        for suffixe in ("-wal", "-shm"):
            sidecar = Path(f"{src}{suffixe}")
            if sidecar.exists():
                _copie_fidele_avec_acl(sidecar, cand.with_name(f"{cand.name}{suffixe}"))
    return cand


def _migrer_sqlite_db(
    db_path: Path,
    enc_fn: Callable[[str, str | None], str],
    dec_fn: Callable[[str, str | None], str],
) -> int:
    """Migre les originaux en clair d'une base SQLite en une transaction avec verification."""
    conn = sqlite3.connect(str(db_path))
    try:
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alias_map'"
        ).fetchone():
            return 0
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT rowid, mission_id, original, alias FROM alias_map WHERE original NOT GLOB 'ENC:*'"
        ).fetchall()
        if not rows:
            conn.rollback()
            return 0
        alias_counts = dict(
            conn.execute("SELECT alias, COUNT(*) FROM alias_map GROUP BY alias").fetchall()
        )
        a_verifier: list[tuple[int, str, str]] = []
        for rowid, row_mission, orig, alias in rows:
            aad_val = str(row_mission) if row_mission is not None else ""
            new_val = enc_fn(orig, aad_val)
            if not (isinstance(new_val, str) and new_val.startswith("ENC:")):
                raise RuntimeError("chiffrement invalide")
            if alias_counts.get(alias, 0) == 1:
                cur = conn.execute(
                    "UPDATE alias_map SET original=? WHERE alias=?",
                    (new_val, alias),
                )
            else:
                cur = conn.execute(
                    "UPDATE alias_map SET original=? WHERE rowid=?",
                    (new_val, rowid),
                )
            if cur.rowcount != 1:
                raise RuntimeError(f"mise a jour ambigue (rowcount={cur.rowcount})")
            a_verifier.append((rowid, aad_val, orig))

        for rowid, aad_val, orig in a_verifier:
            relu = conn.execute(
                "SELECT original FROM alias_map WHERE rowid=?",
                (rowid,),
            ).fetchone()
            if relu is None:
                raise RuntimeError("ligne migree introuvable")
            enc_relu = relu[0]
            if not (isinstance(enc_relu, str) and enc_relu.startswith("ENC:")):
                raise DechiffrementImpossible("ligne migree sans prefixe ENC:")
            if dec_fn(enc_relu, aad_val) != orig:
                raise DechiffrementImpossible("verification apres chiffrement echouee")

        conn.commit()
        logger.info(
            "[membrane] %d originaux migrés vers chiffrement (at-rest) sur %s",
            len(a_verifier),
            db_path.name,
        )
        return len(a_verifier)
    except Exception as exc:
        try:
            conn.rollback()
        except Exception:  # muet-ok : l'echec de migration est journalise juste en dessous
            pass
        logger.warning(
            "[membrane] échec migration sur %s (%s)",
            db_path.name,
            type(exc).__name__,
        )
        raise
    finally:
        conn.close()


def _migrer_miroir_json(
    path: Path,
    parse_fn: Callable[[str], list[dict[str, Any]]],
    serialize_fn: Callable[[list[dict[str, Any]]], str],
    enc_fn: Callable[[str, str | None], str],
    dec_fn: Callable[[str, str | None], str],
) -> int:
    """Migre les entrees en clair d'un miroir JSON/JSONL avec relecture verifiee avant remplacement."""
    tmp_path = path.with_name(f".{path.name}.migre_{os.getpid()}.tmp")
    try:
        records = parse_fn(path.read_text(encoding="utf-8"))
        a_verifier: list[tuple[int, str | None, str]] = []
        for idx, rec in enumerate(records):
            if isinstance(rec, dict) and _est_en_clair(rec.get("real")):
                orig = rec["real"]
                aad_val = str(rec["mission"]) if rec.get("mission") is not None else None
                new_val = enc_fn(orig, aad_val)
                if not (isinstance(new_val, str) and new_val.startswith("ENC:")):
                    raise RuntimeError("chiffrement invalide")
                rec["real"] = new_val
                a_verifier.append((idx, aad_val, orig))

        if not a_verifier:
            return 0

        tmp_path.write_text(serialize_fn(records), encoding="utf-8")
        re_records = parse_fn(tmp_path.read_text(encoding="utf-8"))
        for idx, aad_val, orig in a_verifier:
            if idx >= len(re_records) or not isinstance(re_records[idx], dict):
                raise RuntimeError("entree miroir introuvable apres relecture")
            enc_relu = re_records[idx].get("real")
            if not (isinstance(enc_relu, str) and enc_relu.startswith("ENC:")):
                raise DechiffrementImpossible("entree miroir sans prefixe ENC:")
            if dec_fn(enc_relu, aad_val) != orig:
                raise DechiffrementImpossible("verification miroir apres chiffrement echouee")

        _copier_acl(path, tmp_path)
        os.replace(tmp_path, path)
        logger.info(
            "[membrane] %d originaux migrés vers chiffrement (at-rest) sur %s",
            len(a_verifier),
            path.name,
        )
        return len(a_verifier)
    except Exception as exc:
        tmp_path.unlink(missing_ok=True)
        logger.warning(
            "[membrane] échec migration sur %s (%s)",
            path.name,
            type(exc).__name__,
        )
        raise


def _cli_migrer_alias_clairs(
    db_path: str | Path | None = None,
    persist_dir: str | Path | None = None,
    appliquer: bool = False,
    stream: Any = None,
) -> int:
    """Point d'entree CLI `migrer-alias-clairs` : comptage a blanc ou sauvegarde + migration verifiee."""
    out = stream if stream is not None else sys.stdout
    db = Path(db_path) if db_path is not None else _default_membrane_db()
    pdir = _resolve_persist_dir(db_path=db_path, persist_dir=persist_dir)
    targets = _list_migration_targets(db, pdir)

    try:
        counts: list[tuple[str, Path, str, int]] = []
        for label, chemin, kind in targets:
            if kind == "sqlite":
                n = _compter_clairs_sqlite(chemin)
            elif kind == "wal_jsonl":
                n = _compter_clairs_miroir(chemin, _parse_wal_jsonl)
            else:
                n = _compter_clairs_miroir(chemin, _parse_checkpoint_json)
            counts.append((label, chemin, kind, n))

        if not appliquer:
            total = sum(n for _, _, _, n in counts)
            for label, _, _, n in counts:
                print(f"{label}: {n}", file=out)
            print(f"total: {total}", file=out)
            return 0

        if sum(n for _, _, _, n in counts) == 0:
            for label, _, _, n in counts:
                print(f"{label}: {n}", file=out)
            print("total: 0", file=out)
            return 0

        stamp = time.strftime("%Y%m%d_%H%M%S")
        for _label, chemin, kind, n in counts:
            if n > 0 and chemin.exists():
                _sauvegarder_fichier(chemin, stamp, kind)

        def _enc_cls(plain: str, mission: str | None) -> str:
            return SovereignMembrane._enc_original(plain, aad=mission)

        def _dec_cls(blob: str, mission: str | None) -> str:
            return SovereignMembrane._dec_original(blob, aad=mission)

        migres: list[tuple[str, int]] = []
        for label, chemin, kind, n in counts:
            if n == 0 or not chemin.exists():
                migres.append((label, 0))
                continue
            if kind == "sqlite":
                m = _migrer_sqlite_db(chemin, _enc_cls, _dec_cls)
            elif kind == "wal_jsonl":
                m = _migrer_miroir_json(chemin, _parse_wal_jsonl, _serialize_wal_jsonl, _enc_cls, _dec_cls)
            else:
                m = _migrer_miroir_json(chemin, _parse_checkpoint_json, _serialize_checkpoint_json, _enc_cls, _dec_cls)
            migres.append((label, m))

        total = sum(m for _, m in migres)
        for label, m in migres:
            print(f"{label}: {m}", file=out)
        print(f"total: {total}", file=out)
        return 0
    except Exception as exc:
        logger.warning("[membrane] échec CLI migrer-alias-clairs (%s)", type(exc).__name__)
        return 1


def _demo() -> None:
    print("=== SovereignMembrane — Demo ===\n")

    membrane = SovereignMembrane.for_mission("demo_2026")

    # Données locales réelles
    real_prompt = (
        "La base de données sur localhost (exegol-tapple) refuse les connexions SSL. "
        "Le hostname est db.nokido.local et le cert est stocké dans /etc/ssl/certs/nokido.pem. "
        "CVE-2021-44228 a été détectée sur le service.\n"
        "Utilisateur : NOKIDO\\user. Token : ghp_DEMO_FACTICE_redacted_non_reel"  # dummy demo (placeholder non-matching, ex-PAT realiste bloque par egress gate)
    )

    print("📥 ORIGINAL (local):")
    print(f"  {real_prompt[:120]}...\n")

    # WRAP
    wrapped = membrane.wrap(real_prompt)
    print("📡 ENVOYÉ AU CLOUD (anonymisé):")
    print(f"  {wrapped.content[:120]}...")
    print(f"  Alias count: {wrapped.alias_count}")
    print(f"  Decoys (metadata only): {wrapped.decoy_meta[0][:50]}...\n")

    # Simule réponse cloud avec alias
    mock_response = (
        f"Vérifiez la configuration du certificat sur {list(membrane._alias_cache.values())[0] if membrane._alias_cache else 'SRV_NET_XXXXXX'}. "
        "Assurez-vous que le port 443 est ouvert et que TLS 1.2 est activé."
    )

    # UNWRAP
    restored = membrane.unwrap(mock_response)
    print("✅ RÉPONSE RESTITUÉE (réel):")
    print(f"  {restored[:120]}\n")

    # Rapport de session
    print("📊 Session report:")
    for k, v in membrane.session_report().items():
        print(f"  {k}: {v}")


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] == "migrer-alias-clairs":
        parser = argparse.ArgumentParser(prog="forge_sovereign_membrane.py migrer-alias-clairs")
        parser.add_argument("--appliquer", action="store_true", help="Sauvegarder puis migrer")
        parser.add_argument("--db", default=None, help="Chemin vers membrane.db")
        parser.add_argument("--persist-dir", default=None, help="Dossier des miroirs nokido_persist")
        ns = parser.parse_args(args_list[1:])
        return _cli_migrer_alias_clairs(
            db_path=ns.db,
            persist_dir=ns.persist_dir,
            appliquer=ns.appliquer,
        )
    if not args_list:
        _demo()
        return 0
    print(f"sous-commande inconnue: {args_list[0]}", file=sys.stderr)
    return 2


# ══════════════════════════════════════════════════════════════════════════════
# DEMO / TEST
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    raise SystemExit(main())

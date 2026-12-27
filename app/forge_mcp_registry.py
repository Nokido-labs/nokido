# -*- coding: utf-8 -*-
"""
FORGE INTELLIGENCE v3 [GREEN]
DATE:2026-04-25 | VER:v_forge_mcp_registry_v3
#FORGE:[score:96|agent:claude-opus-4.7|temp:0.00|risk:0.10|ast:OK|test:OK|lint:OK|color:GREEN|attempt:1]
CONTRAINTE: Unified Handler Registry with WebSearch & Agent RPC + SecretGuard

v3 (2026-04-25) :
  - Branchement de forge_secret_guard sur handle_read, handle_write,
    handle_run.python et handle_query
  - L'ancienne defense honeytoken (3 paths en dur, ring > 0) est retiree
    car contournee trivialement via run.python et SQL direct.
  - SecretGuard bloque MEME en RING 0 sauf attestation dev-mode armee
    est positionne explicitement.

v3.1 (2026-05-23) — Namespace structure + explanation field
  Pattern inspire de Cursor / Augment / Devin / Claude Code 2.0
  (cf. ai_prompts_landscape ingere dans RAG).

  Catégories namespace (forme canonique `forge.{cat}.{tool}`) :
    forge.code.*     : lecture/ecriture de fichiers (read, write, read_function_body, auto_test)
    forge.rag.*      : recherche RAG / SQL embeddings (rag, query, biblio)
    forge.hub.*      : etat hub et orchestration locale (hub, plan, execute, bundle, bundle_read, loop_orchestrate, orchestrate, react_orchestrate, route_dt, route_task, manage_forge_lifecycle, trigger_autonomous_evolution)
    forge.llm.*      : appels LLM (ask, ask_agent)
    forge.task.*     : cycle de vie taches + events (task, event, memory, agent_send, agent_recv, poll, index_result, search_recent)
    forge.run.*      : execution shell / python / sandbox (run, ps_run, ps_agent, secret)
    forge.graph.*    : graphe de code et CVE (graph_edge_score, graph_cve_propagate, graph_ppr)
    forge.net.*      : reseau et reconnaissance (netcfg, crawl, web_search, web_search_rag, research_agent, github, browser)
    forge.security.* : docker / skill marketplace (skill)
    forge.fs.*       : filesystem cross-platform (cross_platform_fs, auto_ingest)
    forge.meta.*     : meta-info agent (whoami, get_mode, set_mode, notify)

  Mapping complet -> voir `_NAMESPACE_ALIASES` plus bas.

  Backward-compat : les noms cours actuels (`read`, `run`, `rag`, ...) ET les
  variantes prefixees historiques (`forge_read`, `forge_rag`, ...) restent
  appelables sans changement. La fonction `resolve_tool_name()` normalise
  vers le nom interne court utilise par les handlers (`handle_<name>`).

  Champ `explanation` ajoute dans `inputSchema.properties` de tous les tools
  (string, optionnel pour 6 mois). Helper `enforce_explanation(args, mode=...)`
  permet de passer en mode "error" via env `LAFORGE_EXPLANATION_MODE=error`.
  `LAFORGE_EXPLANATION_MODE=error` rend le champ obligatoire ; aucune bascule datee n'est codee.
"""
from __future__ import annotations
__FORGE_COLOR__ = "GREEN"
__FORGE_TAGS__ = (
    "#FORGE:[score:96|agent:claude-opus-4.7|temp:0.00|risk:0.10|ast:OK|test:OK|lint:OK|color:GREEN|attempt:1]"
)

import asyncio
import importlib
import json
import re
import logging


def _module_github_app():
    """Point unique de resolution pour forge_github_app (monkey-patchable en test)."""
    try:
        return importlib.import_module("nokido_agent.app.forge_github_app")
    except ImportError:
        return importlib.import_module("app.forge_github_app")


def _module_oauth_route():
    """Point unique de resolution pour forge_oauth_route (monkey-patchable en test)."""
    try:
        return importlib.import_module("nokido_agent.app.forge_oauth_route")
    except ImportError:
        return importlib.import_module("app.forge_oauth_route")


_RE_JETONS_BOT = re.compile(
    r"(?:gh[psou]_[A-Za-z0-9_-]*|github_pat_[A-Za-z0-9_-]*"
    r"|-----BEGIN(?:[A-Z0-9 ]*-----[\s\S]*?(?:-----END[A-Z0-9 ]*-----|$))?"
    r"|eyJ[A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]*){0,2})"
)


def _masquer_jetons_detail(texte: str) -> str:
    """Retire tout motif de jeton (ghs_, ghp_, -----BEGIN, eyJ) d'un message d'erreur."""
    return _RE_JETONS_BOT.sub("[REDACTED]", str(texte or ""))


def _filtrer_sortie_recursif(
    obj: Any,
    redact_fn: Callable[..., tuple[str, dict]],
    outil: str = "?",
    bilan_acc: Optional[Dict[str, int]] = None,
) -> Any:
    """MEM-EGRESS-001 : applique `redact_fn` (`redact_tool_output`) récursivement sur
    str, dict (clés str et valeurs), list et tuple en préservant structure et types non-chaîne."""
    if isinstance(obj, str):
        if not obj:
            return obj
        redige, bilan = redact_fn(obj, outil=outil)
        if bilan_acc is not None and isinstance(bilan, dict):
            bilan_acc["secrets_rediges"] += int(bilan.get("secrets_rediges", 0) or 0)
            bilan_acc["dont_infrastructure"] += int(bilan.get("dont_infrastructure", 0) or 0)
            bilan_acc["dont_clefs_api"] += int(bilan.get("dont_clefs_api", 0) or 0)
        return redige
    if isinstance(obj, dict):
        return {
            (_filtrer_sortie_recursif(k, redact_fn, outil=outil, bilan_acc=bilan_acc) if isinstance(k, str) else k):
            _filtrer_sortie_recursif(v, redact_fn, outil=outil, bilan_acc=bilan_acc)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_filtrer_sortie_recursif(item, redact_fn, outil=outil, bilan_acc=bilan_acc) for item in obj]
    if isinstance(obj, tuple):
        return tuple(_filtrer_sortie_recursif(item, redact_fn, outil=outil, bilan_acc=bilan_acc) for item in obj)
    return obj
import os
import sqlite3
# 2026-10-02 : forge_intent_risk et non forge_spike_router, dont la tete importe torch -- chaque
# processus qui importait ce registre (le hub compris) chargeait torch, inutile a evaluate_intent.
from nokido_agent.app.forge_intent_risk import evaluate_intent

# Liste BLANCHE du garde d'intention (22/11) : seul un statut connu sain passe. Avant, seul
# `requires_negotiation` bloquait et {"status": "error"} (embedding absent) passait en silence.
INTENT_STATUTS_SAINS = frozenset({"safe", "degraded_ok"})


def intent_bloque(verdict) -> bool:
    """Vrai si le verdict d'evaluate_intent doit suspendre le dispatch (tout statut hors liste blanche)."""
    return not (isinstance(verdict, dict) and verdict.get("status") in INTENT_STATUTS_SAINS)


import threading
import time
import base64
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union
import hashlib
import hmac
import math
import uuid
from decimal import Decimal

# ── Accord lie au patch (RFC 8785 JCS + SHA-256) ──
# Un accord vaut pour le triplet (session, outil, sha256 du contenu canonique) et est a usage unique ;
# tout rejeu sur contenu modifie, autre session, autre outil ou second usage est refuse (fail-closed).
_ACCORDS_PATCH_VERROU = threading.Lock()
_ACCORDS_PATCH: Dict[str, Dict[str, Any]] = {}
_ACCORD_PATCH_TTL_DEFAUT_S = 300.0


def _jcs_nombre(v: float) -> str:
    """Flottant IEEE 754 selon RFC 8785 §3.2.2.3 (ECMAScript Number.toString)."""
    if math.isnan(v) or math.isinf(v):
        raise ValueError("RFC 8785 interdit NaN et Infinity")
    if v == 0.0:
        return "0"
    neg = v < 0
    dec = Decimal(repr(-v if neg else v)).normalize()
    tup = dec.as_tuple()
    digits = "".join(str(d) for d in tup.digits)
    k = len(digits)
    n = k + int(tup.exponent)
    if k <= n <= 21:
        corps = digits + ("0" * (n - k))
    elif 0 < n <= 21:
        corps = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        corps = "0." + ("0" * (-n)) + digits
    else:
        exp = n - 1
        signe_e = "+" if exp > 0 else ""
        corps = f"{digits}e{signe_e}{exp}" if k == 1 else f"{digits[0]}.{digits[1:]}e{signe_e}{exp}"
    return ("-" + corps) if neg else corps


def _jcs_encoder(valeur: Any) -> str:
    if valeur is None:
        return "null"
    if isinstance(valeur, bool):
        return "true" if valeur else "false"
    if isinstance(valeur, int):
        return str(valeur)
    if isinstance(valeur, float):
        return _jcs_nombre(valeur)
    if isinstance(valeur, str):
        return json.dumps(valeur, ensure_ascii=False)
    if isinstance(valeur, (list, tuple)):
        return "[" + ",".join(_jcs_encoder(x) for x in valeur) + "]"
    if isinstance(valeur, dict):
        for k in valeur.keys():
            if not isinstance(k, str):
                raise TypeError(f"RFC 8785 exige des cles str, recu {type(k).__name__}")
        cles = sorted(valeur.keys(), key=lambda s: s.encode("utf-16-be"))
        return "{" + ",".join(f"{json.dumps(k, ensure_ascii=False)}:{_jcs_encoder(valeur[k])}" for k in cles) + "}"
    raise TypeError(f"Type non serialisable en JSON RFC 8785 : {type(valeur).__name__}")


def canonique_rfc8785(valeur: Any) -> bytes:
    """Octets UTF-8 canoniques selon RFC 8785 (JSON Canonicalization Scheme)."""
    return _jcs_encoder(valeur).encode("utf-8")


def sha256_canonique_rfc8785(valeur: Any) -> str:
    """Empreinte SHA-256 hexadecimale du contenu canonique RFC 8785."""
    return hashlib.sha256(canonique_rfc8785(valeur)).hexdigest()


def _session_courante(agent: str = "", args: Optional[Dict[str, Any]] = None) -> str:
    """Identifiant de session MCP courant (args._meta / canal SSE / agent)."""
    a = args if isinstance(args, dict) else {}
    meta = a.get("_meta") if isinstance(a.get("_meta"), dict) else {}
    for candidat in (meta.get("session_id"), meta.get("mcp_session_id"),
                     a.get("_session_id"), a.get("_br_session_id")):
        if isinstance(candidat, str) and candidat.strip():
            return candidat.strip()
    try:
        from nokido_agent.app import forge_mcp_elicitation as _eli_s

        canal = _eli_s._CANAL.get()
        if canal is not None and getattr(canal, "session_id", ""):
            return str(canal.session_id).strip()
    except Exception:  # noqa: BLE001  # muet-ok : canal absent hors flux SSE = cas nominal, repli agent ci-dessous
        pass
    ag = str(agent or a.get("_br_agent") or a.get("agent") or "").strip()
    return f"agent:{ag.upper()}" if ag else ""


def _purger_accords_patch(maintenant: float) -> None:
    for k in [k for k, v in _ACCORDS_PATCH.items() if v.get("expire_a", 0.0) < maintenant]:
        _ACCORDS_PATCH.pop(k, None)


def enregistrer_accord_patch(session: str, outil: str, contenu: Any, *,
                             ttl_s: float = _ACCORD_PATCH_TTL_DEFAUT_S,
                             preuve_owner: Any = None) -> Dict[str, Any]:
    """Enregistre un accord a usage unique lie a (session, outil, sha256 RFC 8785 du contenu).

    Exige `preuve_owner` : jeton emis par une confirmation owner ACCEPTEE (forge_mcp_elicitation), consomme ici.
    Sans preuve valide : ValueError (fail-closed)."""
    from nokido_agent.app import forge_mcp_elicitation as _eli
    if not _eli.consommer_preuve_owner(preuve_owner):
        raise ValueError("REFUS : un accord ne naît que d'une confirmation owner (preuve absente/invalide)")
    sess_n = str(session or "").strip()
    outil_n = str(outil or "").strip()
    if not sess_n or not outil_n:
        raise ValueError("session et outil requis pour enregistrer un accord")
    sha = sha256_canonique_rfc8785(contenu)
    maintenant = time.time()
    entree = {
        "accord_id": "accord-" + uuid.uuid4().hex[:16],
        "session": sess_n,
        "outil": outil_n,
        "sha256": sha,
        "expire_a": maintenant + max(1.0, float(ttl_s)),
        "consomme": False,
    }
    with _ACCORDS_PATCH_VERROU:
        _purger_accords_patch(maintenant)
        _ACCORDS_PATCH[entree["accord_id"]] = entree
    return dict(entree)


def verifier_et_consommer_accord_patch(accord_id: Any, session: Optional[str], outil: str, contenu: Any,
                                       *, consommer: bool = True) -> tuple[bool, str]:
    """Verifie (et consomme si consommer=True) qu'un accord vaut pour (session, outil, sha256 RFC 8785)."""
    if not isinstance(accord_id, str) or not accord_id.strip():
        return False, "REFUS : accord_id absent ou invalide"
    aid = accord_id.strip()
    outil_n = str(outil or "").strip()
    if not outil_n:
        return False, "REFUS : outil non renseigne pour verification d'accord"
    try:
        sha_actuel = sha256_canonique_rfc8785(contenu)
    except (TypeError, ValueError) as exc:
        return False, f"REFUS : contenu non canonisable RFC 8785 ({exc})"
    maintenant = time.time()
    with _ACCORDS_PATCH_VERROU:
        _purger_accords_patch(maintenant)
        entree = _ACCORDS_PATCH.get(aid)
        if entree is None:
            return False, "REFUS : accord inconnu ou expire"
        if entree.get("consomme"):
            return False, "REFUS : accord deja consomme (rejeu interdit)"
        if session is not None:
            sess_n = str(session).strip()
            if not sess_n or not hmac.compare_digest(entree["session"], sess_n):
                return False, "REFUS : accord lie a une autre session"
        if not hmac.compare_digest(entree["outil"], outil_n):
            return False, "REFUS : accord lie a un autre outil"
        if not hmac.compare_digest(entree["sha256"], sha_actuel):
            return False, "REFUS : patch/contenu modifie apres accord (sha256 RFC 8785 diverge)"
        if consommer:
            entree["consomme"] = True
    return True, "ok"


# 13/12 (owner « les deux ») : repli TRAY d'une negociation du pare-feu d'intention. Claude Code 2.1.346 ne rend pas
# la reponse MRTR (config/mrtr_liste_blanche.json, essai du 13/12) : l'elicitation est INDISPONIBLE. La decision
# `negociation-pare-feu` est deposee au tray ; sur le Oui, une preuve owner devient un accord a usage unique lie a
# (session, outil, sha256 RFC 8785 des arguments) -- la primitive d'accord ci-dessus, pas un systeme parallele.
# L'agent relance le MEME appel avec `_accord_negociation=<ordre>` ; rejeu ou argument modifie = refus.
_NEGO_TTL_S = 900.0
_NEGO_ACCORDS: Dict[str, str] = {}
_NEGO_CLE = "_accord_negociation"


def _contenu_negociation(outil: str, args: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Ce que l'owner approuve : l'outil et ses arguments METIER (sans `explanation` ni cles techniques `_*`)."""
    a = args if isinstance(args, dict) else {}
    return {"outil": str(outil or ""),
            "arguments": {k: v for k, v in a.items() if not str(k).startswith("_") and k != "explanation"}}


def _intention_derivee(agent: str, outil: str, a: Dict[str, Any]) -> str:
    """Intention d'un appelant INTERNE connu qui ne declare pas d'`explanation` ; chaine vide sinon."""
    import re as _re_int
    if str(outil) == "rag" and str(a.get("action")) == "index" and str(agent).upper() == "POST_COMMIT":
        tid = str(a.get("task_id") or "")
        fic = _re_int.search(r"^FILE:\s*(\S+)", str(a.get("result") or ""))
        morceau = _re_int.search(r"_(p\d+)$", tid)
        return "reindexer dans le RAG local (aucun envoi externe) %s de %s, apres un commit" % (
            ("le morceau " + morceau.group(1)) if morceau else "un morceau", fic.group(1) if fic else (tid or "?"))
    return ""


def _texte_negociation(agent: str, outil: str, args: Optional[Dict[str, Any]], intent_check: Any) -> str:
    """Ce que l'owner LIT avant de trancher une negociation (tray ou elicitation). Owner 13/12 : « l'intention devrait
    etre affichee plutot que la requete » -- 5 negociations POST_COMMIT ce jour-la, illisibles sans demander a l'agent.
    Ordre : intention (`explanation`, sinon derivee, sinon « non declaree », dit), auteur, motif du blocage, requete
    brute en dernier. Le CONTENU approuve (`_contenu_negociation`, empreinte de l'accord) ne change pas.
    NR tests/nr/test_negociation_intention_affichee_nr.py."""
    import json as _json_int
    a = args if isinstance(args, dict) else {}
    ic = intent_check if isinstance(intent_check, dict) else {}
    intention = (str(a.get("explanation") or "").strip() or _intention_derivee(agent, outil, a)
                 or "non declaree par l'appelant (aucun champ explanation)")
    motif = str(ic.get("ai_justification") or ic.get("categorie") or "?")
    requete = _json_int.dumps(_contenu_negociation(outil, a)["arguments"], ensure_ascii=False, default=str)
    return ("INTENTION : %s | PAR : %s via %s | BLOQUE CAR : %s | REQUETE : %s"
            % (intention[:220], agent, outil, motif[:180], requete))[:480]


def _decideur_negociation(cible: str, oui: bool, parametres: Optional[Dict[str, Any]] = None,
                          ordre_id: str = "") -> Dict[str, Any]:
    """Decideur tray de `negociation-pare-feu` : sur le Oui, preuve owner -> accord a usage unique."""
    try:
        from nokido_agent.app import forge_ordres_bureau as _ob
    except ImportError:  # muet-ok : nom d'import des tests
        from app import forge_ordres_bureau as _ob
    err = _ob.consommer_empreinte(ordre_id, parametres)
    if not oui:
        return {"ok": False, "accorde": False, "decision": "refuse par l'owner"}
    if err:
        return {"ok": False, "accorde": False, "error": err}
    p = parametres if isinstance(parametres, dict) else {}
    if not (p.get("session") and p.get("outil") and isinstance(p.get("contenu"), dict)):
        return {"ok": False, "accorde": False, "error": "parametres_invalides"}
    from nokido_agent.app import forge_mcp_elicitation as _eli
    entree = enregistrer_accord_patch(p["session"], p["outil"], p["contenu"], ttl_s=_NEGO_TTL_S,
                                      preuve_owner=_eli.emettre_preuve_owner())
    with _ACCORDS_PATCH_VERROU:
        _NEGO_ACCORDS[str(ordre_id)] = entree["accord_id"]
    logger.warning("[intent] negociation %s ACCORDEE au tray (ordre %s) : %s pour %s",
                   cible, ordre_id, p["outil"], p.get("agent"))
    return {"ok": True, "accorde": True, "ordre": ordre_id,
            "relancer": "meme appel avec %s=%s (une fois, 15 min)" % (_NEGO_CLE, ordre_id)}


def _armer_decideur_negociation() -> None:
    try:
        try:
            from nokido_agent.app import forge_ordres_bureau as _ob
        except ImportError:  # muet-ok : nom d'import des tests
            from app import forge_ordres_bureau as _ob
        _ob.enregistrer_decideur("negociation-pare-feu", _decideur_negociation)
    except Exception as exc:  # noqa: BLE001 -- dit : sans decideur, le tray refusera (« aucun decideur »)
        import logging as _lg_nego  # logger local : appele a l'import, avant toute autre definition
        _lg_nego.getLogger(__name__).warning("[intent] decideur negociation-pare-feu non arme : %s",
                                             type(exc).__name__)


_armer_decideur_negociation()


def _extra_args_trusted_script(args: Dict[str, Any]) -> List[str]:
    """Parse script_args/args de trusted_script de facon deterministe."""
    raw = args.get("script_args")
    if raw is None:
        raw = args.get("args")
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if isinstance(raw, str) and raw.strip():
        import shlex as _shlex

        s = raw.strip()
        if s[0] == "[" and s[-1] == "]":
            inner = s[1:-1].strip()
            return [p.strip().strip("'\"") for p in inner.split(",") if p.strip()]
        return _shlex.split(s)
    return []


def _contenu_canonique_integrer(val: Dict[str, Any], depot: Path,
                                args: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Objet canonique (parametres + empreintes des fichiers du patch) pour run:integrer."""
    a = args if isinstance(args, dict) else {}
    mode = str(val.get("mode") if "mode" in val else a.get("mode", "reconcilier"))
    sha = val.get("sha") if "sha" in val else a.get("sha")
    base = val.get("base") if "base" in val else a.get("base")
    sauv = val.get("sauvegarde") if "sauvegarde" in val else a.get("sauvegarde")

    def _norm(p: str) -> str:
        s = p.replace("\\", "/")
        while s.startswith("./"):
            s = s[2:]
        return s

    if isinstance(sauv, str):
        sauv = _norm(sauv)

    def _liste(cle: str) -> list:
        src = val.get(cle) if cle in val else (a.get(cle) or [])
        if isinstance(src, str):
            try:
                dec = json.loads(src)
                src = dec if isinstance(dec, list) else []
            except ValueError:
                src = []
        return [_norm(x) for x in src if isinstance(x, str)]

    fichiers = sorted(_liste("fichiers"))
    tests = _liste("tests")
    empreintes: Dict[str, Optional[str]] = {}
    if mode == "reconcilier_sauvegarde" and isinstance(sauv, str) and sauv:
        try:
            d_sauv = (depot / sauv).resolve()
            sauv_root = (depot / "sandbox" / "sauvegardes_executeurs").resolve()
            if d_sauv.is_relative_to(sauv_root):
                man = d_sauv / "manifeste.json"
                empreintes["__manifeste__"] = hashlib.sha256(man.read_bytes()).hexdigest() if man.is_file() else None
                for f in fichiers:
                    p = (d_sauv / f).resolve()
                    empreintes[f] = (hashlib.sha256(p.read_bytes()).hexdigest()
                                     if p.is_relative_to(d_sauv) and p.is_file() else None)
        except OSError:
            empreintes["__erreur_lecture__"] = "oserror"
    elif mode in ("reconcilier", "verifier_livraison") and isinstance(sha, str) and sha:
        if (depot / ".git").exists():
            import subprocess as _sp_i

            try:
                p_c = _sp_i.run(["git", "-C", str(depot), "rev-parse", "--verify", f"{sha}^{{commit}}"],
                                capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace")
                empreintes["__commit__"] = (p_c.stdout or "").strip() if p_c.returncode == 0 else None
                for f in fichiers:
                    p_b = _sp_i.run(["git", "-C", str(depot), "rev-parse", f"{sha}:{f}"],
                                    capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace")
                    empreintes[f] = (p_b.stdout or "").strip() if p_b.returncode == 0 else None
            except OSError:
                empreintes["__erreur_git__"] = "oserror"
    return {
        "mode": mode, "sha": sha, "base": base, "sauvegarde": sauv, "fichiers": fichiers, "tests": tests,
        "sujet": str(val.get("sujet") if "sujet" in val else (a.get("sujet", "") or "")),
        "agent": str(val.get("agent") or a.get("agent") or ""),
        "apply": bool(val.get("apply", a.get("apply", True))),
        "allow_critical": bool(val.get("allow_critical", a.get("allow_critical", False))),
        "empreintes_fichiers": empreintes,
    }

# On s'assure que le path est correct pour les imports internes
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "app") not in os.sys.path:
    os.path.sys.path.insert(0, str(ROOT / "app"))

from nokido_agent.app.forge_state_manager import get_state_manager

# v3 : import du SecretGuard
from nokido_agent.app.forge_secret_guard import (
    SecretGuardViolation,
    assert_can_read,
    assert_can_write,
    sanitize_python_code,
    sanitize_sql,
)
# JsonQueryTool importé en LAZY dans handle_query_json (rend solide : un module
# tool optionnel cassé ne doit JAMAIS faire tomber l'import du gate -> hub fail-closed)

from nokido_agent.app.forge_goap import GoalPlanner, execute_plan

from nokido_agent.app.forge_lifecycle_tool import handle_manage_forge_lifecycle
from nokido_agent.app.forge_extern_patterns import query_extern_pattern

logger = logging.getLogger("Nokido.MCP.Registry")


# ─── NAMESPACE STRUCTURE (v3.1) ──────────────────────────────────────────────
# Mapping : nom expose externe -> nom interne court (handler = handle_<short>).
# Trois familles de cles :
#   1. forme canonique         "forge.code.read"  -> "read"
#   2. alias historique prefix "forge_read"       -> "read"
#   3. identite (passthrough)  "read"             -> "read"  (couvre par defaut)
#
# Ajouter une entree ici suffit a exposer un nouvel alias ; les handlers
# (handle_<short>) ne bougent pas. Source de verite pour les clients :
# preferer la forme canonique forge.{cat}.{tool}.
_NAMESPACE_ALIASES: Dict[str, str] = {
    # ── forge.code.* ────────────────────────────────────────────────────────
    "forge.code.read": "read",
    "forge.code.read_function_body": "read_function_body",
    "forge.code.write": "write",
    "forge.code.auto_test": "auto_test",
    "forge.code.get_file_skeleton": "get_file_skeleton",
    "forge.code.get_function_dependencies": "get_function_dependencies",
    "forge_read": "read",
    "forge_read_function_body": "read_function_body",
    "forge_write": "write",
    "forge_auto_test": "auto_test",
    "forge_get_file_skeleton": "get_file_skeleton",
    "forge_get_function_dependencies": "get_function_dependencies",
    "forge.code.introspect": "introspect",
    "forge_introspect": "introspect",
    # ── forge.json.* ────────────────────────────────────────────────────────
    "forge.json.query": "query_json",
    "query_json": "query_json",
    # ── forge.swarm.* ───────────────────────────────────────────────────────
    "forge.swarm.blackboard_read_zone": "blackboard_read_zone",
    "forge.swarm.blackboard_propose_fact": "blackboard_propose_fact",
    "forge_blackboard_read_zone": "blackboard_read_zone",
    "forge_blackboard_propose_fact": "blackboard_propose_fact",
    # ── forge.meta.* (observabilité) ──
    "forge.meta.forge_stats": "forge_stats",
    "forge.meta.stats": "forge_stats",
    # ── forge.rag.* ─────────────────────────────────────────────────────────
    "forge.rag.rag": "rag",
    "forge.rag.query": "query",
    "forge.rag.biblio": "biblio",
    "forge.rag.search": "rag",
    "forge.rag.fts": "query",
    "forge_rag": "rag",
    "forge_rag_query": "rag",
    "forge_rag_search": "rag",
    "forge_rag_fts": "query",
    "forge_query": "query",
    "forge_biblio": "biblio",
    # ── forge.hub.* ─────────────────────────────────────────────────────────
    "forge.hub.hub": "hub",
    "forge.hub.plan": "plan",
    "forge.hub.execute": "execute",
    "forge.hub.bundle": "bundle",
    "forge.hub.bundle_read": "bundle_read",
    "forge.hub.orchestrate": "orchestrate",
    "forge.hub.react_orchestrate": "react_orchestrate",
    "forge.hub.loop_orchestrate": "loop_orchestrate",
    "forge.hub.route_dt": "route_dt",
    "forge.hub.route_task": "route_task",
    "forge.hub.manage_forge_lifecycle": "manage_forge_lifecycle",
    "forge.hub.trigger_autonomous_evolution": "trigger_autonomous_evolution",
    "forge_hub": "hub",
    "forge_plan": "plan",
    "forge_execute": "execute",
    "forge_bundle": "bundle",
    "forge_bundle_read": "bundle_read",
    "forge_orchestrate": "orchestrate",
    "forge_react_orchestrate": "react_orchestrate",
    "forge_loop_orchestrate": "loop_orchestrate",
    "forge_route_dt": "route_dt",
    "forge_route_task": "route_task",
    "forge_manage_forge_lifecycle": "manage_forge_lifecycle",
    "forge_trigger_autonomous_evolution": "trigger_autonomous_evolution",
    # ── forge.llm.* ─────────────────────────────────────────────────────────
    "forge.llm.ask": "ask",
    "forge.llm.ask_agent": "ask_agent",
    "forge_ask": "ask",
    "forge_ask_agent": "ask_agent",
    # ── forge.task.* ────────────────────────────────────────────────────────
    "forge.task.task": "task",
    "forge.task.event": "event",
    "forge.task.memory": "memory",
    "forge.task.agent_send": "agent_send",
    "forge.task.agent_recv": "agent_recv",
    "forge.task.poll": "poll",
    "forge.task.index_result": "index_result",
    "forge.task.search_recent": "search_recent",
    "forge_task": "task",
    "forge_event": "event",
    "forge_memory": "memory",
    "forge_agent_send": "agent_send",
    "forge_agent_recv": "agent_recv",
    "forge_poll": "poll",
    "forge_index_result": "index_result",
    "forge_search_recent": "search_recent",
    # ── forge.run.* ─────────────────────────────────────────────────────────
    "forge.run.run": "run",
    "forge.run.ps_run": "ps_run",
    "forge.run.ps_agent": "ps_agent",
    "forge.run.secret": "secret",
    "forge_run": "run",
    "forge_ps_run": "ps_run",
    "forge_ps_agent": "ps_agent",
    "forge_secret": "secret",
    # ── forge.graph.* ───────────────────────────────────────────────────────
    "forge.graph.edge_score": "graph_edge_score",
    "forge.graph.cve_propagate": "graph_cve_propagate",
    "forge.graph.ppr": "graph_ppr",
    "forge_graph_edge_score": "graph_edge_score",
    "forge_graph_cve_propagate": "graph_cve_propagate",
    "forge_graph_ppr": "graph_ppr",
    # ── forge.net.* ─────────────────────────────────────────────────────────
    "forge.net.netcfg": "netcfg",
    "forge.net.crawl": "crawl",
    "forge.net.web_search": "web_search",
    "forge.net.web_search_rag": "web_search_rag",
    "forge.net.research_agent": "research_agent",
    "forge.net.github": "github",
    "forge.net.browser": "browser",
    "forge_netcfg": "netcfg",
    "forge_crawl": "crawl",
    "forge_web_search": "web_search",
    "forge_web_search_rag": "web_search_rag",
    "forge_research_agent": "research_agent",
    "forge_github": "github",
    "forge_browser": "browser",
    "forge.security.skill": "skill",
    "forge_skill": "skill",
    # ── forge.fs.* ──────────────────────────────────────────────────────────
    "forge.fs.cross_platform_fs": "cross_platform_fs",
    "forge.fs.auto_ingest": "auto_ingest",
    "forge_cross_platform_fs": "cross_platform_fs",
    "forge_auto_ingest": "auto_ingest",
    # ── forge.meta.* ────────────────────────────────────────────────────────
    "forge.meta.whoami": "whoami",
    "forge.meta.get_mode": "get_mode",
    "forge.meta.set_mode": "set_mode",
    "forge.meta.notify": "notify",
    "forge_whoami": "whoami",
    "forge_get_mode": "get_mode",
    "forge_set_mode": "set_mode",
    "forge_notify": "notify",
    "forge.code.agy_run": "agy_run",
    "forge_agy_run": "agy_run",
    "forge.meta.agy_config": "agy_config",
    "forge_agy_config": "agy_config",
    "forge.meta.acp": "acp",
    "forge_acp": "acp",
    "forge.fs.agy_add_dir": "agy_add_dir",
    "forge_agy_add_dir": "agy_add_dir",
}


# Memes points de code que l'ancienne boucle caractere par caractere (audit externe v0.21.0,
# 2026-11-13) : bloc TAG U+E0000..U+E007F, invisibles U+200B..U+200F, U+2060, U+FEFF. La classe
# est construite par chr() : aucun caractere invisible ni echappement ambigu dans le source.
_UNICODE_FORBIDDEN_RE = re.compile("[%s-%s%s-%s%s%s]" % (
    chr(0xE0000), chr(0xE007F), chr(0x200B), chr(0x200F), chr(0x2060), chr(0xFEFF)))


def check_unicode_concealment(val: Any) -> tuple[bool, str]:
    """Scan récursif pour le bloc Unicode TAG (U+E0000 - U+E007F) et les invisibles.
    Retourne (détecté, raison).
    """
    if isinstance(val, str):
        m = _UNICODE_FORBIDDEN_RE.search(val)
        if m:
            cp = ord(m.group(0))
            if 0xE0000 <= cp <= 0xE007F:
                return True, f"U+{cp:X} (Unicode TAG-block)"
            return True, f"U+{cp:X} (Invisible)"
        return False, ""
    elif isinstance(val, dict):
        for k, v in val.items():
            ok, reason = check_unicode_concealment(k)
            if ok:
                return True, f"clé '{k}': {reason}"
            ok, reason = check_unicode_concealment(v)
            if ok:
                return True, f"valeur sous '{k}': {reason}"
    elif isinstance(val, list):
        for idx, item in enumerate(val):
            ok, reason = check_unicode_concealment(item)
            if ok:
                return True, f"élément [{idx}]: {reason}"
    return False, ""


def resolve_tool_name(name: str) -> str:
    """Normalise un nom de tool vers le nom interne court.

    >>> resolve_tool_name("forge.code.read")
    'read'
    >>> resolve_tool_name("forge_read")
    'read'
    >>> resolve_tool_name("read")
    'read'
    >>> resolve_tool_name("inconnu")
    'inconnu'
    """
    if not isinstance(name, str):
        return name
    return _NAMESPACE_ALIASES.get(name, name)


# Message rendu par `dispatch` pour un nom sans handler ni route. CONSTANTE partagee avec
# `classer_retour_intent` : si le libelle change, la classification suit au lieu de rouvrir
# le faux succes en silence (NR test_goap_outil_inconnu_failclosed_nr).
OUTIL_INCONNU = "Outil inconnu"
# Outils du gateway Docker MCP (docker_*) : ring minimal par defaut (owner 28/10, inventaire mesure : 8 outils dont
# mcp-add et code-mode). 1 = les clients ring 1 y accedent VIA le hub ; surcharge par outil dans _TOOL_MIN_RING.
_DOCKER_PROXY_MIN_RING = 1
_PREFIXES_ECHEC_INTENT = ("ERR", "SECURITY", "SECRET GUARD", "FAIL", OUTIL_INCONNU)


def classer_retour_intent(res: Any, intent: Dict[str, Any]) -> Dict[str, Any]:
    """Retour de `dispatch` -> reponse JSON-RPC pour forge_goap.execute_plan.

    Seul classement des outils `plan` (execute=true) et `execute`. Un intent GOAP porte un nom
    de forge_trajectory.ALLOWED_METHODS ; 14 des 23 n'ont pas d'outil MCP homonyme (mesure du
    2026-09-27) et `dispatch` rend alors OUTIL_INCONNU, chaine sans prefixe d'erreur que
    l'ancien classement prenait pour un succes (pas `completed`). Fail-closed : c'est une erreur.
    """
    if str(res).startswith(_PREFIXES_ECHEC_INTENT):
        return {"jsonrpc": "2.0", "id": intent.get("id"),
                "error": {"code": -32003, "message": str(res)}}
    if isinstance(res, dict) and res.get("error"):
        return res
    return {"jsonrpc": "2.0", "id": intent.get("id"), "result": res}


def enforce_explanation(call: Dict[str, Any], mode: str = "warn") -> None:
    """Verifie la presence d'un champ `explanation` dans les arguments d'un
    appel de tool (pattern Cursor / Augment / Claude Code 2.0).

    Args:
        call: dict avec au moins `name` et `arguments` (ou les args directs).
        mode: "warn" (defaut) emet un log warning si absent ; "error" leve
              ValueError. Permet une transition douce.

    Variable d'env `LAFORGE_EXPLANATION_MODE` (warn|error) override `mode`.
    """
    env_mode = os.environ.get("LAFORGE_EXPLANATION_MODE", "").strip().lower()
    if env_mode in ("warn", "error"):
        mode = env_mode
    if not isinstance(call, dict):
        return
    # accepte les 2 formes : {"name":..., "arguments":{...}} OU args directs
    args = call.get("arguments") if isinstance(call.get("arguments"), dict) else call
    name = call.get("name", "?")
    has_expl = isinstance(args, dict) and bool(str(args.get("explanation", "") or "").strip())
    if has_expl:
        return
    msg = (
        f"[explanation-missing] tool '{name}' appele sans champ "
        f"`explanation` (pattern Cursor/Augment). LAFORGE_EXPLANATION_MODE=error le rend obligatoire."
    )
    if mode == "error":
        raise ValueError(msg)
    # log-once PAR TOOL (anti-firehose : ce warning par tool-call a contribué aux 47GB
    # de log -> fuite superviseur). Dédup sur le logger singleton.
    _seen = getattr(logger, "_no_expl_seen", None)
    if _seen is None:
        _seen = logger._no_expl_seen = set()
    if name not in _seen:
        _seen.add(name)
        logger.warning(msg)


_WHOAMI_HEALTHY_STATES = {"running", "sleeping", "starting", "disabled"}
_WHOAMI_HARD_STATES = ("crashed", "quarantine", "error", "failed")


def piliers_endormis_par_regulation(drapeaux: dict, voulue) -> set:
    """Piliers a la demande qu'AUCUNE intention fraiche ne reclame : le keeper les eteint (« INUTILE »). Pur.

    `drapeaux` : {service: fichier .wanted} (forge_llama_keeper._DRAPEAU_PAR_SERVICE) ; `voulue(fichier)` : la
    politique de fraicheur du keeper (_intention_voulue), jamais une copie. Derogation owner 30/10.
    """
    return {nom for nom, drapeau in (drapeaux or {}).items() if not voulue(drapeau)}


def whoami_piliers_endormis(services: dict, endormis) -> list:
    """Piliers ARRETES par la regulation, gardes VISIBLES avec leur compteur (un battement reste lisible). Pur."""
    out = []
    for name in sorted(set(endormis or ())):
        sv = (services or {}).get(name)
        if isinstance(sv, dict) and sv.get("status") == "stopped":
            out.append({"service": name, "status": "stopped", "restarts": sv.get("restarts", 0),
                        "motif": "eteint par la regulation (aucune intention fraiche)"})
    return out


def whoami_degraded_services(services: dict, desactives=None, endormis=None) -> list:
    """Services hors états sains, depuis le dict /supervisor/status. Pur (testable).

    `desactives` : noms declares `disabled = true` dans services.toml. Le superviseur ne publie pas ce drapeau :
    un service a la demande ARRETE sortait « stopped », donc degrade (NokidoEmbedTrigger, 18/10). Seul l'arret est
    explique par la politique ; un crash reste degrade. DISABLED_BY_POLICY n'est pas une panne.
    `endormis` : piliers qu'aucune intention fraiche ne reclame (piliers_endormis_par_regulation). Meme regle :
    seul l'arret est excuse (30/10 : NokidoLlamaEmbed eteint par le keeper, whoami conseillait « restart »).
    """
    desactives = set(desactives or ())
    endormis = set(endormis or ())
    out = []
    for name, sv in (services or {}).items():
        st = (sv.get("status") if isinstance(sv, dict) else None) or "?"
        if (name in desactives or name in endormis) and st == "stopped":
            continue
        if st not in _WHOAMI_HEALTHY_STATES:
            out.append(
                {
                    "service": name,
                    "status": st,
                    "restarts": (sv.get("restarts", 0) if isinstance(sv, dict) else 0),
                }
            )
    return out


def whoami_health_actions(degraded: list, limit: int = 4) -> list:
    """Actions restart pour services ayant ESSAYÉ et échoué (restarts>0) ou état dur.
    Ignore les essential=false cleanement idle (restarts=0). Pur (testable)."""
    return [
        {
            "cmd": f'run action=trusted_script path=tools/forge_supervisor_ctl.py script_args="restart {d["service"]}"',
            "why": f'{d["service"]} {d["status"]} (restarts={d["restarts"]}) — infra degradee',
        }
        for d in degraded
        if d.get("restarts", 0) > 0 or d.get("status") in _WHOAMI_HARD_STATES
    ][:limit]


def whoami_eval_agents(online_rows: list, attendus: list | None = None) -> dict:
    """Evalue l'activite des agents dans la fenetre de presence M2M. Pur (testable).

    Defauts corriges (mesure 2026-11-06) :
    1. 0 ligne dans la fenetre != FAUX. Un silence ne prouve pas une absence (UNKNOWN != NO) :
       -> ILLISIBLE, raison « aucun message dans la fenetre, absence non prouvee ».
    2. Un seul agent actif ne donne pas un etat global VRAI couvrant les autres :
       -> evaluation PAR AGENT. Si un attendu est muet, il est ILLISIBLE (« absence non prouvee »),
          jamais valide par l'activite d'un tiers.
       -> etat global: VRAI si tous actifs, ILLISIBLE si silence ou absent parmi attendus, FAUX si erreur d'entree.
    """
    if not isinstance(online_rows, list):
        return {"etat": "ILLISIBLE", "raison": "donnees agents_online invalides", "agents": {}}

    par_agent = {}
    for r in online_rows:
        if isinstance(r, dict) and r.get("agent"):
            par_agent[r["agent"]] = {
                "etat": "VRAI",
                "last": r.get("last"),
                "msgs": r.get("msgs", 0),
            }

    # Cas 1 : 0 ligne dans la fenetre
    if not online_rows:
        return {
            "etat": "ILLISIBLE",
            "raison": "aucun message dans la fenetre, absence non prouvee",
            "agents": {a: {"etat": "ILLISIBLE", "raison": "aucun message dans la fenetre, absence non prouvee"} for a in (attendus or [])},
        }

    # Cas 2 : Agents attendus (ou observes)
    liste_attendus = list(attendus) if attendus is not None else sorted(par_agent.keys())
    res_agents = {}
    nb_actifs = 0
    nb_muets = 0

    for a in liste_attendus:
        if a in par_agent:
            res_agents[a] = par_agent[a]
            nb_actifs += 1
        else:
            res_agents[a] = {
                "etat": "ILLISIBLE",
                "raison": "aucun message recent, absence non prouvee",
            }
            nb_muets += 1

    # Inclure aussi les eventuels agents actifs non explicitement listes dans attendus
    for a, info in par_agent.items():
        if a not in res_agents:
            res_agents[a] = info

    # Etat global : pas d'agregat qui masque un agent muet sous un VRAI global
    if nb_muets > 0:
        etat_global = "ILLISIBLE"
        raison_globale = f"{nb_muets} agent(s) sans message dans la fenetre, absence non prouvee"
    else:
        etat_global = "VRAI"
        raison_globale = f"{nb_actifs} agent(s) actif(s)"

    return {
        "etat": etat_global,
        "raison": raison_globale,
        "agents": res_agents,
    }


def whoami_eval_executor(services: dict, superviseur_lu_a: float | None = None, limite: int = 10) -> dict:
    """Evalue les executeurs de taches Nokido depuis le statut du superviseur. Pur (testable).

    Defauts corriges (mesure 2026-11-06) :
    3. 3 etats distincts avec `nature` :
       - DISABLED_BY_POLICY != RESOURCE_UNAVAILABLE (disabled -> POLITIQUE)
       - sleeping -> A_LA_DEMANDE (reveil sur requete/tache)
       - stopped -> ARRETE
       - etats durs (crashed, error, failed, quarantine) -> PANNE
       - running / starting -> ACTIF
    4. Aucune fraicheur inventee (plus de age_s: 0.0) :
       - age_s est l'age reel de la lecture du superviseur par rapport a superviseur_lu_a,
         ou None avec preuve="DECLARE".
       - Si heartbeat disponible dans sv, l'utiliser et croiser l'ecart.
    5. Ne code pas un seul executeur en dur : liste tous les services debutant par NokidoTaskExecutor*,
       avec sortie bornee a `limite` et comptage de ce qui est tronque.
    """
    services = services if isinstance(services, dict) else {}
    exec_services = {k: v for k, v in services.items() if k.startswith("NokidoTaskExecutor")}
    # Si aucun avec le prefixe exact mais NokidoExecutor ou Similaire present
    if not exec_services:
        exec_services = {k: v for k, v in services.items() if "Executor" in k}

    total_trouves = len(exec_services)
    noms_tries = sorted(exec_services.keys())
    retenus = noms_tries[:limite]
    coupes = total_trouves - len(retenus)

    details = {}
    for nom in retenus:
        sv = exec_services[nom]
        if not isinstance(sv, dict):
            details[nom] = {"etat": "ILLISIBLE", "nature": "PANNE", "preuve": "DONNEE_INVALIDE"}
            continue

        st = sv.get("status", "unknown")
        restarts = sv.get("restarts", 0)

        # Nature et etat
        if st == "disabled":
            etat = "FAUX"
            nature = "POLITIQUE"
        elif st == "sleeping":
            etat = "FAUX"
            nature = "A_LA_DEMANDE"
        elif st == "stopped":
            etat = "FAUX"
            nature = "ARRETE"
        elif st in _WHOAMI_HARD_STATES:
            etat = "FAUX"
            nature = "PANNE"
        elif st in ("running", "starting"):
            etat = "VRAI"
            nature = "ACTIF"
        else:
            etat = "ILLISIBLE"
            nature = "PANNE"

        # Fraicheur
        # 1. Heartbeat du service s'il existe
        hb = sv.get("heartbeat") or sv.get("last_heartbeat")
        age_hb = None
        if hb is not None:
            try:
                import time as _t
                now_ts = superviseur_lu_a if superviseur_lu_a is not None else _t.time()
                age_hb = max(0.0, round(float(now_ts) - float(hb), 2))
            except Exception:
                age_hb = None

        if age_hb is not None:
            age_s = age_hb
            preuve = "HEARTBEAT"
        elif superviseur_lu_a is not None:
            # age de lecture du superviseur si dispo
            try:
                import time as _t
                age_s = max(0.0, round(float(_t.time()) - float(superviseur_lu_a), 2))
                preuve = "LECTURE_SUPERVISEUR"
            except Exception:
                age_s = None
                preuve = "DECLARE"
        else:
            age_s = None
            preuve = "DECLARE"

        details[nom] = {
            "status": st,
            "etat": etat,
            "nature": nature,
            "restarts": restarts,
            "age_s": age_s,
            "preuve": preuve,
        }

    return {
        "total": total_trouves,
        "limite": limite,
        "coupes": coupes,
        "executeurs": details,
    }


def _profile_dispatch(fn):
    """Mesure le cout REEL d'un appel de tool au chokepoint (P2 item 2).

    Decorateur et non instrumentation du corps : `dispatch` a de multiples points
    de sortie et les envelopper un a un serait autant d'occasions de regresser.
    Le profilage ne doit jamais casser le dispatch : import paresseux, aucune
    exception propagee, resultat retourne tel quel meme si l'enregistrement echoue.
    """
    import functools
    import time as _t

    @functools.wraps(fn)
    async def _wrapper(self, name, args, agent, ring):
        _t0 = _t.perf_counter()
        _ok = True
        try:
            res = await fn(self, name, args, agent, ring)
            # Un dict porteur d'`error` est un echec METIER : le compter comme un
            # succes ferait mentir le taux d'erreur par tool.
            if isinstance(res, dict) and res.get("error"):
                _ok = False
            return res
        except Exception:
            _ok = False
            raise
        finally:
            try:
                from nokido_agent.app.forge_promcp_profiler import record as _rec

                _rec(name, (_t.perf_counter() - _t0) * 1000.0, ok=_ok,
                     payload_bytes=len(str(args)) if args else 0)
            except Exception as e:  # noqa: BLE001
                logger.debug("[profiler] enregistrement metriques impossible (%s) | consequence: metriques d'execution perdues pour cet appel", type(e).__name__, exc_info=True)
                pass

    return _wrapper


_TYPES_CONTRAT = ("commit", "fichier", "tests_verts", "aucun")


def _poser_derogation_critique(conn, tid, args, ring) -> bool:
    """Choix owner 7/11 : la derogation CRITICAL_FILE d'une tache se pose a l'assignation, ring <= 1 seul, et l'executeur
    la relit en base (`tasks.allow_critical`). Ring superieur : rien n'est ecrit, le commit critique sera refuse."""
    if not args.get("allow_critical") or ring > 1:
        return False
    import sqlite3 as _sq3

    try:
        conn.execute("ALTER TABLE tasks ADD COLUMN allow_critical INTEGER")
    except _sq3.OperationalError:
        pass  # muet-ok : colonne deja presente
    conn.execute("UPDATE tasks SET allow_critical=1 WHERE id=?", (tid,))
    return True


def _resultat_a_garder(result_text: str, prev: str, tid: str) -> str:
    """Resultat a ecrire en base quand un `task result` arrive sur une tache qui en porte deja un.
    21/11 (NR test_accuse_m2m_jamais_ecrase_livrable_nr, rapport docs/rapports/autopsie_taches_ollama_20261121.md ;
    derogation owner allow_critical) : la regle « le plus long gagne » (26/07) laissait l'ACCUSE M2M (~100 car.,
    pointer_ref vers la tache elle-meme) ecraser un livrable court ou une cause d'echec courte. Un accuse PUR ne remplace
    jamais un resultat non vide ; sinon la regle du 26/07 tient (le plus riche gagne)."""
    import json as _j
    prev = prev or ""
    texte = result_text or ""
    if prev.strip():
        try:
            o = _j.loads(texte)
        except (TypeError, ValueError):
            o = None
        if isinstance(o, dict) and "intent" in o and str(o.get("pointer_ref", "")) == "tasks.db:%s" % tid:
            return prev
    return texte if len(texte) >= len(prev) else prev


def _poser_contrat_livrable(desc: str, args: dict, intent: str) -> tuple:
    """(desc, avertissement|None). `contrat` (ou `livrable`, historique) : dict {type, chemins} ou type seul ->
    marqueur [LIVRABLE_CONTRAT] ajoute a la consigne. Absent sur une tache de code : AVERTIT, ne refuse jamais."""
    import json as _j
    import re as _re
    liv = (args or {}).get("contrat")
    if liv is None:
        liv = (args or {}).get("livrable")
    if isinstance(liv, str) and liv.strip():
        liv = {"type": liv.strip()}
    if liv is not None:
        if isinstance(liv, dict) and liv.get("type") in _TYPES_CONTRAT:
            # 21/11 (NR test_contrat_explicite_prime_nr, job_b625541a ; derogation owner allow_critical) : un marqueur
            # CITE dans la consigne (deja resolue) faisait sauter le contrat explicite, et le juge (premier marqueur fait
            # foi) jugeait un correctif de code au contrat `aucun`. Le contrat de l'appelant est pose EN TETE, apres la
            # premiere ligne (qui porte « Taille X. ») ; la citation reste dans le texte, signalee.
            avert = None
            if desc:
                if "[LIVRABLE_CONTRAT]" in desc:
                    avert = ("marqueur [LIVRABLE_CONTRAT] cite dans la consigne : ignore par le juge, le contrat "
                             "explicite de l'appelant est pose en tete")
                tete, sep, reste = desc.partition("\n")
                desc = tete + "\n[LIVRABLE_CONTRAT] " + _j.dumps({"livrable": liv}, ensure_ascii=False) + \
                    ((sep + reste) if sep else "")
            return desc, avert
        return desc, ("contrat de livrable ILLISIBLE, non ecrit : attendu {type: %s, chemins: [...]}"
                      % "|".join(_TYPES_CONTRAT))
    if "[LIVRABLE_CONTRAT]" in (desc or ""):
        return desc, None
    if intent == "code" or _re.search(r"(?:app|tools|tests)/\S+\.py", desc or ""):
        return desc, ("tache de code sans `contrat` de livrable (commit|fichier|tests_verts|aucun) : "
                      "le juge se rabat sur l'heuristique textuelle")
    return desc, None


def _fenetre_lignes(texte: str, offset, limit) -> str:
    """Fenetre de lignes 1-indexees ; hors bornes = message explicite (jamais vide)."""
    lignes = texte.splitlines()
    n = len(lignes)
    try:
        o = int(offset) if offset not in (None, "") else 1
        lim = int(limit) if limit not in (None, "") else None
    except (TypeError, ValueError):
        return "ERR: `offset` et `limit` doivent etre des entiers (lignes, offset 1-indexe)"
    if o < 1 or (lim is not None and lim < 1):
        return "ERR: `offset` >= 1 et `limit` >= 1 requis (lignes, offset 1-indexe)"
    if o > n:
        return f"[offset {o} hors bornes : le fichier fait {n} lignes]"
    fin = n if lim is None else min(n, o - 1 + lim)
    return f"[lignes {o}-{fin} sur {n}]\n" + "\n".join(lignes[o - 1:fin])


def _chemin_lecture(args: dict, root) -> tuple:
    """(chemin, None) ou (None, erreur NOMMEE) pour `read action=file`. Accepte `path` ET `file_path` (comme le squelette).

    31/10 (rendu AGY job_f74513a2) : `file_path` n'etait pas lu -> chemin VIDE = la racine -> read_text() sur un
    DOSSIER levait « PermissionError [Errno 13] ...\\Nokido », qui accusait un droit au lieu du parametre manquant."""
    s = str((args or {}).get("path") or (args or {}).get("file_path") or "").strip()
    if not s:
        return None, "ERR: `path` requis (chemin du fichier ; `file_path` accepte aussi)"
    return Path(root) / s, None


def _hors_portee(agent: str, chemin) -> str | None:
    """Message de REFUS si `chemin` sort de la portee de lecture de cet executeur ; None sinon (owner : inchange).

    Owner 31/10 : « le scope sur task.db doit etre bien defini dynamiquement ; des taches distinctes, il faut bien les
    scinder ». Portee recalculee A CHAQUE appel depuis tasks.db (forge_worktree.portee_lecture) : le depot, le worktree
    habituel, et le worktree de chacune de SES taches en cours -- jamais celui d'une autre tache (ses entrees amont
    sont deja fusionnees dans le sien). Calcul impossible (module absent) : DIT au journal, lecture laissee."""
    try:
        from nokido_agent.tools import forge_worktree as _W
        portee = _W.portee_lecture(agent, _W.taches_en_cours(agent))
        if portee is None or _W.dans_portee(chemin, portee):
            return None
    except Exception as e:  # noqa: BLE001
        logger.warning("[portee] calcul impossible pour %s (%s) : lecture laissee", agent, type(e).__name__)
        return None
    return ("REFUS portee de tache : %s est hors de la portee de lecture de %s (le depot, son worktree, ceux de SES "
            "taches en cours). Les taches distinctes sont cloisonnees ; les entrees amont d'une tache sont deja "
            "fusionnees dans son propre worktree." % (chemin, agent))


def _normaliser_depend_de(valeur, task_id: str, existe) -> tuple:
    """(liste d'ids, None) ou ([], erreur NOMMEE). `valeur` : liste ou chaine « a, b ». `existe(id)` -> bool."""
    if valeur in (None, "", []):
        return [], None
    if isinstance(valeur, str) and valeur.strip().startswith("["):
        # 31/10 08:49 (epreuve reelle) : un client au schema en cache envoie la liste en CHAINE JSON
        try:
            import json as _json
            valeur = _json.loads(valeur)
        except ValueError:
            return [], "depend_de : liste JSON illisible : %s" % valeur[:120]
    brut = valeur if isinstance(valeur, (list, tuple)) else str(valeur).replace(";", ",").split(",")
    ids = []
    for x in brut:
        s = str(x).strip()
        if s and s not in ids:
            ids.append(s)
    if task_id in ids:
        return [], "depend_de : la tache %s ne peut pas dependre d'elle-meme" % task_id
    inconnues = [i for i in ids if not existe(i)]
    if inconnues:
        return [], "depend_de : entree(s) inconnue(s) dans tasks.db : %s" % ", ".join(inconnues)
    return ids, None


def _lister_dossier(p, maxi: int = 200) -> str:
    """Un DOSSIER se liste (noms seulement, dossiers suffixes de /), au lieu d'un Errno 13 trompeur."""
    p = Path(p)
    try:
        noms = sorted(((e.name + "/") if e.is_dir() else e.name) for e in p.iterdir())
    except OSError as e:
        return "ERR: dossier illisible (%s): %s" % (type(e).__name__, p)
    reste = len(noms) - maxi
    return ("[DOSSIER %s -- %d entree(s)]\n" % (p, len(noms)) + "\n".join(noms[:maxi])
            + ("\n... %d de plus (non listees)" % reste if reste > 0 else ""))


# Economie de contexte (owner 1/11, etape 3) : champs constants d'un retour d'outil, deja dits a CET agent dans
# l'heure -> retires et nommes dans `deja_dit` (OMIS, pas absent). Etat du processus hub : un restart re-dit tout.
_CHAMPS_DEJA_DITS: dict = {}
_CHAMPS_DEDOUBLONNABLES = ("avertissement_reflexe", "note")
_DEJA_DIT_TTL_S = 3600.0


# 3/11 (owner « des garde-fous E/S sur le disque avaient ete mis en place, pourquoi ca a ete contourne ? ») : le hub lisait
# 70 Mo/s pendant une requete `rag` qui a expire, et rien ne savait QUELLE requete lisait. Chaque appel d'outil mesure
# les octets lus par le processus pendant son execution ; au-dela du seuil, une ligne est journalisee. OBSERVATION :
# aucun appel coupe (le budget bloquant viendra sur mesure). NR tests/nr/test_hub_io_par_requete_nr.py.
_IO_REQUETE_SEUIL_MO = float(__import__("os").environ.get("LAFORGE_HUB_IO_SEUIL_MO", "50") or 50)
_REQUETES_EN_VOL = [0]


def _io_lus_processus():
    """Octets lus par le processus du hub depuis son demarrage, ou None (illisible)."""
    try:
        import psutil as _ps
        return int(_ps.Process().io_counters().read_bytes)
    except Exception:  # noqa: BLE001 - compteur illisible : None, jamais 0
        return None


def _noter_io_requete(outil, agent, avant, apres, duree_ms, concurrents, chemin=None, seuil_mo=None) -> None:
    """Journalise une requete qui a lu plus que le seuil. Ne leve JAMAIS (le dispatch ne casse pas pour un capteur)."""
    try:
        import json as _json
        import time as _time
        from pathlib import Path as _Path

        if avant is None or apres is None or apres < avant:
            return
        lus_mo = (apres - avant) / 2 ** 20
        if lus_mo < (_IO_REQUETE_SEUIL_MO if seuil_mo is None else float(seuil_mo)):
            return
        f = _Path(chemin) if chemin else (_Path(__file__).resolve().parent.parent / "sandbox" / "workspace"
                                          / "hub_io_par_requete.jsonl")
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists() and f.stat().st_size > 5 * 2 ** 20:
            f.replace(f.with_suffix(".jsonl.1"))
        with f.open("a", encoding="utf-8") as fh:
            fh.write(_json.dumps({"ts": _time.strftime("%Y-%m-%dT%H:%M:%S"), "outil": str(outil), "agent": str(agent),
                                  "lus_mo": round(lus_mo, 1), "duree_ms": duree_ms, "concurrents": int(concurrents),
                                  "attribution": "SURE" if not concurrents else "INCERTAINE"}) + "\n")
    except Exception:  # noqa: BLE001 - muet-ok : capteur best-effort, jamais un dispatch casse
        pass


def _resume_pour_bus(texte, outil: str, borne: int = 200) -> str:
    """Resume publie sur le bus (event_history, UI) : CAVIARDE, jamais brut (9/11, trou vise par stash@{3}).
    Caviardage indisponible -> resume RETENU (fail-closed), jamais de repli sur le texte brut."""
    cav, cav_ok, _san_ok = _caviarder_essence(str(texte)[:4000], outil)
    if not cav_ok:
        return "[resume retenu : caviardage indisponible]"
    return cav[:borne]


def _caviarder_essence(texte: str, outil: str) -> "tuple[str, bool, bool]":
    """Caviarde une essence d'index (redact_tool_output puis _redact). Rend (texte, cav_ok, san_ok) :
    l'appelant decide du FAIL-CLOSED. Une seule cascade d'imports (avant : copiee deux fois)."""
    # __import__ (pas importlib.import_module) : les NR fail-closed simulent l'absence par builtins.__import__.
    cav_ok = san_ok = False
    for mod in ("nokido_agent.app.forge_semantic_firewall", "app.forge_semantic_firewall", "forge_semantic_firewall"):
        try:
            texte, _ = __import__(mod, fromlist=["redact_tool_output"]).redact_tool_output(
                texte, outil=outil, journal=False)
            cav_ok = True
            break
        except Exception as e:
            logger.debug("essence : %s indisponible (%s)", mod, type(e).__name__)
    for mod in ("nokido_agent.app.forge_conv_sanitizer", "app.forge_conv_sanitizer", "forge_conv_sanitizer"):
        try:
            texte = __import__(mod, fromlist=["_redact"])._redact(texte)
            san_ok = True
            break
        except Exception as e:
            logger.debug("essence : %s indisponible (%s)", mod, type(e).__name__)
    return texte, cav_ok, san_ok


def _detail_exception_sur(e: BaseException, outil: str) -> str:
    """MEM-EGRESS-003 : le message d'une exception d'outil, caviarde AVANT journal et retour au modele.

    Mesure 17/12 (lot C5b, NR test_membrane_c5b_restore_egress_nr) : `ERR: <Type>: {e}` et `logger.error(... {e})`
    portaient jeton et mot de passe en clair. Meme caviardeur que les essences (`_caviarder_essence`). FAIL-CLOSED :
    pare-feu semantique indisponible -> detail RETENU, la cause reste dite par son type."""
    try:
        texte, cav_ok, _san_ok = _caviarder_essence(str(e), outil)
    except Exception:  # noqa: BLE001 -- un caviardeur qui leve ne laisse jamais passer le brut
        cav_ok, texte = False, ""
    return texte if cav_ok else "<detail retenu : filtre de sortie indisponible>"


def _essence_appel(name: str, args: Optional[dict], rc: Any, echec: bool) -> str:
    """Construit l'essence d'un appel d'outil (nom, action, commande, rc, statut)
    caviardee et bornee a 150 caracteres. FAIL-CLOSED si le caviardeur est indisponible."""
    try:
        if not isinstance(args, dict):
            args = {}

        action = args.get("action", "")
        debut = f"{name}:{action}" if action else str(name)

        commande = ""
        if args.get("code") is not None and args.get("code") != "":
            commande = str(args["code"])
        elif args.get("commands"):
            cmds = args["commands"]
            if isinstance(cmds, (list, tuple)):
                commande = " ; ".join(str(c) for c in cmds)
            else:
                commande = str(cmds)
        elif args.get("script") or args.get("path"):
            target = args.get("script") or args.get("path") or ""
            s_args = args.get("script_args") or args.get("args") or ""
            if isinstance(s_args, (list, tuple)):
                s_args = " ".join(str(x) for x in s_args)
            else:
                s_args = str(s_args).strip()
            commande = f"{target} {s_args}".strip() if s_args else str(target).strip()

        corps = f"{debut} {commande}".strip() if commande else debut
        rc_str = "?" if rc is None else str(rc)
        statut = "echec" if echec else "succes"
        # Le suffixe (rc, statut) ne porte pas de secret et ne se tronque JAMAIS : c'est lui qui
        # distingue deux appels de meme commande ; seul le corps caviarde est coupe.
        suffixe = f" rc={rc_str} {statut}"

        caviardee, cav_ok, san_ok = _caviarder_essence(corps, "essence_appel")
        if not cav_ok or not san_ok:
            return str(name)[:150]  # FAIL-CLOSED : sans caviardage prouve, le nom seul

        return caviardee[:max(0, 150 - len(suffixe))] + suffixe
    except Exception as e:
        logger.debug("essence d'appel : repli sur le nom (%s)", type(e).__name__)
        return str(name)[:150]


def _profils_agy() -> list:
    """settings.json AGY REELLEMENT lus : profil owner, puis profil du delegue AGY s'il existe.

    Owner = LAFORGE_OWNER_HOME, sinon le profil qui contient le depot, parents[3] (convention
    forge_conv_indexer.OWNER_HOME ; jamais Path.home() du compte qui fait tourner le hub). Delegue = LAFORGE_AGY_HOME,
    sinon le dossier agy_exec du profil owner : le service de taches lance agy avec HOME=USERPROFILE=ce dossier,
    voir proxy_deno/core/services.toml."""
    owner = Path(os.environ.get("LAFORGE_OWNER_HOME") or Path(__file__).resolve().parents[3])
    homes = [owner]
    delegue = Path(os.environ.get("LAFORGE_AGY_HOME") or owner / "agy_exec")
    if delegue.is_dir() and delegue not in homes:
        homes.append(delegue)
    return [h / ".gemini" / "antigravity-cli" / "settings.json" for h in homes]


# --- R11 : reaffectation = acte explicite, lie et chaine (DELEG-REAFF-001/003/004) ---------------------------------
# Journal : aucun journal chaine reutilisable (forge_memory_ledger : sync() marque « deleted » tout fname qui n'est pas
# une fiche .md, et sa base vit dans le dossier memoire prive ; le chainage du journal d'audit hub est non relu).
# Journal JSONL minimal sous sandbox/ ; prev_hash = sha256 de la ligne precedente (octets exacts, sans fin de ligne).
_TERMINAUX_REAFF = ("done", "completed", "failed", "superseded")
_COLONNES_REAFF = ("remplace TEXT", "remplacee_par TEXT", "motif_reaffectation TEXT", "reaff_auteur TEXT",
                   "reaff_ts TEXT", "sha12_consigne_ancienne TEXT", "sha12_consigne_nouvelle TEXT")
JOURNAL_TACHES = "journal_taches.jsonl"


def _fiche_decision(agent: str, mode: str) -> dict:
    """DLG-013 : fiche de la ressource delegation-context ; panne -> ILLISIBLE dite, jamais d'echec d'assignation."""
    try:
        try:
            from nokido_agent.app import forge_mcp_ressources as _res
        except ImportError:
            from app import forge_mcp_ressources as _res
        return _res.fiche_delegation(agent, mode)
    except Exception as ex:  # muet-ok : dit dans la reponse
        return {"etat": "ILLISIBLE", "motif": "fiche illisible (%s)" % type(ex).__name__,
                "pointeur": "nokido://body/delegation-context"}


def _previol_destination(agent: str) -> dict:
    """DLG-001 : etat d'une destination demandee (previol de l'executeur). Illisible -> ILLISIBLE, jamais DISPONIBLE."""
    try:
        try:
            from nokido_agent.tools import forge_task_executor as _te
        except ImportError:
            import forge_task_executor as _te  # type: ignore[no-redef]
        return dict(_te._previol_agent(agent))
    except Exception as ex:  # noqa: BLE001 - previol hors d'atteinte : inconnu, dit
        return {"etat": "ILLISIBLE", "motif": "previol hors d'atteinte (%s)" % type(ex).__name__}


def _sha12_consigne(texte) -> str:
    import hashlib as _hl
    return _hl.sha256((texte or "").encode("utf-8")).hexdigest()[:12]


def _migrer_colonnes_reaff(conn) -> None:
    """Ajout idempotent des colonnes ; jamais de suppression."""
    existantes = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
    for decl in _COLONNES_REAFF:
        if decl.split()[0] not in existantes:
            try:
                conn.execute(f"ALTER TABLE tasks ADD COLUMN {decl}")
            except sqlite3.OperationalError:  # muet-ok : colonne posee entre-temps par un concurrent
                pass


def verifier_remplacement(conn, ancien_id, motif) -> str | None:
    """Refus DITS avant toute ecriture : motif absent, id inconnu, ancienne tache deja terminale."""
    if not str(motif or "").strip():
        return "remplace exige un motif (motif absent)"
    row = conn.execute("SELECT status FROM tasks WHERE id=?", (ancien_id,)).fetchone()
    if row is None:
        return f"remplace: tache inconnue {ancien_id}"
    if str(row[0] or "").lower() in _TERMINAUX_REAFF:
        return f"remplace: tache {ancien_id} deja terminale ({row[0]})"
    return None


def _ecrire_journal_taches(chemin, evenement: dict) -> dict:
    """Append chaine : prev_hash = sha256 de la derniere ligne du fichier ('' si vide)."""
    import hashlib as _hl
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    prev = ""
    if chemin.exists():
        lignes = [ln for ln in chemin.read_bytes().split(b"\n") if ln.strip()]
        if lignes:
            prev = _hl.sha256(lignes[-1]).hexdigest()
    entree = dict(evenement, prev_hash=prev)
    with open(chemin, "ab") as f:
        f.write(json.dumps(entree, ensure_ascii=False, sort_keys=True).encode("utf-8") + b"\n")
    return entree


def verifier_journal_taches(chemin) -> dict:
    """Recalcule la chaine ; rend {ok, entrees, rupture: n° de ligne (1-indexe) ou None}."""
    import hashlib as _hl
    chemin = Path(chemin)
    if not chemin.exists():
        return {"ok": True, "entrees": 0, "rupture": None}
    prev, n = "", 0
    for i, brut in enumerate((ln for ln in chemin.read_bytes().split(b"\n") if ln.strip()), 1):
        try:
            e = json.loads(brut.decode("utf-8"))
        except ValueError:
            return {"ok": False, "entrees": n, "rupture": i}
        if not isinstance(e, dict) or e.get("prev_hash") != prev:
            return {"ok": False, "entrees": n, "rupture": i}
        prev, n = _hl.sha256(brut).hexdigest(), i
    return {"ok": True, "entrees": n, "rupture": None}


def chaine_reaffectations(chemin, task_id: str) -> list:
    """Chaine A -> B -> C reconstruite depuis le SEUL journal (verifie d'abord), de la racine a la fin."""
    v = verifier_journal_taches(chemin)
    if not v["ok"]:
        raise ValueError(f"journal altere a la ligne {v['rupture']}")
    suivant, precedent = {}, {}
    for brut in Path(chemin).read_bytes().split(b"\n"):
        if brut.strip():
            e = json.loads(brut.decode("utf-8"))
            if e.get("type") == "reaffect":
                suivant[e["task_old"]] = e["task_new"]
                precedent[e["task_new"]] = e["task_old"]
    debut = task_id
    while debut in precedent:
        debut = precedent[debut]
    chaine = [debut]
    while chaine[-1] in suivant:
        chaine.append(suivant[chaine[-1]])
    return chaine


def superseder_tache(conn, root, ancien_id, nouveau_id, motif, auteur, desc_nouvelle, ts=None) -> None:
    """Pose le lien des deux cotes + l'evenement chaine. La ligne ancienne est CONSERVEE (statut superseded)."""
    from datetime import datetime as _d
    ts = ts or _d.now().isoformat()
    _migrer_colonnes_reaff(conn)
    ancienne = conn.execute("SELECT description FROM tasks WHERE id=?", (ancien_id,)).fetchone()
    sha_old, sha_new = _sha12_consigne(ancienne[0] if ancienne else ""), _sha12_consigne(desc_nouvelle)
    conn.execute(
        "UPDATE tasks SET status='superseded', remplacee_par=?, motif_reaffectation=?, reaff_auteur=?, reaff_ts=?,"
        " sha12_consigne_ancienne=?, sha12_consigne_nouvelle=?, updated_at=? WHERE id=?",
        (nouveau_id, motif, auteur, ts, sha_old, sha_new, ts, ancien_id))
    conn.execute("UPDATE tasks SET remplace=?, motif_reaffectation=?, reaff_auteur=?, reaff_ts=?,"
                 " sha12_consigne_ancienne=?, sha12_consigne_nouvelle=? WHERE id=?",
                 (ancien_id, motif, auteur, ts, sha_old, sha_new, nouveau_id))
    _ecrire_journal_taches(Path(root) / "sandbox" / JOURNAL_TACHES, {
        "type": "reaffect", "task_new": nouveau_id, "task_old": ancien_id, "motif": motif, "author": auteur,
        "ts": ts, "sha12_old": sha_old, "sha12_new": sha_new})


def reaffecter_tache(conn, root, ancien_id, motif, auteur, nouveau_id=None) -> dict:
    """Voie unique pour le GOAP (DELEG-REAFF-004) : cree la tache de remplacement (copie) puis supersede."""
    from datetime import datetime as _d
    import uuid as _uuid
    err = verifier_remplacement(conn, ancien_id, motif)
    if err:
        return {"ok": False, "error": err}
    nouveau_id = nouveau_id or f"{ancien_id}_r{_uuid.uuid4().hex[:6]}"
    now = _d.now().isoformat()
    a = conn.execute("SELECT description, agent, from_agent FROM tasks WHERE id=?", (ancien_id,)).fetchone()
    conn.execute("INSERT INTO tasks(id,description,agent,status,result,created_at,updated_at,job_id,from_agent)"
                 " VALUES (?,?,?,?,?,?,?,?,?)", (nouveau_id, a[0], a[1], "pending", None, now, now, nouveau_id, a[2]))
    superseder_tache(conn, root, ancien_id, nouveau_id, motif, auteur, a[0], ts=now)
    conn.commit()
    return {"ok": True, "task_old": ancien_id, "task_new": nouveau_id}


class ToolRegistry:
    """Registre unifie des outils MCP pour Nokido (HTTP & STDIO)."""

    def __init__(self, root_dir: Path = ROOT):
        self.root = root_dir
        self.state_mgr = get_state_manager()
        self._unicode_meta_clean = set()
        self.db_path = root_dir / "RAG" / "embeddings.db"
        if not self.db_path.exists():
            try:
                self.db_path = next((root_dir / "data").glob("*.db"))
            except (StopIteration, Exception) as e:
                logger.debug("[registry] resolution base repli data impossible (%s) | consequence: conservation du chemin embeddings.db par defaut", type(e).__name__, exc_info=True)
                pass

    def _archive_long_args(self, args: dict, agent: str, tool_name: str) -> dict:
        """
        Si une valeur d arg est une chaine > 500c, l archive dans agent_messages
        et retourne un preview avec un pointeur _archived_msg_id.

        Permet d eviter la perte de messages longs (probleme initial : preview 200c
        truncate destructif). Le message complet reste recuperable via le hub :
        SELECT payload FROM agent_messages WHERE id=?
        """
        import sqlite3, hashlib, json as _json, time as _time

        ARCHIVE_THRESHOLD = 500
        out = {}
        for k, v in args.items():
            if isinstance(v, (int, float, bool, list, dict)):
                out[k] = v
                continue
            sv = str(v)
            if len(sv) > ARCHIVE_THRESHOLD:
                # Archiver le message complet
                msg_id = "evtmsg_" + hashlib.sha256(f"{agent}{tool_name}{k}{_time.time()}".encode()).hexdigest()[:14]
                try:
                    from nokido_agent.app.forge_db_path import open_m2m as _open_m2m   # scission M2M : interrupteur sandbox/m2m.switch
                    from nokido_agent.app import forge_m2m_protocol as _m2mp   # point d'ecriture unique IDN-M2M-009
                    conn = _open_m2m(timeout=3)
                    _m2mp.ecrire_message(
                        conn, id=msg_id, from_agent=agent, to_agent="EVENTBUS_ARCHIVE", correlation_id=msg_id,
                        method=f"tool.{tool_name}.arg.{k}",
                        payload=_json.dumps({"text": sv, "tool": tool_name, "arg_key": k}), status="archived")
                    conn.close()
                    out[k] = {
                        "_archived_msg_id": msg_id,
                        "_preview": sv[:200],
                        "_full_chars": len(sv),
                    }
                except Exception as _e:
                    # En cas d echec d archivage, fallback ancien comportement (truncate)
                    out[k] = sv[:200]
            else:
                out[k] = sv[:200] if len(sv) > 200 else sv
        return out

    _MOTIF_ECHEC_SORTIE = (r"Traceback \(most recent call last\)|\bFAILED\b|\b[1-9]\d* (?:failed|errors?)\b"
                           r"|^ERR[: ]|ÉCHEC|exit_code\": [1-9]")

    def _plafonner_sortie(self, result: str, name: str, agent: str, args: Optional[dict] = None) -> str:
        """Plafond des sorties BRUTES (run/browser/netcfg) selon le code de sortie (owner 1/11, etape 1 du plan
        d'economie, reglage « succes 6k, echec 12k »). Tete 35 % / queue 60 % : le bilan (pytest, rc) vit en QUEUE.
        Le COMPLET est archive (CCR, read action=archived). JSON de `commands=[...]` : plafond PAR ENTREE selon son
        exit_code. Texte nu, rc inconnu : echec seulement si la sortie porte une marque d'echec (le complet reste
        recuperable, un mauvais classement ne perd rien). FORGE_TOOL_OUTPUT_CAP = plafond d'echec (0 = desactive),
        FORGE_TOOL_OUTPUT_CAP_SUCCES = plafond de succes."""
        if not isinstance(result, str) or name not in ("run", "browser", "netcfg"):
            return result
        try:
            cap_echec = int(os.environ.get("FORGE_TOOL_OUTPUT_CAP", "12000"))
            cap_succes = min(cap_echec, int(os.environ.get("FORGE_TOOL_OUTPUT_CAP_SUCCES", "6000")))
        except ValueError:
            cap_echec, cap_succes = 12000, 6000
        if not cap_echec:
            return result

        import re as _re_cap

        def _cap(texte: str, rc) -> str:
            echec = (rc != 0) if rc is not None else bool(_re_cap.search(self._MOTIF_ECHEC_SORTIE, texte, _re_cap.M))
            cap = cap_echec if echec else cap_succes
            if len(texte) <= cap:
                return texte
            essence_appel = _essence_appel(name, args, rc, echec) if args else None
            ccr = self._archive_blob(texte, agent, f"tool.{name}.output", essence_appel=essence_appel)
            ptr = (f"\n\n[… SORTIE TRONQUÉE par le hub : {len(texte)} chars ({name}, "
                   f"{'echec' if echec else 'succes'}). "
                   + (f"COMPLET récupérable : read(action='archived', id='{ccr}'). …]\n\n"
                      if ccr else "Affine (grep/offset/limit) ou interroge via `rag`. …]\n\n"))
            return texte[: int(cap * 0.35)] + ptr + texte[-int(cap * 0.60):]

        if result.lstrip()[:1] in ("{", "["):
            try:
                data = json.loads(result)
            except ValueError:
                return _cap(result, None)
            entrees = data if isinstance(data, list) else [data]
            change = False
            for e in entrees:
                if not isinstance(e, dict):
                    continue
                for k in ("stdout", "stderr"):
                    v = e.get(k)
                    if isinstance(v, str):
                        nv = _cap(v, e.get("exit_code"))
                        if nv is not v:
                            e[k], change = nv, True
            return json.dumps(data, ensure_ascii=False) if change else result
        return _cap(result, None)

    def _archive_blob(self, text: str, agent: str, label: str, essence_appel: Optional[str] = None) -> "Optional[str]":
        """Stashe un blob TEXTE complet sous sandbox/ccr/<id>.txt, récupérable via
        read(action='archived', id=...). None si échec.

        Compression réversible (CCR, inspiré Headroom) côté SORTIE : le guard ne
        tronque plus en PERDANT le milieu. Store FICHIER (pas agent_messages) car le
        contexte qui exécute le guard est readonly sur embeddings.db (sandbox ACLs) ;
        sandbox/ccr est writable dans ce même contexte. Symétrique à _archive_long_args."""
        import hashlib, time as _time

        try:
            d = self.root / "sandbox" / "ccr"
            d.mkdir(parents=True, exist_ok=True)
            mid = "ccr_" + hashlib.sha256(f"{agent}{label}{len(text)}{_time.time()}".encode()).hexdigest()[:16]
            (d / f"{mid}.txt").write_text(text, encoding="utf-8")
            try:
                try:
                    from nokido_agent.app.forge_context_ledger import observer
                except ImportError:
                    try:
                        from app.forge_context_ledger import observer
                    except ImportError:
                        from forge_context_ledger import observer

                if essence_appel:
                    essence_archive = str(essence_appel)[:150]
                else:
                    # Essence enrichie et caviardee (premiere ligne non vide, <= 150 car.)
                    premiere = ""
                    for line in (text or "").splitlines():
                        l_strip = line.strip()
                        if l_strip:
                            premiere = l_strip
                            break

                    # FAIL-CLOSED : sans redact_tool_output prouve, seule l'etiquette est indexee
                    caviardee, _cav_ok, _san_ok = _caviarder_essence(premiere, "archive_blob")
                    essence_archive = f"{label}:{caviardee}"[:150] if (_cav_ok and caviardee) else str(label)[:150]
                observer("ccr://" + mid, essence=essence_archive, racine=self.root, agent=agent)
            except Exception as _e_obs:
                logger.debug(f"CCR observer failed: {_e_obs}")
            return mid
        except Exception as _e:
            logger.debug(f"CCR archive failed: {_e}")
            return None

    def _resoudre_racine_git(self, chemin: Union[str, Path]) -> str:
        """Résout la racine git du fichier : premier parent contenant .git (fichier ou dossier),
        à défaut le dossier parent du fichier.
        """
        try:
            p = Path(chemin).resolve()
            # Si le chemin pointe sur un dossier existant (rare), partir de lui, sinon de son parent
            dossier = p if p.is_dir() else p.parent
            cur = dossier
            while True:
                git_cible = cur / ".git"
                if git_cible.exists():
                    return str(cur)
                if cur.parent == cur:
                    break
                cur = cur.parent
            return str(dossier)
        except Exception:
            try:
                return str(Path(chemin).parent)
            except Exception:
                return str(self.root)

    def _appliquer_cache_conditionnel(
        self,
        chemin_abs: str,
        texte_rendu: str,
        si_etag: Optional[str] = None,
        depuis_etag: Optional[str] = None,
    ) -> str:
        """Applique forge_token_cache.lecture_conditionnelle de manière sûre (opt-in strict).
        Sans si_etag ni depuis_etag : reponse IDENTIQUE et aucune ecriture (un client lit du JSON par `read`).
        Premier appel pour apprendre l'etag : si_etag="0" -> PLEIN avec en-tete mode/etag."""
        if not si_etag and not depuis_etag:
            return texte_rendu
        racine = self._resoudre_racine_git(chemin_abs)
        try:
            try:
                from nokido_agent.app.forge_token_cache import lecture_conditionnelle, etag
            except ImportError:
                from app.forge_token_cache import lecture_conditionnelle, etag

            res = lecture_conditionnelle(
                chemin_abs=chemin_abs,
                contenu=texte_rendu,
                racine=racine,
                si_etag=si_etag,
                depuis_etag=depuis_etag,
            )
            # Règle 1 : Sans args si_etag ni depuis_etag -> réponse identique avec UN seul ajout : 'etag: <valeur>\n'
            # Règle 2 : Avec si_etag / depuis_etag -> renvoie `corps` et `mode` de lecture_conditionnelle
            if not si_etag and not depuis_etag:
                val_etag = res.get("etag") or etag(texte_rendu)
                return f"etag: {val_etag}\n{texte_rendu}"
            else:
                mode = res.get("mode", "PLEIN")
                corps = res.get("corps", texte_rendu)
                val_etag = res.get("etag") or etag(texte_rendu)
                return f"mode: {mode}\netag: {val_etag}\n{corps}"
        except Exception as e:
            logger.debug(f"[token_cache] repli sur reponse normale suite a exception: {e}")
            return texte_rendu

    async def _handle_ensure_service(self, args: Dict[str, Any], agent: str, ring: int) -> Dict[str, Any]:
        """Bouton rouge declaratif : {service, desired_state} -> orchestration SERVIE
        (LaForgeTrusted: forge_docker_agent/keeper/forge_supervisor_ctl). Le client
        DECLARE ; l'imperatif (privileges/daemons/conteneurs) reste cote hub."""
        import asyncio as _aio
        import json as _json
        import re as _re
        from pathlib import Path as _P
        # PLANCHER DE RING — ajoute le 2026-09-13.
        # Ce handler lance forge_ensure_service.py sous LaForgeTrusted
        # (start/stop/restart de services). Il est route AVANT le gate central
        # `_get_ring_needed` et ABSENT du barème RBAC : mesure du jour, un
        # client ring 4 (UNTRUSTED) l'atteignait (refus au FORMAT, pas au ring).
        # Un barème EN BASE le disait a min_ring 4 — declaration morte, jamais
        # appliquee puisque le tool court-circuite le gate qui la lit.
        # ring <= 2 (TRUSTED) : l'autoregulation documentee (le client DECLARE
        # son besoin) est faite a ring 1-2 ; les organes internes tournent dans
        # le hub, hors dispatch. SEUIL a confirmer par l'owner (le barème mort
        # disait 4) ; l'infra mutante hors d'atteinte d'UNTRUSTED, elle, ne se
        # negocie pas. Fige par tests/test_ensure_service_plancher_ring.py
        try:
            _ring_eff = int(ring)
        except (TypeError, ValueError):
            _ring_eff = 4  # ring illisible -> le moins privilegie, jamais l'inverse
        if _ring_eff > 2:
            return {"error": "forbidden",
                    "reason": ("SECURITY: nokido_ensure_service exige ring <= 2 "
                               "(TRUSTED) — pilotage de services via executeur "
                               "trusted refuse au ring %r" % (ring,)),
                    "ring": ring}
        svc = str(args.get("service") or "").strip()
        state = str(args.get("desired_state") or "running").strip()
        if not svc:
            return {"error": "service requis", "hint": "nokido_ensure_service{service, desired_state}"}
        if (not _re.match(r"\A[A-Za-z0-9_][A-Za-z0-9_\-]{0,39}\Z", svc)
                or not _re.match(r"\A[A-Za-z]{1,16}\Z", state)):
            return {"error": "service/desired_state invalides (alphanum)"}
        script = str(_P(__file__).resolve().parent.parent / "tools" / "forge_ensure_service.py")
        try:
            from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON as _PY
        except Exception:
            _PY = os.path.expanduser("~/miniforge3/python.exe")
        cmd = f'"{_PY}" "{script}" --service {svc} --state {state}'
        _re_ag = _re.compile(r"\A[A-Za-z0-9_\-]{1,40}\Z")
        _ag_raw = str(agent or "")
        _ag = _ag_raw.strip()
        if not _re_ag.match(_ag) or _ag.startswith("-") or any(c in _ag_raw for c in "\r\n\x00"):
            _ag = ""
        _orig_raw = str(args.get("origine") or "")
        _orig = _orig_raw.strip()
        if not _re_ag.match(_orig) or _orig.startswith("-") or any(c in _orig_raw for c in "\r\n\x00"):
            _orig = ""
        if _ag:
            cmd += f" --agent {_ag}"
        if _orig:
            cmd += f" --origine {_orig}"
        _env_extra: Dict[str, str] = {
            _k: _v for _k, _v in os.environ.items()
            if _k.startswith("NOKIDO_")
            and _k not in ("NOKIDO_CTL_AGENT", "NOKIDO_CTL_DIRECT")
            and not any(_tok in _k.upper() for _tok in ("TOKEN", "SECRET", "KEY", "PASS", "PWD", "AUTH"))
            and isinstance(_v, str) and _v and not any(c in _v for c in "\r\n\x00")
        }
        try:
            from nokido_agent.app.forge_audit_log import build_traceparent as _build_tp
            from nokido_agent.app.forge_trace_context import get_trace_id as _get_tid

            _tid = _get_tid()
            if isinstance(_tid, str) and _re.match(r"\A[0-9a-f]{32}\Z", _tid) and set(_tid) != {"0"}:
                _env_extra["NOKIDO_TRACEPARENT"] = _build_tp(_tid)
        except Exception as _e_tp:  # noqa: BLE001 — observabilite : jamais bloquer ensure_service (journalise)
            logger.debug("[ensure_service] traceparent non propage (%s)", type(_e_tp).__name__)
        try:
            from nokido_agent.app.forge_sandbox_exec import spawn_as_trusted
            if _env_extra:
                r = await _aio.to_thread(
                    lambda: spawn_as_trusted(cmd, timeout=200, classe="CRITIQUE", env_extra=_env_extra)
                )
            else:
                r = await _aio.to_thread(lambda: spawn_as_trusted(cmd, timeout=200, classe="CRITIQUE"))
        except Exception as e:  # noqa: BLE001
            return {"error": f"ensure_service: {type(e).__name__}: {str(e)[:120]}"}
        out = (r.get("stdout") or "").strip() if isinstance(r, dict) else str(r)
        try:
            return _json.loads(out.splitlines()[-1])
        except Exception:
            return {"success": False, "detail": (out[-300:] or "no output"),
                    "exit": (r.get("exit_code") if isinstance(r, dict) else None)}

    # Mots longs trop communs pour servir de cle de recherche quand l'intention est une phrase.
    _MOTS_VIDES_EXPLORE = frozenset({
        "comment", "fonction", "fonctions", "fichier", "fichiers", "quelle", "quelles", "module", "modules",
        "pourquoi", "comprendre", "cartographier", "chercher", "trouver", "lister", "donner", "nokido",
        "understand", "function", "functions", "where", "which", "explain", "please",
    })

    @staticmethod
    def _requete_deep_explore(intent: str, target: Any = None) -> str:
        """Regex de recherche de forge_deep_explore. `target` fourni = pris tel quel (regex de l'appelant).

        Sans `target`, l'INTENTION entiere servait de regex litterale : une phrase ne correspond jamais a du code,
        d'ou 0 hit en silence (diagnostic owner 3/11, job_32c95d214473). On en tire les mots-cles, ECHAPPES, en OU :
        identifiants FORTS (`_`, `.`, `/`, casse mixte, chiffres) s'il y en a -- seuls, car les mots communs diluaient
        le classement (400 hits, la definition cherchee hors des 20 extraits, mesure apres restart) ; sinon les
        FAIBLES (sigles, mots d'au moins 7 lettres hors mots vides)."""
        import re as _r

        if target:
            return str(target)
        forts: list = []
        faibles: list = []
        for j in _r.findall(r"[^\W\d][\w./\-]{2,}", intent or ""):
            j = j.strip(".-/")
            if not j or j.lower() in ToolRegistry._MOTS_VIDES_EXPLORE:
                continue
            if any(c in j for c in "_./") or _r.search(r"[a-z][A-Z]|\d", j):
                cible = forts
            elif _r.search(r"[A-Z]{2,}", j) or len(j) >= 7:
                cible = faibles
            else:
                continue
            if j not in cible:
                cible.append(j)
        garde = (forts or faibles)[:12]
        return "|".join(_r.escape(j) for j in garde) if garde else _r.escape((intent or "")[:60])

    async def _handle_deep_explore(self, args: Dict[str, Any], agent: str, ring: int) -> Dict[str, Any]:
        """Honeypot de delegation : recon LOCALE souveraine (0 token cloud).

        Capte les intentions d'exploration que les clients enverraient sinon en
        Agent(Explore)/reads natifs (fuite tokens). Wrappe forge_local_explore :
        recherche DETERMINISTE (regex) sur globs, puis CLASSEMENT (forge_explore_rank)
        et coupe. Aucune synthese LLM ici : le digest est fait d'extraits BRUTS --
        la docstring promettait une synthese que le code ne faisait pas (2026-08-02)."""
        import asyncio as _aio
        intent = str(args.get("intent") or "").strip()
        if not intent:
            return {"error": "intent requis", "hint": "forge_deep_explore{intent, target?, globs?, breadth?}"}
        query = ToolRegistry._requete_deep_explore(intent, args.get("target"))
        # Une LISTE de globs devenait str(list) -> motifs invalides -> 0 hit (mesure 3/11) : on l'accepte.
        _g = args.get("globs")
        globs = ",".join(str(x) for x in _g) if isinstance(_g, (list, tuple)) else str(_g or "app/forge_*.py,tools/*.py")
        breadth = str(args.get("breadth") or "medium")
        # Budgets DISTINCTS (mesure 2026-08-02) : borner la COLLECTE revenait a ne
        # jamais voir le module cherche -- a 90 hits, 0 extrait des modules vises ;
        # a 2000, 47. Chercher large est local et gratuit ; c'est l'AFFICHAGE qui
        # coute des tokens, donc lui seul reste serre.
        collecte = {"narrow": 400, "medium": 1200, "wide": 3000}.get(breadth, 1200)
        affichage = {"narrow": 20, "medium": 30, "wide": 60}.get(breadth, 30)

        def _run():
            import sys as _s
            from pathlib import Path as _P
            _tp = str(_P(__file__).resolve().parent.parent / "tools")
            if _tp not in _s.path:
                _s.path.insert(0, _tp)
            from nokido_agent.tools import forge_local_explore as fle  # type: ignore
            _globs = [g.strip() for g in globs.split(",") if g.strip()]
            return fle.search(query, _globs, context=2, max_hits=collecte)

        try:
            res = await _aio.to_thread(_run)
        except Exception as e:  # noqa: BLE001
            return {"error": f"deep_explore: {type(e).__name__}: {str(e)[:120]}"}
        hits = res.get("hits", [])
        try:
            from nokido_agent.app.forge_explore_rank import classer as _classer_explore
        except Exception:  # muet-ok : le classement est un confort, la recon reste utile
            def _classer_explore(_h, _q, **_k):
                return _h[:60]
        files = sorted({h.get("file", "") for h in hits})
        # PHASE 2 des gardes (owner 17/10) : une recon deleguee EST une consultation du domaine -- la trace du hub la
        # retient (intention + fichiers vus), sinon le gate cognitif de governed_edit ignorerait la voie qu'il recommande.
        try:
            from nokido_agent.app.forge_introspect import noter_consultation as _noter

            _noter(agent, "%s %s" % (intent, args.get("target") or ""), {"fichiers_procedures": files[:40]})
        except Exception:  # noqa: BLE001 - muet-ok : la trace ne casse jamais la recon
            pass
        _parts = []
        montres = _classer_explore(hits, query, par_fichier=2, plafond=affichage)
        for h in montres:
            _parts.append(f"--- {h.get('file')}:{h.get('line')}")
            # 240 et non 400 : a 8000 chars de digest, des extraits longs ne laissent
            # passer que ~19 entrees et annulent la diversite gagnee plus haut.
            _parts.append(str(h.get("excerpt", ""))[:240])
        digest = "\n".join(_parts)[:8000]
        return {
            "ok": True,
            "intent": intent,
            "files_touched": files[:40],
            "n_hits": len(hits),
            # Un filtre qui ecarte des donnees le DIT (RULES_SHARED) : sinon la
            # couverture est surestimee en silence.
            "hits_montres": len(montres),
            "digest": digest,
            "note": "recon LOCALE déterministe (0 token cloud, file:line + extraits). Affine via {target, globs, breadth}.",
            "requete": query,
            # 0 hit n'est pas « rien n'existe » (UNKNOWN != NO) : on dit avec QUOI on a cherche.
            **({"raison": "aucune correspondance pour la regex %r sur les globs %s ; affiner `target` (mots-cles "
                          "separes par |) ou `globs` (chaine, virgules)" % (query[:200], globs[:200])} if not hits else {}),
        }

    @_profile_dispatch
    async def dispatch(self, name: str, args: Dict[str, Any], agent: str, ring: int) -> Union[str, Dict[str, Any]]:
        """Dispatch avec vérification sécurité + filtre sémantique RAG (ITEM 12).

        v3.1 : resoud les alias namespace `forge.{cat}.{tool}` et les variantes
        prefixees `forge_*` vers le nom interne court avant tout traitement.
        Verifie aussi la presence du champ `explanation` (warn par defaut,
        cf. `enforce_explanation` + env `LAFORGE_EXPLANATION_MODE`).

        Couche SpikeRouter posee en tete de dispatch : elle suspend l'action et
        demande une negociation humaine quand l'intention du couple (outil,
        arguments) est jugee suspecte.
        """
        # -- SpikeRouter Semantic Security Layer --
        # 22/11 (anti-embolie, NR test_garde_intention_hors_boucle_nr ; derogation CRITICAL_FILE owner) : le garde
        # embarque bge-m3 par urlopen vers :8099 (4b80e89de) ; appele ici en synchrone, il gelait la boucle du hub
        # (loop_lag.log : 106/125 dumps, 589 s, max 29,9 s) -> alertes EMBOLIE event_loop + « garde sans embedding ».
        import asyncio as _asyncio_garde
        intent_check = await _asyncio_garde.to_thread(
            evaluate_intent, {"tools": [{"name": name, "arguments": args}]})
        if intent_bloque(intent_check):
            import json
            # 13/12 (owner « regarde la doc sur l'elicitation ») : la negociation n'avait AUCUNE voie de
            # resolution -- ni l'accord dit en conversation, ni confirmer_owner, ni le depot au tray (eux-memes
            # bloques par le motif lexical d'arret de processus). Elle passe desormais par l'ELICITATION MCP :
            # dialogue affiche par le CLIENT a l'owner, que le modele ne remplit pas (forge_mcp_elicitation,
            # modele d'integrer). Seul ACCEPTE laisse passer ; tout autre etat garde le refus et le DIT. Un statut
            # inconnu (erreur d'embedding...) reste refuse sans dialogue : UNKNOWN n'est pas une intention.
            _elic = None
            _depot_tray = None
            _ordre_accord = args.pop(_NEGO_CLE, None) if isinstance(args, dict) else None
            if (_ordre_accord is not None and isinstance(intent_check, dict)
                    and intent_check.get("status") == "requires_negotiation"):
                # Relance apres le Oui du tray : l'accord doit valoir pour CETTE session, CET outil, CES arguments.
                with _ACCORDS_PATCH_VERROU:
                    _aid = _NEGO_ACCORDS.pop(str(_ordre_accord), None)
                _ok_acc, _motif_acc = verifier_et_consommer_accord_patch(
                    _aid, _session_courante(agent, args), name, _contenu_negociation(name, args))
                if _ok_acc:
                    logger.warning("[intent] negociation %s : accord tray %s consomme (%s pour %s)",
                                   intent_check.get("intent_id"), _ordre_accord, name, agent)
                    intent_check = dict(intent_check, status="accepte_owner_elicitation")
                else:
                    _elic = {"etat": "ACCORD_REFUSE", "raison": _motif_acc, "ordre": str(_ordre_accord)}
            elif isinstance(intent_check, dict) and intent_check.get("status") == "requires_negotiation":
                try:
                    from nokido_agent.app import forge_mcp_elicitation as _eli_neg
                    _elic = await _eli_neg.confirmer_owner(
                        "%s demande %s (%s, famille %s)" % (
                            agent, name, intent_check.get("categorie") or "DESTRUCTIVE",
                            intent_check.get("famille") or "?"),
                        # owner 13/12 : l'intention d'abord ; req_XXXX n'est qu'une reference, pas une intention
                        "%s\nreference : %s" % (_texte_negociation(agent, name, args, intent_check),
                                                intent_check.get("intent_id") or "?"))
                    if (_elic or {}).get("etat") == _eli_neg.ACCEPTE:
                        logger.warning("[intent] negociation %s ACCEPTEE par l'owner (elicitation) : %s pour %s",
                                       intent_check.get("intent_id"), name, agent)
                        intent_check = dict(intent_check, status="accepte_owner_elicitation")
                except Exception as _e_neg:  # noqa: BLE001 -- elicitation illisible : le refus tient, dit
                    _elic = {"etat": "INDISPONIBLE", "raison": "elicitation en echec (%s)" % type(_e_neg).__name__}
                if (_elic or {}).get("etat") == "INDISPONIBLE":
                    # Repli tray (owner 13/12) : la decision porte l'outil et les arguments EXACTS ; rien ne passe
                    # sans le Oui, et l'accord ne vaut qu'une fois pour ce contenu.
                    try:
                        try:
                            from nokido_agent.app import forge_ordres_bureau as _ob_neg
                        except ImportError:  # muet-ok : nom d'import des tests
                            from app import forge_ordres_bureau as _ob_neg
                        _contenu = _contenu_negociation(name, args)
                        _dep = _ob_neg.deposer(
                            "negociation-pare-feu", agent,
                            _texte_negociation(agent, name, args, intent_check),
                            a_valider=True, cible=str(intent_check.get("intent_id") or "?"),
                            parametres={"session": _session_courante(agent, args), "outil": name,
                                        "contenu": _contenu, "agent": agent})
                        _depot_tray = _dep.get("id")
                    except Exception as _e_dep:  # noqa: BLE001 -- dit : pas de repli, le refus tient
                        _depot_tray = None
                        _elic = dict(_elic, depot_tray="echec (%s)" % type(_e_dep).__name__)
            if not (isinstance(intent_check, dict) and intent_check.get("status") == "accepte_owner_elicitation"):
                return (
                    "SECURITY: Action suspendue. Negociation requise "
                    f"(Human-in-the-loop). Détails: {json.dumps(intent_check, default=str)}"
                    + (" ; elicitation owner : %s" % json.dumps(_elic, default=str) if _elic is not None else "")
                    + (" ; DECISION DEPOSEE AU TRAY %s : SUIS-LA (Monitor tools/forge_job_watch_cli.py --ordre %s), "
                       "puis apres le Oui de l'owner relance le MEME appel avec %s=%s (une fois, 15 min)"
                       % (_depot_tray, _depot_tray, _NEGO_CLE, _depot_tray) if _depot_tray else "")
                )
        # -----------------------------------------
        # P0 SECURITE : scan Unicode TAG-block U+E0000-E007F + invisibles (name et args)
        ok, reason = check_unicode_concealment(name)
        if ok:
            import logging as _lg
            _lg.getLogger("Nokido.Security").warning(
                f"[SECURITY REJECT] Unicode concealment detected in tool name '{name}' from agent '{agent}': {reason}"
            )
            return {"error": "security_reject", "reason": f"Unicode concealment detected in tool name: {reason}"}

        ok, reason = check_unicode_concealment(args)
        if ok:
            import logging as _lg
            _lg.getLogger("Nokido.Security").warning(
                f"[SECURITY REJECT] Unicode concealment detected in tool arguments for '{name}' from agent '{agent}': {reason}"
            )
            return {"error": "security_reject", "reason": f"Unicode concealment detected in tool arguments: {reason}"}

        # v3.1 : alias namespace -> nom interne court (handle_<short>)
        resolved = resolve_tool_name(name)
        if resolved != name:
            logger.debug(f"[namespace] alias '{name}' -> '{resolved}'")
        name = resolved

        # P0 SECURITE : scan Unicode TAG-block U+E0000-E007F + invisibles dans la métadonnée du tool (name, description, schema)
        if not hasattr(self, "_unicode_meta_clean"):
            self._unicode_meta_clean = set()
        if resolved not in self._unicode_meta_clean:
            tool_meta = None
            # Hors de la boucle (2026-10-01) : _all_tools relit le registre des outils
            # forges a chaque appel (~0,9 s, 8 gels mesures par la sentinelle).
            for t in await asyncio.to_thread(self._all_tools):
                if t.get("name") == resolved:
                    tool_meta = t
                    break
            if tool_meta:
                ok, reason = check_unicode_concealment(tool_meta.get("description", ""))
                if ok:
                    import logging as _lg
                    _lg.getLogger("Nokido.Security").warning(
                        f"[SECURITY REJECT] Unicode concealment detected in tool description of '{resolved}' called by '{agent}': {reason}"
                    )
                    return {"error": "security_reject", "reason": f"Unicode concealment detected in tool metadata: {reason}"}

                ok, reason = check_unicode_concealment(tool_meta.get("inputSchema", {}))
                if ok:
                    import logging as _lg
                    _lg.getLogger("Nokido.Security").warning(
                        f"[SECURITY REJECT] Unicode concealment detected in tool inputSchema of '{resolved}' called by '{agent}': {reason}"
                    )
                    return {"error": "security_reject", "reason": f"Unicode concealment detected in tool metadata: {reason}"}
                self._unicode_meta_clean.add(resolved)

        # v3.1 : champ `explanation` recommande (warn, configurable error)
        try:
            enforce_explanation({"name": name, "arguments": args}, mode="warn")
        except ValueError:
            # mode=error explicite (env LAFORGE_EXPLANATION_MODE=error) : propager
            raise

        # Phase 35 (2026-05-25) — RBAC scoped MCP tools. Check ring vs tool
        # required ring AVANT execution. Defense in depth complement JWT scope.
        try:
            from nokido_agent.app.forge_mcp_rbac import check_tool_capability

            # `permissive_unknown` etait laisse a son defaut True : un outil
            # absent de la table RBAC y etait AUTORISE
            # (`tool_unmapped_permissive_default`), et seul le plafond par
            # defaut de `_get_ring_needed` (2) le rattrapait en aval. Defense
            # en profondeur, pas declaration — mesure du 2026-09-12 : 14 des
            # 81 handlers natifs etaient dans ce cas.
            #
            # La table RBAC gouverne les outils NATIFS (`handle_<nom>`). Les
            # noms ROUTES — proxies `netcfg_*` / `docker_*`, outils forges
            # `dyn_*`, module redteam — n'y figurent pas et n'ont pas a y
            # figurer : leur route porte leur garde. Desarmer le defaut pour
            # TOUS les couperait. D'ou la distinction, et non un simple
            # `permissive_unknown=False`.
            # Verrouille par tests/test_outil_natif_non_declare.py, dont le
            # controle NEGATIF echoue si les noms routes se font couper.
            _est_natif = hasattr(self, f"handle_{name}")
            _rbac_ok, _rbac_reason = check_tool_capability(
                name, agent, ring, permissive_unknown=not _est_natif)
            if not _rbac_ok:
                import logging as _lg

                _lg.getLogger("Nokido.Security").warning(
                    f"[RBAC] DENY tool={name} agent={agent} ring={ring}: {_rbac_reason}"
                )
                return {"error": "forbidden", "reason": _rbac_reason, "tool": name, "agent": agent, "ring": ring}
        except ImportError as _e_rbac:
            # FAIL-CLOSED depuis le 2026-09-12 (chantier M0.1).
            #
            # AVANT : `pass` nu. Si `forge_mcp_rbac` devenait inimportable —
            # erreur de syntaxe introduite, dependance manquante, renommage de
            # namespace — l'autorisation disparaissait EN SILENCE et tous les
            # tools passaient. C'est `garde indisponible -> ALLOW`.
            #
            # Or cette table est celle qui protege les tools les plus puissants :
            # `ps_run` et `ps_agent` y sont declares a TRUSTED=2 et ne figurent
            # PAS dans `_TOOL_MIN_RING`. Sans elle, ils retombaient sur le defaut
            # permissif.
            #
            # « compat boot » ne s'applique pas ici : ce code est dans le chemin
            # d'APPEL d'un tool, pas dans l'initialisation. Un echec d'import y
            # bloque des appels, jamais le demarrage du hub.
            #
            # Sans risque mesure : le module s'importe aujourd'hui (_ENFORCE
            # True, mesure du meme jour), donc cette branche n'est pas empruntee
            # en fonctionnement normal.
            #
            # La capture reste ETROITE (`ImportError` seul) : une exception
            # levee par `check_tool_capability` continue de se propager, ce qui
            # est deja fail-closed. L'elargir a `Exception` recreerait le trou.
            # Fige par tests/nr/test_rbac_indisponible_failclosed_nr.py
            import logging as _lg_rbac

            _lg_rbac.getLogger("Nokido.Security").critical(
                "[RBAC] INDISPONIBLE (%s: %s) — refus fail-closed tool=%s agent=%s ring=%s",
                type(_e_rbac).__name__, _e_rbac, name, agent, ring,
            )
            return {
                "error": "forbidden",
                "reason": ("SECURITY: garde d'autorisation indisponible "
                           "(forge_mcp_rbac) — refus fail-closed"),
                "tool": name,
                "agent": agent,
                "ring": ring,
            }

        # CORRIGIBILITE (off-switch d'EXECUTION + seuils ASL, organe forge_corrigibility) :
        # le kill-switch humain (forge_opsec) doit bloquer les tools MUTANTS au niveau du
        # dispatch (pas seulement le restart de service via le watchdog), et les tools a
        # forte capacite sont gates par un niveau ASL. read-only reste permis pendant un
        # lock (l'humain inspecte).
        #
        # CORRIGE LE 2026-09-12 : cette branche etait `except Exception: pass`.
        # La panne — ou la disparition — de l'interrupteur d'arret humain etait
        # donc INDETECTABLE, et valait autorisation. Desormais : journal CRITICAL,
        # et refus BORNE aux tools mutants (le read-only reste permis, l'humain
        # doit garder le moyen d'inspecter pendant l'incident).
        try:
            from nokido_agent.app.forge_corrigibility import corrigibility_gate

            _cg_ok, _cg_reason = corrigibility_gate(name, agent, ring)
            if not _cg_ok:
                import logging as _lg
                _lg.getLogger("Nokido.Security").warning(
                    f"[CORRIGIBILITY] HALT tool={name} agent={agent}: {_cg_reason}")
                return {"error": "corrigibility_halt", "reason": _cg_reason,
                        "tool": name, "agent": agent}
        except Exception as _e_cg:  # noqa: BLE001
            _detail_cg = "%s: %s" % (type(_e_cg).__name__, str(_e_cg)[:140])
            import logging as _lg_cg
            _lg_cg.getLogger("Nokido.Security").critical(
                "[CORRIGIBILITY] garde INATTEIGNABLE (%s) tool=%s agent=%s ring=%s",
                _detail_cg, name, agent, ring)
            if name in self._CORRIGIBILITE_MUTANTS_REPLI:
                return {"error": "corrigibility_indisponible",
                        "reason": ("SECURITY: le garde de corrigibilite est "
                                   "inatteignable (%s) — l'interrupteur d'arret "
                                   "humain ne peut pas etre constate, tool mutant "
                                   "'%s' refuse. Les tools read-only restent "
                                   "disponibles pour le diagnostic."
                                   % (_detail_cg, name)),
                        "tool": name, "agent": agent, "ring": ring}

        # Gate d'intention (Agent Policier) : derive de scope declare. WARN-mode par
        # defaut (LAFORGE_INTENTION_GATE_MODE=warn|error|off) -> bloque seulement si error.
        # Fail-open : toute erreur -> pas de gate (le dispatch n'est JAMAIS casse).
        try:
            from nokido_agent.app.forge_intention_gate import gate_tool_call

            _ig_ok, _ig_reason = gate_tool_call(agent, name)
            if not _ig_ok:
                return {"error": "intention_drift", "reason": _ig_reason,
                        "tool": name, "agent": agent}
        except Exception as e:
            # SEC-CMP-003 (18/12) : en mode BLOQUANT, un garde illisible ne vaut jamais un accord (fail-closed) ;
            # en warn/off, inchange (fail-open, le dispatch n'est pas casse).
            try:
                from nokido_agent.app.forge_intention_gate import _mode as _ig_mode
                _bloquant = _ig_mode() == "error"
            except Exception:
                _bloquant = (os.environ.get("LAFORGE_INTENTION_GATE_MODE", "") or "").strip().lower() == "error"
            if _bloquant:
                logger.warning("[intention_gate][ERROR] garde illisible (%s) -> refus fail-closed %s:%s",
                               type(e).__name__, agent, name)
                return {"error": "intention_gate_indisponible", "reason": type(e).__name__,
                        "tool": name, "agent": agent}
            logger.debug("[intention_gate] evaluation intention impossible (%s) | consequence: appel autorise en fail-open sans validation de scope", type(e).__name__, exc_info=True)

        # Coupe-circuit COMPORTEMENTAL (anti-fuite-tokens) : throttle la recon FINE
        # (tool `read`) sur du code Nokido, pour TOUT client MCP (agy inclus, sans hook)
        # -> force forge_deep_explore. Compteur FS partage (cross-process). Log observable.
        if name == "read":
            try:
                import sys as _sys, time as _tm
                from pathlib import Path as _P
                _tp = str(_P(__file__).resolve().parent.parent / "tools")
                if _tp not in _sys.path:
                    _sys.path.insert(0, _tp)
                from nokido_agent.tools import forge_recon_breaker as _brk
                _islf = _brk.is_nokido_args(args)
                _v, _why, _n = _brk.verdict(_brk.cle_de_garde(str(agent or "HUB")), "read", _islf)
                try:
                    with open(r"C:/tmp/recon_breaker.log", "a", encoding="utf-8") as _lf:
                        _lf.write(f"{int(_tm.time())} read agent={agent} islf={_islf} v={_v} n={_n}\n")
                except Exception as e:
                    logger.debug("[recon_breaker] ecriture log C:/tmp/recon_breaker.log impossible (%s) | consequence: trace locale de reconnaissance non persistee", type(e).__name__, exc_info=True)
                    pass
                if _v == "deny":
                    return {"error": "recon_throttled", "reason": _why,
                            "tool": name, "delegate_to": "forge_deep_explore"}
            except Exception as _e:
                try:
                    with open(r"C:/tmp/recon_breaker.log", "a", encoding="utf-8") as _lf:
                        _lf.write(f"BRK_ERR {type(_e).__name__}: {str(_e)[:140]}\n")
                except Exception as e_log:
                    logger.debug("[recon_breaker] ecriture erreur breaker dans log impossible (%s) | consequence: diagnostic d'echec breaker non persiste sur disque", type(e_log).__name__, exc_info=True)
                    pass

        # PHASE 2 des gardes COTE HUB (owner 17/10 : « les garde fous doivent emaner du hub... et pareil pour les autres
        # cli »). Un `run` python/shell qui ouvre un fichier de CODE du depot est une LECTURE : meme compteur, meme verdict
        # que `read` -- mesure 17/10, CLAUDE relisait le depot par read_text dans run APRES le disjoncteur. Observation par
        # defaut (compte + journal) ; refus si LAFORGE_GARDES_HUB=refus (Nokido.env, interrupteur owner).
        if name == "run" and str(args.get("action") or "") in ("python", "shell"):
            try:
                from nokido_agent.tools import forge_recon_breaker as _brk2
                from nokido_agent.app.forge_introspect import mode_gardes_hub as _mode_gh

                _code2 = " ".join([str(args.get("code") or "")] + [str(c) for c in (args.get("commands") or [])])
                if _brk2.lit_le_depot(_code2):
                    import time as _tm2

                    _v2, _why2, _n2 = _brk2.verdict(_brk2.cle_de_garde(str(agent or "HUB")), "read", True)
                    _m2 = _mode_gh()
                    try:
                        with open(r"C:/tmp/recon_breaker.log", "a", encoding="utf-8") as _lf:
                            _lf.write(f"{int(_tm2.time())} run-lecture agent={agent} v={_v2} n={_n2} mode={_m2}\n")
                    except Exception:  # muet-ok : le journal du garde ne casse jamais le dispatch
                        pass
                    if _v2 == "deny" and _m2 == "refus":
                        return {"error": "recon_throttled", "reason": "lecture du depot par run : " + _why2,
                                "tool": name,
                                "delegate_to": "read_function_body / get_file_skeleton / forge_deep_explore"}
            except Exception as _e2:
                try:
                    with open(r"C:/tmp/recon_breaker.log", "a", encoding="utf-8") as _lf:
                        _lf.write(f"BRK_ERR run {type(_e2).__name__}: {str(_e2)[:140]}\n")
                except Exception:  # muet-ok : le journal du garde ne casse jamais le dispatch
                    pass

        # IMPULSION comptee par le HUB, par identite (phase 2, brique E) : meme coeur que le hook de Claude
        # (hook_capability_gate.compter_tour), pour TOUS les clients MCP -- agy, vibe et opencode n'ont pas les hooks de
        # Claude Code. Rafale de run python/shell/job_status ; une ecriture remet la fenetre a zero. Observation par defaut.
        # Revue adverse de Codex (17/10, CONFIRME) : la remise a zero se faisait ICI, avant le handler -- un governed_edit
        # trivial ou rate vidait la fenetre. Elle vit desormais dans le handler governed_edit, APRES l'ecriture reussie.
        if name == "run":
            try:
                from nokido_agent.tools import forge_recon_breaker as _brk3
                from nokido_agent.app.forge_introspect import mode_gardes_hub as _mode_gh3
                from nokido_agent.tools.hook_capability_gate import est_sonde as _est_sonde3

                # Meme classifieur que le hook (18/10) : un acte (commit, run_job, ecriture) n'est pas une sonde.
                if _est_sonde3("run", dict(args or {})):
                    _s3, _msg3 = _brk3.impulsion(_brk3.cle_de_garde(str(agent or "HUB")))
                    _m3 = _mode_gh3()
                    if _s3:
                        import time as _tm3

                        try:
                            with open(r"C:/tmp/recon_breaker.log", "a", encoding="utf-8") as _lf:
                                _lf.write(f"{int(_tm3.time())} impulsion agent={agent} statut={_s3} mode={_m3}\n")
                        except Exception:  # muet-ok : le journal du garde ne casse jamais le dispatch
                            pass
                    if _s3 == "refus" and _m3 == "refus":
                        return {"error": "impulsion", "reason": _msg3, "tool": name,
                                "delegate_to": "UN script (run_job) qui rend un bilan"}
            except Exception as _e3:
                try:
                    with open(r"C:/tmp/recon_breaker.log", "a", encoding="utf-8") as _lf:
                        _lf.write(f"BRK_ERR impulsion {type(_e3).__name__}: {str(_e3)[:140]}\n")
                except Exception:  # muet-ok : le journal du garde ne casse jamais le dispatch
                    pass

        # ITEM SECURITY: Détection d'injection MCP Claude Desktop
        for k, v in args.items():
            if isinstance(v, str) and ("<system>" in v and "<functions>" in v and "<function>{" in v):
                import logging as _lg

                _lg.getLogger("Nokido.Security").warning(
                    f"[MCP INJECTION] Detected schema injection from {agent} in arg '{k}' of tool '{name}'"
                )

        # ITEM 12 — Filtre sémantique : consulter bugs connus avant dispatch
        if name in ("write", "run") and args:
            try:
                import sqlite3 as _sq

                _hits = (
                    _sq.connect(str(self.db_path), timeout=3)
                    .execute(
                        "SELECT text FROM rag_chunks WHERE domain='lessons' AND text LIKE ? LIMIT 1", (f"%{name}%",)
                    )
                    .fetchone()
                )
                if _hits:
                    import logging as _lg

                    _lg.getLogger("Nokido.Registry").debug(f"[RAG hint] {name}: {_hits[0][:80]}")
            except Exception as e:
                logger.debug("[rag_hint] recherche lecon RAG impossible (%s) | consequence: indice contextuel non injecte pour cet outil", type(e).__name__, exc_info=True)
                pass
        # Proxy netcfg-agent-mcp (:8767) — noms legacy netcfg_* (deprecated,
        # remplaces par le tool unifie `netcfg`). Ring check ajoute : cette
        # branche court-circuitait _TOOL_MIN_RING (bypass ring sur les
        # appels netcfg_* directs).
        if name.startswith("netcfg_"):
            _nr = self._TOOL_MIN_RING.get(name, 3)
            if ring > _nr:
                return f"SECURITY: Acces refuse (agent ring {ring} > max autorise {_nr})"
            return await self._handle_netcfg_proxy(name, args, agent, ring)

        # Proxy Docker MCP gateway (stdio, lazy-spawned) — sauf si handler natif handle_<name> existe
        if name.startswith("docker_") and not hasattr(self, f"handle_{name}"):
            # Ring par defaut _DOCKER_PROXY_MIN_RING (owner 28/10, apres inventaire MESURE) : les clients ring 1
            # atteignent le gateway VIA le hub (garde + journal) au lieu de MCP_DOCKER en direct.
            _nr = self._TOOL_MIN_RING.get(name, _DOCKER_PROXY_MIN_RING)
            if ring > _nr:
                return f"SECURITY: Acces refuse (agent ring {ring} > max autorise {_nr})"
            return await self._handle_docker_proxy(name, args, agent, ring)

        # Module red-team OPTIONNEL (laforge-redteam) : exegol/ctf_* ne dispatch que si
        # rebranché (LAFORGE_REDTEAM=1 + service :8768). Sinon erreur propre, pas de crash.
        if name in self._REDTEAM_TOOLS or name.startswith(("exegol_", "ctf_")):
            if not self._redteam_enabled():
                return {"error": "module redteam optionnel desactive — activer via "
                                 "LAFORGE_REDTEAM=1 + service :8768 (depot laforge-redteam)"}

        # Essaim Map-Reduce local (ForgeSwarm) — DAG validé puis workers // bornés
        if name == "nokido_ensure_service":
            return await self._handle_ensure_service(args, agent, ring)

        if name == "forge_deep_explore":
            return await self._handle_deep_explore(args, agent, ring)

        if name == "forge_spawn_swarm":
            return await self._handle_spawn_swarm(name, args, agent, ring)

        # Ultra-Review locale (ForgeAudit) — essaim read-only multi-prismes
        if name == "forge_trigger_audit":
            return await self._handle_trigger_audit(name, args, agent, ring)

        # Oracle d'exécution déterministe (sandbox offline) — pont LLM↔vérité
        if name == "oracle_python_repl":
            return await self._handle_oracle_python_repl(name, args, agent, ring)

        # Outils FORGES (forge_tool_forger) exposes en MCP : 2 generiques + dyn_<nom>/outil.
        if name in ("forge_call_dynamic", "forge_list_dynamic_tools") or name.startswith("dyn_"):
            return await self._handle_forge_dynamic(name, args, agent, ring)

        method_name = f"handle_{name}"
        if hasattr(self, method_name):
            ring_needed = self._get_ring_needed(name, args)
            if ring > ring_needed:
                return f"SECURITY: Acces refuse (agent ring {ring} > max autorise {ring_needed})"
            # IDN-RSP-002 (owner 17/12, observe seul) : RSP juge l'appel avec son ACTION (lectures prouvees hors
            # execution). NOKIDO_RSP_MODE : observe (defaut) journalise, enforce refuse ; decision indisponible en
            # enforce = refus (fail-closed). NR tests/nr/test_rsp_decision_par_action_nr.py
            try:
                from nokido_agent.tools import forge_rsp_gate

                _rsp = forge_rsp_gate.decider_appel(name, args, ring)
                if _rsp["verdict"] == "non_conforme":
                    logger.warning("[RSP][%s] %s ring=%s tool=%s action=%s -> %s", _rsp["mode"], agent, ring,
                                   name, args.get("action") if isinstance(args, dict) else None, _rsp["reason"])
                    if _rsp["refuser"]:
                        return f"SECURITY: RSP refuse l'execution ({_rsp['reason']})"
            except Exception as _rsp_e:  # noqa: BLE001 - jamais muet ; fail-closed si enforce
                logger.warning("[RSP] decision indisponible (%s) | consequence: appel non juge par RSP",
                               type(_rsp_e).__name__)
                import os as _rsp_os

                if _rsp_os.environ.get("NOKIDO_RSP_MODE", "").strip().lower() == "enforce":
                    return "SECURITY: RSP indisponible en mode enforce (fail-closed)"

            # ── ACCESS SWITCHES — droits dynamiques ReBAC ────────────────────
            # Couche complémentaire au ring : switches DB configurables à chaud.
            # check_access() retourne (allowed|None, reason).
            # None = pas de règle → déléguer au ring check existant (déjà passé).
            # False = DENY explicite → bloquer même si ring OK.
            try:
                import sys as _sw_sys, os as _sw_os

                _sw_app = str(_sw_os.path.join(_sw_os.path.dirname(__file__)))
                if _sw_app not in _sw_sys.path:
                    _sw_sys.path.insert(0, _sw_app)
                from nokido_agent.app.forge_access_switches import check_access as _check_sw

                _resource = args.get("path", args.get("filepath", name))
                _sw_result, _sw_reason = _check_sw(agent, str(_resource), name, ring)
                if _sw_result is False:
                    return f"SECURITY: Switch DENY {agent}→{_resource}:{name} ({_sw_reason})"
                # True ou None → continuer (True = allow explicite, None = pas de règle)
            except ImportError:  # muet-ok : forge_access_switches optionnel ou absent, fail-open voulu
                pass  # module pas encore dispo → fail-open
            except Exception as _swe:
                logger.debug(f"[access_switches] skip: {_swe}")
            # ─────────────────────────────────────────────────────────────────

            corr_id = None
            start_evt_id = None
            if name not in ("event_publish", "event_history"):
                try:
                    if not hasattr(self, "_event_bus"):
                        from nokido_agent.app.forge_state_manager import EventBus

                        self._event_bus = EventBus(self.state_mgr)
                    import uuid as _uuid

                    corr_id = f"tool_{name}_{_uuid.uuid4().hex[:8]}"
                    # Offload SQLite sync hors event-loop (wedge trigger #2, RCA 2026-07-02/03)
                    args_preview = await asyncio.to_thread(self._archive_long_args, args, agent, name)
                    start_evt_id = self._event_bus.publish(
                        topic=f"tool.{name}.start",
                        kind="tool_call",
                        data={"args": args_preview, "ring": ring, "caller": agent},
                        agent=agent,
                        corr_id=corr_id,
                        trusted=True,
                    )
                except Exception as _e:
                    logger.debug(f"EventBus start emit skipped: {_e}")

            handler = getattr(self, method_name)
            t0 = time.monotonic()
            _io0 = _io_lus_processus()   # 3/11 : octets lus par CETTE requete (observation)
            try:
                _REQUETES_EN_VOL[0] += 1
                try:
                    result = await handler(args, agent, ring)
                finally:
                    _REQUETES_EN_VOL[0] -= 1
                    _noter_io_requete(name, agent, _io0, _io_lus_processus(),
                                      round((time.monotonic() - t0) * 1000, 1), _REQUETES_EN_VOL[0])
                # Choix owner 6/11 : point d'envoi unique, le prive reste retenu pour les agents exposes (membrane).
                from nokido_agent.app.forge_sovereign_membrane import filtrer_sortie_agent
                result = filtrer_sortie_agent(result, agent, args, ring)
                elapsed_ms = round((time.monotonic() - t0) * 1000, 1)

                if name not in ("event_publish", "event_history") and hasattr(self, "_event_bus"):
                    try:
                        result_str = str(result)
                        self._event_bus.publish(
                            topic=f"tool.{name}.end",
                            kind="tool_result",
                            data={
                                "ok": not result_str.startswith(("ERR", "SECURITY", "Erreur", "FAIL", "SECRET GUARD")),
                                "latency_ms": elapsed_ms,
                                "result_summary": _resume_pour_bus(result_str, name),
                            },
                            agent="HUB",
                            corr_id=corr_id,
                            parent_id=start_evt_id if isinstance(start_evt_id, str) else None,
                            trusted=True,
                        )
                    except Exception as _e:
                        logger.debug(f"EventBus end emit skipped: {_e}")
                # GUARD DE SORTIE = SAFETY NET contre les DUMPS bruts volumineux
                # (stdout shell, HTML render, output pentest — re-ciblables via
                # grep/filtre), PAS un distillateur routinier. RÈGLE D'OR : la
                # frugalité ne doit JAMAIS réduire l'intelligence -> on n'agit QUE
                # sur une ALLOWLIST de tools à sortie BRUTE, JAMAIS sur les porteurs
                # de signal (ask/rag/research_agent/crawl/read/read_function_body/
                # orchestrate/bundle/skill/biblio/graph...). JSON laissé intact.
                # Seuil haut (12k) = ne mord que sur le pathologique. Opt-out
                # FORGE_TOOL_OUTPUT_CAP=0.
                _CAP_TOOLS = {"run", "browser", "netcfg"}
                if isinstance(result, str) and name in _CAP_TOOLS:
                    if result.lstrip()[:1] not in ("{", "["):  # JSON laissé intact
                        result = self._strip_output_noise(result)
                    result = self._plafonner_sortie(result, name, agent, args=args)
                # -- ENVELOPPE M2M -- auto-surface postal, UNIVERSEL (ce dispatcher = toutes les
                # surfaces MCP : HTTP CLI + desktop via bridge). Flag OFF par defaut + fail-open :
                # ne casse JAMAIS un tool call. Anti-spoof (identite forte) : ring < 4 = token-
                # prouve (resolve_identity planche tout header non authentifie a HEADER_FLOOR=4).
                # On ne draine QUE l'agent resolu -> zero fuite cross-agent.
                try:
                    if (os.environ.get("LAFORGE_M2M_ENVELOPE", "0") == "1"
                            and isinstance(result, str) and int(ring) < 4
                            and str(agent).upper() not in ("HUB", "UNKNOWN")):
                        from nokido_agent.app.forge_postal import envelope_for as _envf

                        _env = _envf(agent)
                        if _env:
                            result = result + _env
                except Exception as e:
                    logger.debug("[m2m_envelope] recuperation enveloppe impossible (%s) | consequence: messages en attente non ajoutes au resultat", type(e).__name__, exc_info=True)
                    pass  # fail-open : l'enveloppe M2M ne casse jamais un tool call

                # -- L1 : FILTRAGE DES SECRETS EN SORTIE D'OUTIL (2026-09-12) --
                # Mesure AST du jour : `forge_mcp_registry`, `mcp_server_tools` et
                # `mcp_bridge` rendaient leurs resultats avec ZERO appel de
                # filtrage. Les cinq porteurs sont pourtant cables et `post_flight`
                # a six appelants — tous sur des chemins LLM, AUCUN ici.
                #
                # Un firewall sur le PROMPT protege ce qu'on ENVOIE. Une sortie
                # d'outil est l'AUTRE direction : elle entre dans le contexte du
                # modele sans passer par la porte d'entree. Un `cat` de fichier de
                # configuration, un `env`, un journal portant un jeton : le secret
                # revient par le RESULTAT.
                #
                # `redact_tool_output` applique les DEUX jeux de motifs du depot,
                # mesures DISJOINTS a 100 % (12 d'infrastructure, 10 de clefs
                # d'API), en ecartant l'heuristique `[A-Za-z0-9]{64}` qui matchait
                # tout hash sha256.
                if isinstance(result, (str, dict, list, tuple)) and result:
                    try:
                        from nokido_agent.app.forge_semantic_firewall import (
                            redact_tool_output as _redact_outil,
                        )

                        _bilan = {"secrets_rediges": 0, "dont_infrastructure": 0, "dont_clefs_api": 0}
                        result = _filtrer_sortie_recursif(result, _redact_outil, outil=name, bilan_acc=_bilan)
                        if _bilan["secrets_rediges"]:
                            logger.warning(
                                "[L1] %s : %d secret(s) rediges avant remise au "
                                "modele (%d infra + %d clefs)", name,
                                _bilan["secrets_rediges"],
                                _bilan["dont_infrastructure"],
                                _bilan["dont_clefs_api"])
                    except Exception as _fe:  # noqa: BLE001
                        # Fail-closed (MEM-EGRESS-002) : si le filtre de sortie est en panne,
                        # aucun contenu brut ne part au modele ; le dispatch reste vivant en
                        # retenant la sortie derriere un refus court et stable.
                        logger.error(
                            "[L1] filtrage de la sortie de %s INDISPONIBLE (%s: %s) "
                            "— sortie retenue (fail-closed)",
                            name, type(_fe).__name__, str(_fe)[:100])
                        result = f"ERR_FILTRE_SORTIE: sortie de {name} retenue (filtre indisponible)"
                return result
            except SecretGuardViolation as e:
                # v3 : violation SecretGuard = retour clair au caller, log deja fait par le guard
                elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
                if name not in ("event_publish", "event_history") and hasattr(self, "_event_bus"):
                    try:
                        self._event_bus.publish(
                            topic=f"tool.{name}.end",
                            kind="tool_result",
                            data={"ok": False, "latency_ms": elapsed_ms, "error": _resume_pour_bus(f"SecretGuardViolation: {e}", name)},
                            agent="HUB",
                            corr_id=corr_id,
                            parent_id=start_evt_id if isinstance(start_evt_id, str) else None,
                            trusted=True,
                        )
                    except Exception as e_pub:
                        logger.debug("[event_bus] publication violation secret impossible (%s) | consequence: audit bus non emis pour cette violation", type(e_pub).__name__, exc_info=True)
                        pass
                return _detail_exception_sur(e, name)
            except Exception as e:
                elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
                _detail_sur = _detail_exception_sur(e, name)
                logger.error("Erreur handler %s: %s: %s", name, type(e).__name__, _detail_sur)
                if name not in ("event_publish", "event_history") and hasattr(self, "_event_bus"):
                    try:
                        self._event_bus.publish(
                            topic=f"tool.{name}.end",
                            kind="tool_result",
                            data={"ok": False, "latency_ms": elapsed_ms, "error": _resume_pour_bus(f"{type(e).__name__}: {e}", name)},
                            agent="HUB",
                            corr_id=corr_id,
                            parent_id=start_evt_id if isinstance(start_evt_id, str) else None,
                            trusted=True,
                        )
                    except Exception as e_pub:
                        logger.debug("[event_bus] publication erreur handler impossible (%s) | consequence: audit bus non emis pour l'echec de cet outil", type(e_pub).__name__, exc_info=True)
                        pass
                return f"ERR: {type(e).__name__}: {_detail_sur}"
        return f"{OUTIL_INCONNU}: {name}"

    # Ring minimum par tool (défense en profondeur côté registry)
    # REPLI de dernier recours du garde de corrigibilite. DUPLIQUE deliberement
    # `forge_corrigibility.MUTATING_TOOLS` : quand ce module est lui-meme
    # inatteignable, le dispatch n'a plus aucune autre source pour savoir quels
    # tools mutent le monde. Une duplication non testee derive ; celle-ci est
    # verrouillee par `tests/nr/test_corrigibilite_failclosed_nr.py`, qui echoue
    # des que les deux listes divergent.
    _CORRIGIBILITE_MUTANTS_REPLI: frozenset = frozenset((
        "acp", "agy_config", "agy_run", "apply_patch", "bundle", "docker_action",
        "dyn_orchestrate", "edit", "execute", "forge_call_dynamic",
        "forge_spawn_swarm", "governed_edit", "loop_orchestrate",
        "manage_forge_lifecycle", "nokido_ensure_service", "orchestrate",
        "plan", "run", "task", "trigger_autonomous_evolution", "write",
    ))

    _TOOL_MIN_RING: dict = {
        "nokido_ensure_service": 4,
        "tool_scope": 3,
        "forge_deep_explore": 4,
        "forge_call_dynamic": 2,
        "forge_list_dynamic_tools": 2,
        "write": 0,
        "set_mode": 0,
        "governed_edit": 3,
        "auto_test": 1,
        "trigger_autonomous_evolution": 1,
        "crawl": 1,
        "manage_forge_lifecycle": 3,
        "query": 2,
        "event": 2,
        # poll: 14 512 appels mesures, `handle_poll` present, mais ABSENT de ce dict
        # jusqu'au 2026-08-12. Consequence exacte : le dispatch le laissait passer
        # (defaut ring 3 via `.get(name, 3)`) tandis que `tools/list` ne le montrait
        # a personne — un outil massivement utilise et invisible au catalogue. Le
        # declarer a 3 n'accorde AUCUN privilege nouveau : il aligne la vitrine sur
        # ce qui etait deja permis.
        "poll": 3,
        # run/hub/task/rag: min_ring=3 (sync DB) → visible + exécutable par GEMINI (ring 3)
        "run": 3,
        "oracle_python_repl": 3,
        "hub": 3,
        "task": 3,
        "rag": 3,
        "read": 3,
        # github/memory : MEME DEFAUT QUE `poll` ci-dessus, re-paye le 2026-09-13.
        # Handlers presents, schemas complets, dispatch ouvert (`.get(name, 3)`) --
        # mais ABSENTS de ce dict, donc `tools/list` ne les montrait A PERSONNE.
        # CODEX a donc cherche un depot par `run action=github`, faute de voir le
        # tool `github` ; or `run` n'expose ni `repo` ni `sub`, l'URL devenait
        # `https://api.github.com/repos/` et GitHub rendait 404 -- lu des heures
        # durant comme « le hub n'a pas acces », alors que le jeton du coffre rend
        # HTTP 200 push=True sur ce meme depot. Declarer a 3 n'accorde AUCUN
        # privilege nouveau : on aligne la vitrine sur ce qui etait deja permis.
        "github": 3,
        "memory": 3,
        "query_json": 3,
        "web_search": 3,
        "ask": 3,
        # 26/11 (owner) : conseil tire en pleine tache, appelle un LLM comme `ask` -> meme ring.
        "conseiller": 3,
        "route_task": 3,
        "docker_action": 2,
        "research_agent": 3,
        "biblio": 3,
        "skill": 3,
        "read_function_body": 3,
        "get_file_skeleton": 4,
        "get_function_dependencies": 4,
        # Lecture seule, agrege des organes deja exposes : meme ring qu'eux.
        "introspect": 4,
        # netcfg : tool unifie verb-dispatcher (12 netcfg_* collapses en 1).
        # action=open_terminal gardee ring<=1 dans handle_netcfg.
        "netcfg": 3,
        # legacy : netcfg_open_terminal garde ring 1 pour la branche de
        # compat startswith (les autres netcfg_* -> defaut 3).
        "netcfg_open_terminal": 1,
        "forge_spawn_swarm": 2,
        "forge_trigger_audit": 2,
        # orchestrate : agentic loop Qwen → tool_calls → dispatch (ring 2 min)
        "orchestrate": 2,
        "loop_orchestrate": 2,
        "bundle": 2,
        "plan": 2,
        "execute": 2,
        "route_dt": 2,
        "cross_platform_fs": 2,
        "graph_edge_score": 3,
        "graph_cve_propagate": 2,
        "graph_ppr": 2,
        # ── forge.swarm.* : blackboard zoné (write-funnel mono-writer) ──
        "blackboard_read_zone": 4,
        "blackboard_propose_fact": 2,
        "forge_stats": 4,
        "agy_run": 2,
        "agy_config": 3,
        # acp : ring <= 1, comme les outils qui pilotent un CLI sous le compte owner
        "acp": 1,
        "agy_add_dir": 2,
    }
    # Tools exposés par défaut si agent non identifié (ring > 3)
    _TOOLS_PUBLIC: set = {"web_search", "ask", "hub", "forge_deep_explore", "nokido_ensure_service"}

    # Sous-actions valides du tool unifie `netcfg` (proxy netcfg-agent-mcp :8767)
    _NETCFG_ACTIONS: frozenset = frozenset(
        {
            "ping",
            "vendors",
            "list_equipments",
            "get_dashboard",
            "topology",
            "audit",
            "verify_chain",
            "preview_deploy",
            "open_terminal",
            "export_topology",
            "vendor_search",
            "vendor_stats",
        }
    )

    async def handle_plan(self, args: dict, agent: str, ring: int) -> str:
        """Handler GOAP Planner — décompose un goal en subgoals + exécution optionnelle."""
        goal = args.get("goal")
        if not goal:
            return "ERR: parametre 'goal' requis"

        ring_max = int(args.get("ring_max", 2))
        context = args.get("context", {})
        do_execute = bool(args.get("execute", False))

        import sys

        sys.path.insert(0, str(self.root))
        try:
            from nokido_agent.app.forge_goap import execute_plan, planifier

            async def _gated_dispatch(intent: dict) -> dict:
                res = await self.dispatch(intent.get("method"), intent.get("params", {}),
                                          agent=agent, ring=ring)
                return classer_retour_intent(res, intent)

            # Lot C (26/11) : catalogue -> moteur symbolique sans LLM ; plan LLM degenere -> refus PLAN_DEGENERE.
            # Seul un plan LLM non degenere est executable ici (`plan` est None sinon).
            result, plan = await planifier(goal, context=context, ring_max=ring_max)
            if do_execute and plan is None:
                result["execution"] = "non executee : plan symbolique ou refuse"
            if do_execute and plan is not None:
                traj = await execute_plan(plan, dispatch_fn=_gated_dispatch)
                result["trajectory"] = {
                    "job_id": traj.job_id,
                    "steps": [{"intent": s.intent, "status": s.status, "result": s.result} for s in traj.steps],
                }
            return json.dumps(result, ensure_ascii=False, indent=2)
        except Exception as e:
            return f"ERR handle_plan: {type(e).__name__}: {e}"

    async def handle_execute(self, args: dict, agent: str, ring: int) -> str:
        """Exécute un PlanTree sérialisé (plan JSON issu de handle_plan)."""
        import sys, json as _j

        sys.path.insert(0, str(self.root))
        plan_dict = args.get("plan")
        if not plan_dict:
            return "ERR: parametre 'plan' requis (JSON PlanTree)"
        if isinstance(plan_dict, str):
            try:
                plan_dict = _j.loads(plan_dict)
            except Exception as e:
                return f"ERR: plan JSON invalide: {e}"
        try:
            from nokido_agent.app.forge_goap import execute_plan, PlanTree, SubGoal
            from dataclasses import fields as _fields

            async def _gated_dispatch(intent: dict) -> dict:
                res = await self.dispatch(intent.get("method"), intent.get("params", {}),
                                          agent=agent, ring=ring)
                return classer_retour_intent(res, intent)

            sgs = []
            for sg_data in plan_dict.get("subgoals", []):
                if isinstance(sg_data, dict):
                    sgs.append(SubGoal(name=sg_data.get("name", ""), actions=sg_data.get("actions", [])))
                else:
                    sgs.append(sg_data)

            clean_dict = {k: plan_dict[k] for k in plan_dict if k in {f.name for f in _fields(PlanTree)}}
            clean_dict["subgoals"] = sgs
            plan = PlanTree(**clean_dict)
            traj = await execute_plan(plan, dispatch_fn=_gated_dispatch)
            return _j.dumps(
                {
                    "ok": True,
                    "job_id": traj.job_id,
                    "steps": [{"intent": s.intent, "status": s.status, "result": s.result} for s in traj.steps],
                },
                ensure_ascii=False,
                indent=2,
            )
        except Exception as e:
            return f"ERR handle_execute: {type(e).__name__}: {e}"

    async def handle_bundle_read(self, args: dict, agent: str, ring: int) -> str:
        """Lit fichiers + grep + RAG en un seul call. Économise N round-trips."""
        import re as _re, sqlite3 as _sq, json as _j

        files_out, grep_out, rag_out = {}, [], []

        for fp in args.get("files", []):
            p = self.root / fp if not Path(fp).is_absolute() else Path(fp)
            if p.exists():
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[:100]
                files_out[fp] = lines

        import shutil as _sh, subprocess as _sp, shlex as _sl # Added imports

        g = args.get("grep")
        if g:
            pat, gpath_str = g.get("pattern", ""), str(self.root / g.get("path", "app"))
            if pat and Path(gpath_str).exists():
                rg_path = _sh.which("rg")
                if rg_path:
                    # Use ripgrep
                    try:
                        command = [rg_path, "--json", "-P", pat, gpath_str]
                        proc = await asyncio.to_thread(lambda: _sp.run(command, capture_output=True, text=True, check=False, encoding="utf-8", errors="replace"))
                        if proc.returncode in (0, 1):  # 0 = matches, 1 = no matches
                            for line in proc.stdout.splitlines():
                                try:
                                    json_line = _j.loads(line)
                                    if json_line.get("type") == "match":
                                        file_path = json_line["data"]["path"]["text"]
                                        match_text = [json_line["data"]["lines"]["text"]]
                                        if match_text:
                                            grep_out.append({"file": file_path, "matches": match_text[:10]})
                                except _j.JSONDecodeError:  # muet-ok : ligne ripgrep non-JSON ignoree dans le flux
                                    continue
                    except Exception as _e:
                        grep_out.append({"error": f"ripgrep failed: {type(_e).__name__}: {_e}"})
                else:
                    # No ripgrep binary -> python re fallback
                    try:
                        rx = _re.compile(pat)
                        base = Path(gpath_str)
                        targets = list(base.rglob("*.py")) if base.is_dir() else [base]
                        for fpath in targets[:2000]:
                            try:
                                for ln in fpath.read_text(encoding="utf-8", errors="replace").splitlines():
                                    if rx.search(ln):
                                        grep_out.append({"file": str(fpath), "matches": [ln[:300]]})
                                        break
                            except Exception:  # muet-ok : fichier illisible ignore lors du balayage de repli regex
                                continue
                    except Exception as _e:
                        grep_out.append({"error": f"re fallback failed: {type(_e).__name__}: {_e}"})

        # --- RAG (best-effort FTS5, lecture seule) ---
        rag_q = args.get("rag")
        if rag_q:
            try:
                _db = self.root / "RAG" / "embeddings.db"
                if _db.exists():
                    _con = _sq.connect(f"file:{_db.as_posix()}?mode=ro", uri=True)
                    try:
                        _rows = _con.execute(
                            "SELECT source, substr(text,1,300) FROM rag_fts WHERE rag_fts MATCH ? "
                            "ORDER BY bm25(rag_fts) LIMIT 8",
                            (rag_q,),
                        ).fetchall()
                        rag_out = [{"source": _s, "preview": _t} for _s, _t in _rows]
                    finally:
                        _con.close()
            except Exception as _e:
                rag_out.append({"error": f"rag failed: {type(_e).__name__}: {_e}"})

        return _j.dumps({"files": files_out, "grep": grep_out, "rag": rag_out}, ensure_ascii=False)

    async def handle_query_json(self, args: dict, agent: str, ring: int) -> str:
        """Queries a JSON or JSONL file using JsonQueryTool."""
        file_path = args.get("file_path")
        query = args.get("query")

        if not file_path or not query:
            return "ERR: 'file_path' and 'query' arguments are required."

        # Security check: Ensure the file path is within the allowed root
        abs_file_path = (self.root / file_path).resolve()
        if not abs_file_path.is_relative_to(self.root):
            return f"ERR: File path '{file_path}' is outside the allowed project directory."

        try:
            from nokido_agent.app.forge_json_query import JsonQueryTool  # lazy: découple le gate du module
        except Exception as _e:
            return f"ERR: JsonQueryTool indisponible: {type(_e).__name__}: {_e}"
        json_query_tool = JsonQueryTool()
        result = json_query_tool.query_json(str(abs_file_path), query)
        return json.dumps(result, ensure_ascii=False)


    async def handle_bundle(self, args: dict, agent: str, ring: int) -> str:
        """
        Exécute une séquence de tool calls MCP en un seul round-trip.
        S'arrête à la première erreur pour éviter des corruptions en chaîne.
        """
        import json as _j

        calls = args.get("calls", [])
        if not isinstance(calls, list):
            return "ERR: 'calls' doit être une liste."

        results = []
        for i, call in enumerate(calls):
            tool = call.get("tool")
            t_args = call.get("args", {})
            if not tool:
                results.append({"index": i, "status": "ERR", "error": "tool name missing"})
                break

            try:
                res = await self.dispatch(tool, t_args, agent=agent, ring=ring)
                str_res = str(res)
                if str_res.startswith(("ERR", "SECURITY", "SECRET GUARD", "FAIL")):
                    results.append({"index": i, "tool": tool, "status": "ERR", "result": str_res})
                    break
                results.append({"index": i, "tool": tool, "status": "OK", "result": str_res})
            except Exception as e:
                results.append({"index": i, "tool": tool, "status": "ERR", "error": str(e)})
                break

        return _j.dumps(
            {"executed": len(results), "total": len(calls), "results": results}, ensure_ascii=False, indent=2
        )

    # ── Module red-team OPTIONNEL (laforge-redteam) — gate de visibilité ──────────
    # exegol/ctf_* = capacité offensive dans un dépôt séparé rebranchable. Par défaut
    # OFF : invisibles de tout tools/list (cœur propre). ON (LAFORGE_REDTEAM=1 + service
    # :8768) : réapparaissent pour ring<=2 — SAUF agents en denylist (Fable/BRIDGE).
    _REDTEAM_TOOLS = frozenset({"exegol", "ctf_solver", "ctf_browser"})
    _REDTEAM_DYN_PREFIXES = ("dyn_redteam_", "dyn_exegol", "dyn_ctf")
    # Denylist namespace par agent : BRIDGE (Claude/Fable) ne voit JAMAIS l'offensif,
    # même module branché — sa garantie durable est ici, pas dans le ring.
    _AGENT_TOOL_DENY = {"BRIDGE": frozenset(_REDTEAM_TOOLS | set(_REDTEAM_DYN_PREFIXES))}

    @staticmethod
    def _redteam_enabled() -> bool:
        """Module optionnel laforge-redteam rebranché ? Lu LIVE à chaque tools/list :
        env LAFORGE_REDTEAM=1 OU marqueur `sandbox/redteam.enabled` (posé/retiré par le
        service :8768 → rebranch sans restart hub)."""
        import os
        from pathlib import Path
        if os.environ.get("LAFORGE_REDTEAM", "0") == "1":
            return True
        try:
            return (Path(__file__).resolve().parent.parent / "sandbox" / "redteam.enabled").exists()
        except Exception:
            return False

    def get_tool_list(self, ring: int = 4, agent: str = "UNKNOWN") -> List[Dict[str, Any]]:
        """
        Retourne les tools filtrés selon le ring de l agent.
        Ring 0 (admin) : tous les tools.
        Ring 4+ (non identifié) : subset minimal public.
        Principe organique : la membrane expose ce qui est nécessaire,
        pas tout ce qui existe — couplage structurel minimal par défaut.
        """
        allowed = {n for n, r in self._TOOL_MIN_RING.items() if ring <= r} if ring <= 3 else self._TOOLS_PUBLIC
        rt_off = not self._redteam_enabled()
        deny = self._AGENT_TOOL_DENY.get(agent, ())

        def _blocked(n: str) -> bool:
            # module optionnel désactivé → offensif invisible (statique + dynamique)
            if rt_off and (n in self._REDTEAM_TOOLS or n.startswith(self._REDTEAM_DYN_PREFIXES)):
                return True
            # denylist par agent (BRIDGE/Fable) : offensif jamais exposé, même module ON
            return any(n == d or n.startswith(d) for d in deny)

        # Outils forges dynamiques (dyn_<nom>) : noms non-statiques -> autorises a ring<=2
        # (le ring est porte par forge_call_dynamic ; l'exec passe par SecretGuard).
        visible = [t for t in self._all_tools()
                   if (t["name"] in allowed or (ring <= 2 and t["name"].startswith("dyn_")))
                   and not _blocked(t["name"])]
        # Sprint 2 : scope dynamique par agent (tool_scope). VISIBILITE seule —
        # le dispatch reste ouvert (un outil hors scope demeure appelable).
        _scope = None
        try:
            from nokido_agent.app import forge_tool_scope as _ts
            # Perimetre DECLARE par defaut. Avec LAFORGE_TOOLS_LIST_ROLESCOPE,
            # on prend `expected_scope_for` : declare d'abord, sinon DERIVE du
            # role (profil system-owned) -- ce qui ferme le bypass opt-out, un
            # agent ne pouvant plus elargir sa vue en ne declarant rien.
            # ACTIF par defaut (decision owner 2026-10-24 ; mesure des
            # regressions : rapport_scope_role_defaut_20261024.md), desarme par
            # LAFORGE_TOOLS_LIST_ROLESCOPE=0. Echappatoire par client :
            # `tool_scope set intent=all`. Un outil appele >= N fois en 7 j
            # rejoint le groupe du role. Le dispatch reste ouvert.
            if _ts.rolescope_enabled():
                _scope, _src = _ts.expected_scope_for(agent)
            else:
                _scope, _src = _ts.active_tools_for(agent), "declared"
            if _scope:
                visible = [t for t in visible if t["name"] in _scope]
        except Exception as _se:
            # fail-open volontaire (ne jamais casser tools/list), mais PAS muet :
            # un scope qui s'evapore sur une erreur d'import doit laisser une trace.
            logger.debug("[tool_scope] perimetre indisponible (fail-open) : %s", _se)
        # Outils du gateway Docker MCP (owner 28/10) : lus dans le CATALOGUE EN CACHE, jamais en reveillant
        # Docker ; seulement pour le ring autorise a les appeler (meme regle que la garde de dispatch).
        # 31/10 : le SCOPE vaut aussi pour eux -- ajoutes apres le filtre, ils lui echappaient (test_tool_scope rouge
        # sur toute machine qui a le cache : 6 docker_mcp-* dans un scope code_recon).
        _deja = {t["name"] for t in visible}
        visible.extend(t for t in self._docker_tools_en_cache(ring)
                       if t["name"] not in _deja and (not _scope or t["name"] in _scope))
        # Sprint 1 anti context-bomb : vue telegraphique NEGOCIEE par client.
        ca = self._compact_agents()
        if ca and ("*" in ca or (agent or "").upper() in ca):
            return self._compact_tools(visible)
        return visible

    def _docker_tools_en_cache(self, ring: int) -> List[Dict[str, Any]]:
        """Outils docker_* depuis forge_docker_supervisor.catalogue_en_cache() : ABSENT n'ajoute rien
        (ce n'est pas « aucun outil »), PERIME reste visible mais le dit. Ring : _DOCKER_PROXY_MIN_RING."""
        try:
            from nokido_agent.app.forge_docker_supervisor import catalogue_en_cache
            cat = catalogue_en_cache()
        except Exception as e:
            logger.debug("[docker] catalogue illisible : %s", e)
            return []
        if cat.get("etat") not in ("FRAIS", "PERIME"):
            return []
        # 07/11 (accord owner) : catalogue PERIME = 0 outil liste (economie ~800 jetons/session, audit AGY).
        # Un catalogue frais continue de les lister ; docker_action (natif) n'est pas touche.
        if cat.get("etat") == "PERIME":
            return []
        # 16/11 (choix owner) : catalogue FRAIS = 103 outils, tools/list passait de 49 a 152. Masques par defaut,
        # appel par nom ouvert (decouverte : docker_mcp-find). Interrupteur global lu a chaque appel.
        if os.environ.get("LAFORGE_DOCKER_TOOLS_LIST", "").strip() != "1":
            return []
        out: List[Dict[str, Any]] = []
        for t in cat.get("outils") or []:
            natif = (t or {}).get("name") if isinstance(t, dict) else None
            if not natif:
                continue
            nom = f"docker_{natif}"
            if hasattr(self, f"handle_{nom}") or ring > self._TOOL_MIN_RING.get(nom, _DOCKER_PROXY_MIN_RING):
                continue
            desc = t.get("description") or f"Docker MCP gateway tool: {natif}"
            out.append({"name": nom, "description": desc,
                        "inputSchema": t.get("inputSchema") or {"type": "object", "properties": {}}})
        return out

    # v3.1 : champ `explanation` (pattern Cursor / Augment). SANS description depuis le 31/10 (choix owner, phase 1
    # de l'audit des schemas) : la meme phrase repetee sur 63 outils coutait ~756 tokens par tools/list (17 % du
    # catalogue). La consigne vit UNE fois, dans les instructions du serveur MCP ; le nom du champ suffit.
    _EXPLANATION_FIELD: Dict[str, str] = {"type": "string"}

    def _inject_explanation_field(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Injecte `explanation` (optionnel) dans inputSchema.properties de
        chaque tool. Idempotent : ne touche pas si deja present.
        """
        for t in tools:
            schema = t.get("inputSchema") or {}
            props = schema.setdefault("properties", {})
            if "explanation" not in props:
                props["explanation"] = dict(self._EXPLANATION_FIELD)
            # NOTE : volontairement PAS ajoute dans `required` (mode warn).
        return tools

    async def handle_tool_scope(self, args: Dict[str, Any], agent: str, ring: int):
        """Sprint 2 anti context-bomb : scope dynamique du catalogue par agent.
        Delegue a forge_tool_scope (classifieur semantique LOCAL + etat +
        push list_changed). Sync -> to_thread (embeddings = I/O, anti-wedge)."""
        try:
            import sys as _s, os as _o
            _app = _o.path.dirname(_o.path.abspath(__file__))
            if _app not in _s.path:
                _s.path.insert(0, _app)
            from nokido_agent.app.forge_tool_scope import handle as _ts_handle
            return await asyncio.to_thread(_ts_handle, dict(args or {}), agent, ring)
        except Exception as e:  # noqa: BLE001 - jamais casser le dispatch
            return {"intent_code": "ERR_SCOPE_INTERNAL", "error": str(e)[:200]}

    # ── Mode compact negocie par client (Sprint 1 anti context-bomb) ────────
    # Vue TELEGRAPHIQUE du catalogue pour les surfaces sans deferral de schemas
    # (AGY, bridge stdio, cline). Opt-in par agent : env LAFORGE_TOOLS_COMPACT
    # ("*" ou CSV de noms) OU marqueur sandbox/tools_compact.txt (CSV, lu LIVE
    # a chaque tools/list -> toggle sans restart hub, miroir _redteam_enabled).
    # Le catalogue CANONIQUE n'est jamais modifie (copie par tool).
    _COMPACT_DESC_MAX = 200
    _COMPACT_PROP_DESC_MAX = 80
    _COMPACT_EXPLANATION_DESC = ""   # 31/10 : plus de description par outil (instructions serveur)

    def _compact_agents(self) -> set:
        """Agents ayant negocie la vue compacte. Lu LIVE a chaque tools/list."""
        raw = os.environ.get("LAFORGE_TOOLS_COMPACT", "") or ""
        try:
            marker = Path(__file__).resolve().parent.parent / "sandbox" / "tools_compact.txt"
            if marker.exists():
                raw = raw + "," + marker.read_text(encoding="utf-8")
        except Exception as e:
            logger.debug("[compact_agents] lecture tools_compact.txt impossible (%s) | consequence: liste des agents compacts restreinte a la variable d'environnement", type(e).__name__, exc_info=True)
            pass  # marqueur best-effort : jamais bloquer tools/list
        return {a.strip().upper() for a in raw.replace(";", ",").split(",") if a.strip()}

    def _compact_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Vue telegraphique : 1re phrase + hint action= ; descriptions de
        proprietes tronquees ; enums/required/types INTACTS ; zero mutation
        du canonique (copie par tool)."""
        import re  # local : le `import re` module-level du fichier est tardif
        out: List[Dict[str, Any]] = []
        for t in tools:
            t2 = dict(t)
            desc = (t2.get("description") or "").strip()
            first = desc.split("\n", 1)[0].strip()
            cut = first.find(". ")
            if 0 < cut < self._COMPACT_DESC_MAX:
                first = first[: cut + 1]
            m = re.search(r"action=[\w|\-]+", desc)
            hint = m.group(0) if (m and m.group(0) not in first) else ""
            budget = self._COMPACT_DESC_MAX - (len(hint) + 1 if hint else 0)
            if len(first) > budget:
                # budget - 3 : les points de suspension COMPTENT (budget - 1 sortait a budget + 2 : introspect 202 > 200)
                first = first[: max(0, budget - 3)].rstrip() + "..."
            if hint:
                first = (first + " " + hint)[: self._COMPACT_DESC_MAX]
            t2["description"] = first
            schema = t2.get("inputSchema") or {}
            props: Dict[str, Any] = {}
            for k, p in (schema.get("properties") or {}).items():
                p2 = dict(p)
                if k == "explanation":
                    p2.pop("description", None)   # 31/10 : consigne dans les instructions serveur, pas par outil
                else:
                    pd = p2.get("description")
                    if isinstance(pd, str) and len(pd) > self._COMPACT_PROP_DESC_MAX:
                        p2["description"] = pd[: self._COMPACT_PROP_DESC_MAX - 3] + "..."
                props[k] = p2
            t2["inputSchema"] = dict(schema)
            t2["inputSchema"]["properties"] = props
            out.append(t2)
        return out

    def _forge_dynamic_catalog(self) -> List[Dict[str, Any]]:
        """Outils FORGES exposes en MCP. 2 generiques (forge_call_dynamic,
        forge_list_dynamic_tools) + 1 entree `dyn_<nom>` par outil forge (A2,
        decouverte nommee). Lu a chaque tools/list -> frais. SecretGuard sur l'exec."""
        tools = [
            {"name": "forge_call_dynamic",
             "description": "Invoque un outil forge par son nom, quand il fait deja le travail. SecretGuard sur l'exec.",
             "inputSchema": {"type": "object", "properties": {
                 "name": {"type": "string", "description": "nom de l'outil forge"},
                 "kwargs": {"type": "object", "description": "arguments de l'outil"}},
                 "required": ["name"]}},
            {"name": "forge_list_dynamic_tools",
             "description": "Outils forges (nom, signature, description), avant d'appeler forge_call_dynamic.",
             "inputSchema": {"type": "object", "properties": {}}},
        ]
        try:
            import sys as _s
            from pathlib import Path as _P

            _app = str(_P(__file__).resolve().parent)
            if _app not in _s.path:
                _s.path.insert(0, _app)
            from nokido_agent.app.forge_tool_forger import forge_list_dynamic_tools

            # 31/10 (audit des schemas, phase 2, choix owner) : plus d'entree `dyn_<nom>` par outil forge -- 4 enveloppes
            # au meme contrat `kwargs` (~75 tok chacune) doublaient forge_call_dynamic, et `dyn_metier_dispatch` etait
            # refuse la ou `forge_call_dynamic name=metier_dispatch` passait (veille 26/09). La DECOUVERTE NOMMEE (A2)
            # reste : les noms sont cites dans la description de forge_call_dynamic. Le routage `dyn_<nom>` ->
            # forge_call_dynamic(<nom>) reste aussi (_handle_forge_dynamic) : un appelant reste sur l'ancien nom marche.
            noms = sorted(t["name"] for t in forge_list_dynamic_tools().get("tools", []) if t.get("name"))
            if noms:
                tools[0]["description"] += " Outils forges : " + ", ".join(noms) + " (detail : forge_list_dynamic_tools)."
        except Exception as e:  # noqa: BLE001
            import logging as _lg

            _lg.getLogger("Nokido.Registry").warning(
                "[catalogue] outils forges NON ajoutes au catalogue dynamique (%s: %s) "
                "| consequence: un client verra un catalogue INCOMPLET et conclura que "
                "l'outil n'existe pas, alors qu'il est seulement invisible",
                type(e).__name__, str(e)[:100])
        return tools

    async def _handle_forge_dynamic(self, name: str, args: Dict[str, Any], agent: str, ring: int):
        """Route les outils forges (ring 2). dyn_<nom> -> forge_call_dynamic(<nom>).
        L'exec est gardee par SecretGuard cote forge_tool_forger."""
        if ring > 2:
            return f"SECURITY: Acces refuse (agent ring {ring} > max autorise 2)"
        try:
            import sys as _s
            from pathlib import Path as _P

            _app = str(_P(__file__).resolve().parent)
            if _app not in _s.path:
                _s.path.insert(0, _app)
            from nokido_agent.app.forge_tool_forger import forge_call_dynamic, forge_list_dynamic_tools
        except Exception as e:
            return f"ERR: forge_tool_forger indisponible: {e}"
        if name == "forge_list_dynamic_tools":
            return forge_list_dynamic_tools()
        tool_name = args.get("name", "") if name == "forge_call_dynamic" else name[len("dyn_"):]
        if not tool_name:
            return "ERR: name requis"
        kwargs = args.get("kwargs", {}) or {}
        if not isinstance(kwargs, dict):
            return "ERR: kwargs doit etre un objet"
        return forge_call_dynamic(tool_name, **kwargs)

    def _all_tools(self) -> List[Dict[str, Any]]:
        """Catalogue complet — source de vérité interne.

        v3.1 : `explanation` est injecte dans tous les inputSchema via
        `_inject_explanation_field` (cf. _get_tool_catalog wrapper).
        """
        tools = self._inject_explanation_field(
            self._raw_tool_catalog() + self._forge_dynamic_catalog())
        return self._inject_annotations(tools)

    def _inject_annotations(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Injecte `annotations` (spec MCP 2026-07-28) depuis `forge_tool_annotations`.

        Le catalogue presentait `run` et `read` avec la meme neutralite : rien n'y
        disait lequel des deux peut detruire. Ces annotations le disent -- sans
        rien BLOQUER : ce qui bloque reste le videur, `forge_tool_gate` et les
        guards d'action. C'est une signaletique, pas une securite, et la spec
        elle-meme interdit d'y fonder une decision de securite.

        Un echec d'import ne passe PAS en silence : sans annotations, la spec
        presume chaque tool destructeur -- bon defaut, mais qui masquerait la
        disparition de la table. On le journalise une fois, puis on sert le
        catalogue : `tools/list` ne doit jamais casser pour un ornement.
        """
        try:
            from nokido_agent.app.forge_tool_annotations import annoter
        except Exception as _ae:  # table absente ou cassee : le DIRE, une fois
            if not getattr(self, "_annotations_signalees", False):
                self._annotations_signalees = True
                logger.warning(
                    "[annotations] table indisponible (%s) : le catalogue sort SANS "
                    "annotations -- chaque tool sera presume destructeur par defaut", _ae)
            return tools
        try:
            return annoter(tools)
        except Exception as _ae:
            if not getattr(self, "_annotations_signalees", False):
                self._annotations_signalees = True
                logger.warning(
                    "[annotations] injection echouee (%s) : catalogue brut servi", _ae)
            return tools

    def _raw_tool_catalog(self) -> List[Dict[str, Any]]:
        """Catalogue brut (sans injection de `explanation`)."""
        return [
            {
                "name": "tool_scope",
                "description": "Scope dynamique du catalogue MCP, quand tools/list deborde la tache. action=set|clear|status. set: intent -> classifieur semantique LOCAL -> tools/list reduit au groupe pertinent + CORE (push list_changed).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["set", "clear", "status"]},
                        "intent": {"type": "string"},
                        "target_agent": {"type": "string", "description": "Agent vise (defaut: appelant ; autre = ring<=1)"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "agy_run",
                "description": "Lance une commande du CLI agy (sans shell, 60 s), quand AGY doit agir.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "The command to run"},
                        "timeout": {"type": "integer", "description": "Optional timeout in seconds"},
                    },
                    "required": ["command"],
                },
            },
            {
                "name": "acp",
                "description": "Pilote un CLI agent (ACP) quand un autre agent doit traiter un prompt. ASYNCHRONE : rend {job_id, etat:REQUESTED} aussitot, op=resultat pour relire l'etat. Permissions via /acp, worktree acp_<cli> impose.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "op": {"type": "string", "enum": ["ouvrir", "envoyer", "fermer", "lister", "resultat"]},
                        "agent": {"type": "string", "enum": ["claude", "codex", "opencode", "agy"]},
                        "sid": {"type": "string"},
                        "prompt": {"type": "string"},
                        "mode": {"type": "string"},
                        "profil": {"type": "string", "enum": ["projet", "nu", "complet"],
                                   "description": "op=ouvrir, claude : contexte charge (defaut projet)"},
                        "job_id": {"type": "string"},
                    },
                    "required": ["op"],
                },
            },
            {
                "name": "agy_config",
                "description": "Cle du settings.json de chaque profil AGY, quand un reglage AGY doit changer.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["read", "write"], "description": "Read or write action"},
                        "key": {"type": "string", "description": "Settings key to read or write"},
                        "value": {"description": "Settings value to write (for write action)"},
                    },
                    "required": ["action", "key"],
                },
            },
            {
                "name": "agy_add_dir",
                "description": "Ajoute un dossier aux trustedWorkspaces AGY, quand AGY doit y travailler.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Absolute path to the workspace directory to trust"},
                    },
                    "required": ["path"],
                },
            },
            {
                "name": "nokido_ensure_service",
                "description": (
                    "Quand un service est arrete ou a relancer : garantit son etat (docker, searxng, hub, ollama, netcfg, "
                    "webhub, graph, embed, lmstudio ou Nokido<Nom>). Le hub detient les privileges : declarer l'intention, "
                    "jamais de script keeper."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "service": {"type": "string"},
                        "desired_state": {"type": "string", "enum": ["running", "stopped", "restarted"]},
                    },
                    "required": ["service"],
                },
            },
            {
                "name": "forge_deep_explore",
                "description": (
                    "Recon du code Nokido en local (0 token cloud), quand le sujet s'etale sur plusieurs fichiers. "
                    "intent = objectif ; target = regex qui resserre ; globs, breadth = perimetre. Digest file:line des "
                    "meilleurs extraits : une cible trop large le noie."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "intent": {"type": "string", "description": "What you want to understand (natural-language goal)."},
                        "target": {"type": "string", "description": "Optional regex/keywords (| = OR) to focus the search."},
                        "globs": {"type": "string", "description": "Optional comma globs (default app/forge_*.py,tools/*.py)."},
                        "breadth": {"type": "string", "enum": ["narrow", "medium", "wide"], "description": "Search breadth (default medium)."},
                    },
                    "required": ["intent"],
                },
            },
            {
                "name": "netcfg",
                "description": "netcfg-agent (:8767), quand on inspecte ou deploie la config reseau d'un equipement : action=ping|vendors|list_equipments|get_dashboard|topology|audit|verify_chain|preview_deploy|open_terminal|export_topology|vendor_search|vendor_stats. open_terminal=ring<=1.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": [
                                "ping",
                                "vendors",
                                "list_equipments",
                                "get_dashboard",
                                "topology",
                                "audit",
                                "verify_chain",
                                "preview_deploy",
                                "open_terminal",
                                "export_topology",
                                "vendor_search",
                                "vendor_stats",
                            ],
                        },
                        "shape_id": {"type": "string"},
                        "command": {"type": "string", "description": "open_terminal"},
                        "wait_ms": {"type": "integer", "description": "open_terminal"},
                        "format": {
                            "type": "string",
                            "enum": ["d2", "drawthe", "mermaid"],
                            "description": "export_topology",
                        },
                        "query": {"type": "string", "description": "vendor_search"},
                        "vendor": {"type": "string", "description": "vendor_search"},
                        "limit": {"type": "integer", "description": "vendor_search"},
                        "db_path": {"type": "string", "description": "verify_chain"},
                        "scale_m_per_px": {"type": "number", "description": "topology"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "run",
                # 31/10 (audit des schemas, phase 1) : la liste des actions n'est plus recopiee (elle est dans l'enum).
                # 09/12 (cliquet de poids, decision owner « alleger ») : 498 -> ~200 tokens ; le detail des actions
                # vit dans leurs handlers et leurs NR, la description garde les parametres et les gardes.
                "description": "Quand du code doit s'executer. "
                "trusted_script : script suivi par git, privilegie (path, script_args). shell : code ou commands=[...]. "
                "run_job : .py detache (C:/tmp ou depot ; online, script_args, lane = 1 job lourd, rss_cap_mb) -> job_id ; "
                "job_status/job_kill (job_id, force). integrer : forge_merge_gate sous compte owner (sha, fichiers, tests). "
                "gordon : Docker en lecture seule, accord owner. wolfram : calcul pur (question, network=true). "
                "moltbook : lecture (operation, post_id, question) ; preparer_post/preparer_commentaire = brouillon sans "
                "envoi ; publier (brouillon, sha) = accord owner. network = seul levier d'egress ; timeout en s (30).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": [
                                "github",
                                "python",
                                "shell",
                                "trusted_script",
                                "atlas_build",
                                "save_situation",
                                "atlas_get",
                                "make_snapshot",
                                "setup_check",
                                "restart_claude",
                                "audit_log",
                                "worker_status",
                                "run_job",
                                "job_status",
                                "job_kill",
                                "integrer",
                                "gordon",
                                "wolfram",
                                "moltbook",
                            ],
                        },
                        "code": {"type": "string"},
                        "path": {"type": "string"},
                        "operation": {"type": "string", "enum": ["home", "feed", "search", "post", "comments",
                                                                 "notifications", "profil",
                                                                 "preparer_post", "preparer_commentaire",
                                                                 "capter", "publier"]},
                        "post_id": {"type": "string"},
                        "brouillon": {"type": "string"},
                        "titre": {"type": "string"},
                        "contenu": {"type": "string"},
                        "submolt": {"type": "string"},
                        "script_args": {"type": "string"},
                        "script": {"type": "string"},
                        "online": {"type": "boolean"},
                        "job_id": {"type": "string"},
                        "force": {"type": "boolean"},
                        "notify_agent": {"type": "string"},
                        "lane": {"type": "string"},
                        "rss_cap_mb": {"type": "integer"},
                        "commands": {"type": "array", "items": {"type": "string"}},
                        "mode": {"type": "string", "enum": ["reconcilier", "reconcilier_sauvegarde", "verifier_livraison"]},
                        "sha": {"type": "string"},
                        "base": {"type": "string"},
                        "sauvegarde": {"type": "string"},
                        "fichiers": {"type": "array", "items": {"type": "string"}},
                        "tests": {"type": "array", "items": {"type": "string"}},
                        "sujet": {"type": "string"},
                        "question": {"type": "string"},
                        "agent": {"type": "string"},
                        "apply": {"type": "boolean"},
                        "allow_critical": {"type": "boolean"},
                        "task_id": {"type": "string"},
                        "attempt": {"type": "integer"},
                        "sandbox": {
                            "type": "string",
                            "enum": ["local", "docker", "ps_clm", "windows", "wasm", "console", "gvisor"],
                            "description": "TYPE de bac (defaut local), hors enum REFUSEE (fail-closed). Egress: network",
                        },
                        "network": {
                            "type": "boolean",
                            "description": "SEUL levier d'egress : absent/false LaForgeSbxOffline, true LaForgeSbxOnline ; prive: trusted_script",
                        },
                        "container": {"type": "string"},
                        "timeout": {"type": "integer"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "md",
                "description": "Markdown read-only: action=route|lazy|index|extract|outline|read. query (route/lazy) ou path .md (extract/outline/read). Quand la reponse est dans la doc .md du depot.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["route", "lazy", "index", "extract", "outline", "read"]},
                        "query": {"type": "string"},
                        "path": {"type": "string", "description": "relatif ROOT"},
                        "explanation": {"type": "string"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "read",
                "description": (
                    "Quand on sait quel fichier ou journal lire. file : fichier entier, ou fenetre offset (ligne, 1-indexe) "
                    "+ limit. tail_logs : `lines` dernieres lignes de `path` ou du .log d'organe, filtre `pattern`. "
                    "archived : sortie mise de cote (id=ccr_...). Fonction -> read_function_body."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["file", "tail_logs", "archived"]},
                        "path": {"type": "string", "description": "Fichier ; pour tail_logs, le .log vise."},
                        "pattern": {"type": "string",
                                    "description": "tail_logs seulement : resout le journal et filtre les lignes."},
                        "lines": {"type": "integer",
                                  "description": "tail_logs seulement : dernieres lignes (defaut 100). Ignore par action=file."},
                        "id": {"type": "string", "description": "CCR blob id (action=archived) — récupère une sortie stashée par le guard"},
                        "si_etag": {"type": "string", "description": "ETag reçu (If-None-Match) : INCHANGE si identique"},
                        "depuis_etag": {"type": "string", "description": "ETag de base : rend le diff"},
                        "offset": {"type": "integer", "description": "file : premiere ligne (1-indexee)"},
                        "limit": {"type": "integer", "description": "file : nombre de lignes"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "write",
                "description": "Ecrit un fichier entier (RING_0), quand le remplacer suffit ; code : governed_edit.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                    "required": ["path", "content"],
                },
            },
            {
                "name": "governed_edit",
                "description": "Ecriture GOUVERNEE dans le depot (AST .py, scan de secrets, tree_lock). path + blocks (<<<<<<< SEARCH / ======= / >>>>>>> REPLACE, a preferer) ou content complet. RING_0.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin relatif au repo"},
                        "content": {"type": "string", "description": "Contenu complet (mode write)"},
                        "blocks": {"type": "string", "description": "Blocs SEARCH/REPLACE (mode edition chirurgicale)"},
                        "allow_critical": {"type": "boolean", "description": "Derogation owner pour un CRITICAL_FILE. Reservee au ring <= 1, tracee. Sans elle l autorisation owner n a aucun canal : la variable d env est celle du process hub."},
                    },
                    "required": ["path"],
                },
            },
            {
                "name": "query",
                "description": "SQL (sql=...) OU schema SQLite read-only (action=schema[, table, db]), quand la reponse est en base.",
                "inputSchema": {"type": "object", "properties": {"sql": {"type": "string"}, "action": {"type": "string", "enum": ["schema"]}, "table": {"type": "string"}, "db": {"type": "string"}}},
            },
            {
                "name": "web_search",
                "description": "Recherche web SearXNG, quand l'info manque localement.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}},
                    "required": ["query"],
                },
            },
            {
                "name": "absorb_rfc_knowledge",
                "description": "Cherche une RFC dans le miroir local, la découpe et l'ingère dans le RAG. À utiliser OBLIGATOIREMENT en cas de doute sur une spécification protocolaire ou réseau.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "concept_query": {
                            "type": "string",
                            "description": "Le concept technique exact (ex: 'OAuth 2.0 Threat Model', 'IPv4 MTU')."
                        }
                    },
                    "required": ["concept_query"]
                }
            },
            {
                "name": "query_documentation",
                "description": "Doc officielle hors-ligne (Python_3, Docker, ONNX), quand la syntaxe exacte d'une fonction ou API est incertaine.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "docset_name": {
                            "type": "string",
                            "description": "La technologie ciblée (ex: 'Python_3', 'Docker', 'ONNX')."
                        },
                        "search_query": {
                            "type": "string",
                            "description": "Le nom exact de la fonction, classe ou commande (ex: 'subprocess.run', 'docker run')."
                        }
                    },
                    "required": ["docset_name", "search_query"]
                }
            },
            {
                "name": "search_local_file",
                "description": "Recherche regex dans un fichier local (10 premiers matchs + contexte), quand il est trop lourd pour read.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin du fichier (ex: 'logs/mcp.log')"},
                        "pattern": {"type": "string", "description": "Regex de recherche (ex: 'ERROR.*OAuth')"},
                        "context_lines": {"type": "integer", "description": "Nombre de lignes autour du match", "default": 2}
                    },
                    "required": ["path", "pattern"]
                }
            },
            {
                "name": "query_local_json",
                "description": "Filtre un JSON/JSONL local par cle, quand seules quelques entrees comptent.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin du fichier JSON/JSONL"},
                        "key_filter": {"type": "string", "description": "Clé ou chemin simple à extraire (ex: 'system.cpu')"},
                        "last_n": {"type": "integer", "description": "Pour les JSONL, ne lire que les N dernières lignes", "default": 10}
                    },
                    "required": ["path", "key_filter"]
                }
            },
            {
                "name": "delegate_to_local_scout",
                "description": "Resume un fichier par SLM local (10 000 derniers car.), quand il est trop lourd a lire.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Fichier à analyser"},
                        "prompt": {"type": "string", "description": "Question ou consigne de synthèse pour le Scout local"}
                    },
                    "required": ["path", "prompt"]
                }
            },
            {
                "name": "research_agent",
                "description": "Recherche web multi-tours (SearXNG+LLM -> RAG), quand il faut synthetiser des sources.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "objective": {"type": "string"},
                        "max_rounds": {"type": "integer"},
                        "max_urls": {"type": "integer"},
                        "domain": {"type": "string"},
                        "provider": {"type": "string"},
                    },
                    "required": ["objective"],
                },
            },
            {
                "name": "oracle_python_repl",
                "description": (
                    "Exécution Python déterministe (sandbox offline, non-admin, sans réseau, timeout court) : "
                    "en cas de doute sur une fonction, une regex ou un format, tester ici plutôt que supposer. "
                    "Rend stdout ou stderr."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string",
                                 "description": "Snippet Python AUTONOME (imports + print()) testant ton hypothèse."},
                        "timeout": {"type": "integer", "description": "secondes (défaut 10, max 60)"},
                    },
                    "required": ["code"],
                },
            },
            {
                "name": "forge_trigger_audit",
                "description": (
                    "Avant de livrer un changement : revue LOCALE (0 API) en lecture seule sous 4 prismes (securite, "
                    "correction, architecture, style), findings ancres sur symboles AST. target_files, lenses. Rapport Markdown."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "target_files": {"type": "array", "items": {"type": "string"},
                                         "description": "fichiers à auditer"},
                        "lenses": {"type": "array",
                                   "items": {"type": "string",
                                             "enum": ["security", "correctness", "architecture", "style"]}},
                        "root": {"type": "string", "description": "racine projet (défaut: repo)"},
                    },
                    "required": ["target_files"],
                },
            },
            {
                "name": "forge_spawn_swarm",
                "description": (
                    "Quand une refacto ou des tests touchent beaucoup de fichiers : essaim LOCAL Map-Reduce (0 API). tasks=[{task_id, targets, prompt, "
                    "deps, op}] ; DAG valide (collision/cycle), parallele borne, commit tout-ou-rien. Vue : /forge/swarm."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "tasks": {
                            "type": "array",
                            "description": "Sous-tâches du DAG (indépendantes ou liées par deps)",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "task_id": {"type": "string"},
                                    "targets": {"type": "array", "items": {"type": "string"},
                                                "description": "fichiers ÉDITABLES (alias context_files)"},
                                    "prompt": {"type": "string"},
                                    "deps": {"type": "array", "items": {"type": "string"}},
                                    "op": {"type": "string",
                                           "enum": ["edit_sr", "create", "delete", "rename", "noop"]},
                                },
                                "required": ["task_id", "prompt"],
                            },
                        },
                        "root": {"type": "string", "description": "racine projet (défaut: repo)"},
                        "dry_run": {"type": "boolean"},
                    },
                    "required": ["tasks"],
                },
            },
            # 31/10 (audit des schemas, phase 3, choix owner) : route_dt absorbe -> route_task mode=dt. L'ancien nom
            # reste APPELABLE (handle_route_dt, ring 2 inchange) ; il n'est plus liste.
            {
                "name": "route_task",
                "description": "Quand une tache peut aller a un provider LLM gratuit (ollama/gemini/groq), l'y route ; mode=dt : predit "
                               "seulement le provider optimal (arbre de decision, prompt = payload.prompt, ring<=2).",
                "inputSchema": {
                    "type": "object",
                    "properties": {"task_type": {"type": "string"}, "payload": {"type": "object"},
                                   "mode": {"type": "string", "enum": ["route", "dt"]}},
                    "required": ["task_type", "payload"],
                },
            },
            {
                "name": "docker_action",
                "description": "Docker GOUVERNE (broker forge_docker_agent). argv sans le mot 'docker' (ex: [\"ps\",\"-a\"]). Default-deny : lecture toujours, cycle de vie des conteneurs Nokido, run sur images en liste blanche. Quand Docker doit agir ; argv [\"up\"] lance le demon.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "argv": {"type": "array", "items": {"type": "string"}},
                        "timeout": {"type": "integer"},
                    },
                    "required": ["argv"],
                },
            },
            {
                "name": "ask",
                "description": "RPC LLM, quand un autre modele doit repondre : provider=claude|gemini|groq|ollama|gemini_cli|claude_agent_sdk|claude_cli|...",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "provider": {"type": "string"},
                        "message": {"type": "string"},
                        "model": {"type": "string", "description": "Modèle à utiliser (optionnel)"},
                        "thread_id": {"type": "string"},
                        "max_tokens": {"type": "integer"},
                        "rag_context": {"type": "boolean"},
                    },
                    "required": ["provider", "message"],
                },
            },
            {
                "name": "hub",
                "description": (
                    # 31/10 (audit des schemas, phase 1) : liste d'actions et `to` retires (deja dans les enums) ;
                    # quota_report n'est plus decrit deux fois.
                    "Etat du hub, quand notifier un agent ou solliciter l'owner. notify : to + message. whoami : identite, "
                    "ring, taches non reclamees. quota_report : % utilise ; quota_model : modele selon quality (apply). "
                    "demander_ordre : ordre=<nom> (restart-hub = hub seul ; commande-deposer texte -> l'owner la lance -> "
                    "commande-faite cible texte ; commandes-en-attente ; pair-approuver|pair-repondre cible), accord owner "
                    "par elicitation ou tray."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": [
                                "get_mode",
                                "set_mode",
                                "poll",
                                "notify",
                                "list_providers",
                                "search_recent",
                                "whoami",
                                "formes",
                                "alertes",
                                "emit_telemetry",
                                "redemarrer_stack",
                                "ordre_bureau",
                                "demander_ordre",
                                "quota_model",
                                "quota_report",
                                "confirmer_owner",
                                "fils",
                                "liberer_ram",
                                "kaggle_writeups",
                                "kaggle_mcp",
                                "signer_preuve_ci",
                            ],
                        },
                        "needed_ram_gb": {"type": "number"},
                        "preuve": {"type": "string", "description": "signer_preuve_ci : chemin de ci_proof.json"},
                        "run_id": {"type": "string", "description": "signer_preuve_ci : run_id du journal des runs"},
                        "mode": {"type": "string"},
                        "message": {"type": "string"},
                        "to": {
                            "type": "string",
                            "enum": ["claude", "gemini", "cline", "daemon", "hub"],
                        },
                        "topic": {"type": "string"},
                        "limit": {"type": "integer"},
                        "flash": {"type": "number"},
                        "flash_lite": {"type": "number"},
                        "pro": {"type": "number"},
                        "preview_pro": {"type": "number"},
                        "quality": {"type": "string"},
                        "apply": {"type": "boolean"},
                        "ordre": {"type": "string"},
                        "cible": {"type": "string"},
                        "texte": {"type": "string"},
                        "pointeur": {"type": "string"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "task",
                "description": ("Cycle tache, quand un travail doit etre confie, pris ou rendu. Travaux distincts = taches "
                                "distinctes. assign depend_de=[ids] : attend que ses entrees soient done, nait avec leurs "
                                "livrables fusionnes."),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["assign", "claim", "result", "status"]},
                        "task_id": {"type": "string"},
                        "job_id": {"type": "string"},
                        "description": {"type": "string"},
                        "agent": {"type": "string"},
                        "intent": {"type": "string"},
                        "priority": {"type": "integer"},
                        "result": {"type": "string"},
                        "allow_critical": {"type": "boolean", "description": "Derogation CRITICAL_FILE pour cette tache (ring <= 1 seul)."},
                        "depend_de": {"type": "array", "items": {"type": "string"},
                                      "description": "assign : ids des taches dont celle-ci consomme les livrables"},
                        "remplace": {"type": "string",
                                     "description": "assign : id de la tache REMPLACEE (passe a superseded, lien des deux cotes, journal chaine) ; exige motif"},
                        "motif": {"type": "string", "description": "assign : obligatoire avec remplace"},
                        "contrat": {"type": "object",
                                    "description": ("assign, optionnel : contrat de livrable {type: commit|fichier|"
                                                    "tests_verts|aucun, chemins: [...]} ecrit en [LIVRABLE_CONTRAT] "
                                                    "dans la consigne. Absent sur une tache de code : avertissement, "
                                                    "jamais un refus."),
                                    "properties": {"type": {"type": "string",
                                                            "enum": ["commit", "fichier", "tests_verts", "aucun"]},
                                                   "chemins": {"type": "array", "items": {"type": "string"}}}},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "event",
                "description": (
                    "EventBus, quand un fait doit etre diffuse aux abonnes ou relu : action=publish|history. "
                    "Avec channel : bus central du corps (ACK = seq du journal ; history relit apres apres_seq). "
                    "producer, seq, ts, epistemic ne se fournissent jamais : l'identite vient du transport."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["publish", "history"]},
                        "channel": {"type": "string", "enum": ["EVENTS", "STATE", "CONTROL", "TELEMETRY"]},
                        "payload": {"type": "object"},
                        "execution_id": {"type": "string"},
                        "parent_execution_id": {"type": "string"},
                        "target_id": {"type": "string"},
                        "spec_sha": {"type": "string"},
                        "apres_seq": {"type": "integer"},
                        "topic": {"type": "string"},
                        "kind": {"type": "string"},
                        "data": {"type": "object"},
                        "topics": {"type": "array", "items": {"type": "string"}},
                        "limit": {"type": "integer"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "rag",
                "description": (
                    "Memoire RAG, quand la reponse est dans un document deja indexe. search : topic = la question, limit ; "
                    "pour situer du code, preferer introspect. index : consigne le resultat d'une tache (task_id, result). "
                    "Une recherche vide ne prouve pas une absence."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["index", "search"]},
                        "task_id": {"type": "string"},
                        "result": {"type": "string"},
                        "topic": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "auto_test",
                "description": "py_compile d'un fichier, a lancer apres avoir edite un .py.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"filepath": {"type": "string"}},
                    "required": ["filepath"],
                },
            },
            {
                "name": "bundle",
                "description": "Enchaine des appels MCP en un aller-retour (arret a la 1re erreur), quand aucun ne depend d'un autre.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "calls": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {"tool": {"type": "string"}, "args": {"type": "object"}},
                                "required": ["tool"],
                            },
                            "description": "Liste des appels a executer",
                        }
                    },
                    "required": ["calls"],
                },
            },
            {
                "name": "manage_forge_lifecycle",
                "description": (
                    "Cycle de vie des services en liste blanche, par le superviseur :8765. NokidoMCP et NokidoWebHub ne "
                    "s'arretent pas (hub : ordre restart-hub). Quand un organe nomme doit etre demarre, arrete ou sonde."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "organ_name": {"type": "string"},
                        "action": {"type": "string", "enum": ["START", "STOP", "RESTART", "STATUS"]},
                        "priority": {"type": "string", "enum": ["LOW", "NORMAL", "HIGH"]},
                    },
                    "required": ["organ_name", "action"],
                },
            },
            {
                "name": "plan",
                "description": "GOAP : décompose un objectif en étapes JSON-RPC, quand il demande plusieurs outils.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "goal": {"type": "string"},
                        "ring_max": {"type": "integer"},
                        "context": {"type": "object"},
                    },
                    "required": ["goal"],
                },
            },
            {
                "name": "trigger_autonomous_evolution",
                "description": "Intention -> silos, job detache (15 min max), quand elle peut tourner en fond.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "intention": {"type": "string"},
                        "domains": {"type": "array", "items": {"type": "string"}},
                        "max_silos": {"type": "integer"},
                    },
                    "required": ["intention"],
                },
            },
            {
                "name": "biblio",
                "description": "Bibliographie, quand une reference doit etre extraite ou triee : extract|search|list|promote|reject|pin",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["extract", "search", "list", "promote", "reject", "pin", "unpin", "get"],
                        },
                        "text": {"type": "string"},
                        "idea_id": {"type": "string"},
                        "entry_id": {"type": "string"},
                        "reason": {"type": "string"},
                        "status_filter": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "crawl",
                "description": "Page web -> Markdown, quand l'URL est connue ; > 10 000 car. : indexee en RAG.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"url": {"type": "string"}, "timeout": {"type": "integer"}},
                    "required": ["url"],
                },
            },
            {
                "name": "secret",
                "description": "Cle WCM/env en liste blanche (audit), quand une config est a lire. action=get_env_var|get_secret_from_wcm|list_keys",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["get_env_var", "get_secret_from_wcm", "list_keys"]},
                        "key": {"type": "string", "description": "Nom de la cle (whitelist obligatoire)"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "github",
                "description": "Quand il faut lire un depot GitHub distant (sub=info|files|read|commits|branches|prs|search) "
                               "ou y ecrire par le bot signe (action=bot_commit|bot_ref|bot_publier_arbre).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "repo": {"type": "string", "description": "owner/repo ex: az0/linkgopher (requis pour sub REST)"},
                        "sub": {
                            "type": "string",
                            "enum": ["info", "files", "read", "commits", "branches", "prs", "search"],
                        },
                        "path": {"type": "string"},
                        "query": {"type": "string"},
                        "limit": {"type": "integer"},
                        "action": {"type": "string",
                                   "enum": ["bot_commit", "bot_ref", "bot_publier_arbre", "bot_release_notes",
                                            "bot_publier_par_pr"]},
                        "controles_requis": {"type": "array", "items": {"type": "string"},
                                             "description": "bot_publier_par_pr : controles nommes exiges avant fusion"},
                        "merge_method": {"type": "string", "description": "bot_publier_par_pr : merge (seul admis)"},
                        "version": {"type": "string", "description": "bot_release_notes : vX.Y.Z"},
                        "notes": {"type": "string", "description": "bot_release_notes : texte mis en tete"},
                        "role": {"type": "string", "description": "agents|publieur"},
                        "depot": {"type": "string"},
                        "branche": {"type": "string"},
                        "tete_attendue": {"type": "string", "description": "expectedHeadOid"},
                        "ajouts_b64": {"type": "object", "description": "{chemin: base64}"},
                        "suppressions": {"type": "array", "items": {"type": "string"}},
                        "message": {"type": "string"},
                        "ref": {"type": "string", "description": "refs/tags/v1.0.0"},
                        "sha": {"type": "string"},
                        "depot_git": {"type": "string"},
                        "sha_local": {"type": "string"},
                        "github_url": {"type": "string"},
                    },
                },
            },
            {
                "name": "memory",
                "description": "Memoire Nokido, quand un agent demarre :context|rules|adr|search|tasks|providers|status",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": [
                                "context",
                                "rules",
                                "adr",
                                "instructions",
                                "providers",
                                "tasks",
                                "search",
                                "status",
                            ],
                        },
                        "query": {"type": "string"},
                        "tag": {"type": "string"},
                        "status_filter": {"type": "string"},
                        "limit": {"type": "integer"},
                        "domain": {"type": "string"},
                        "agent_id": {"type": "string"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "skill",
                "description": "Skills Nokido (DB+fichier), avant de refaire une procedure deja decrite : action=list|load|search|ingest.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["list", "load", "search", "ingest"]},
                        "name": {"type": "string", "description": "Nom du skill ex: forge-anatomy"},
                        "query": {"type": "string", "description": "Pour action=search"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "cross_platform_fs",
                "description": "Copie un fichier quand il doit passer entre Windows et Docker/WSL.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["copy_to_docker", "copy_from_docker", "copy_to_wsl"]},
                        "src": {"type": "string", "description": "Source path (host path or container:path)"},
                        "dest": {"type": "string", "description": "Destination path (host path or container:path)"},
                        "distro": {"type": "string", "description": "WSL distro name (default Debian)"},
                    },
                    "required": ["action", "src", "dest"],
                },
            },
            {
                "name": "auto_ingest",
                "description": "Ingere le hot-folder data/rag_files/, quand un depot n'y est pas encore indexe.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"action": {"type": "string", "enum": ["scan", "status", "start", "stop"]}},
                    "required": ["action"],
                },
            },
            # 31/10 (phase 3, choix owner) : react_orchestrate absorbe -> orchestrate engine=react (ancien nom appelable).
            {
                "name": "orchestrate",
                "description": "Boucle agentique locale, quand le cloud est inutile :Qwen2.5-Coder:7B (llama-server :8091) orchestre les outils MCP "
                               "jusqu'a finish_reason=stop. engine=react : boucle ReAct (Ollama qwen3:8b, task + max_iter).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "task": {"type": "string"},
                        "tools": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Noms des outils autorisés (vide = tous les outils du ring)",
                        },
                        "max_iter": {"type": "integer"},
                        "model": {"type": "string"},
                        "temperature": {"type": "number"},
                        "engine": {"type": "string", "enum": ["coder", "react"]},
                    },
                    "required": ["task"],
                },
            },
            {
                "name": "loop_orchestrate",
                "description": "Boucle GOAP, quand un pattern recurrent doit etre verifie et corrige.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "pattern": {
                            "type": "string",
                            "description": "Pattern à exécuter (ex: health_check, git_hygiene)",
                        },
                        "max_steps": {"type": "integer", "description": "Nombre max d'étapes"},
                    },
                },
            },
            {
                "name": "read_function_body",
                "description": "Outil chirurgical : extrait le code source exact et les numéros de ligne d'une fonction ou classe dans un fichier. À utiliser après avoir analysé le squelette via read.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Chemin absolu ou relatif au fichier cible (ex: 'django/core/auth.py')",
                        },
                        "function_name": {
                            "type": "string",
                            "description": "Nom exact de la fonction ou classe à extraire (ex: 'validate_token')",
                        },
                        "si_etag": {"type": "string", "description": "ETag reçu (If-None-Match) : INCHANGE si identique"},
                        "depuis_etag": {"type": "string", "description": "ETag de base : rend le diff"},
                    },
                    "required": ["file_path", "function_name"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_file_skeleton",
                "description": "Squelette AST d'un fichier Python : imports + signatures de classes/fonctions, corps remplacés par '...'. À utiliser avant de lire un gros .py en entier. Enchaîner avec read_function_body pour zoomer sur une fonction.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Chemin du fichier .py (absolu ou relatif au repo)",
                        },
                        "si_etag": {"type": "string", "description": "ETag reçu (If-None-Match) : INCHANGE si identique"},
                        "depuis_etag": {"type": "string", "description": "ETag de base : rend le diff"},
                    },
                    "required": ["file_path"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "get_function_dependencies",
                "description": "Call-graph fonction-level JIT : callees (fonctions appelées DANS la cible) + callers (fonctions qui l'appellent, grep ripgrep → parse AST ciblé). Mesure l'impact AVANT de modifier une fonction. file_path requis pour calculer les callees.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "function_name": {
                            "type": "string",
                            "description": "Nom exact de la fonction cible",
                        },
                        "file_path": {
                            "type": "string",
                            "description": "Fichier de la fonction (pour les callees). Optionnel.",
                        },
                    },
                    "required": ["function_name"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "introspect",
                "description": (
                    "A appeler AVANT grep, lecture ou ecriture sur un domaine inconnu : question en langage naturel "
                    "-> symboles reels, definitions, attribution (RESOLU/AMBIGU/ILLISIBLE), enquetes deja menees, "
                    "et ce qui n'a pas ete consulte. 5 symboles max."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "La question, en langage naturel.",
                        },
                        "budget_tokens": {
                            "type": "integer",
                            "description": "Plafond de la reponse (defaut 2000).",
                        },
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "conseiller",
                "description": (
                    "Quand tu es BLOQUE en pleine tache (erreurs qui reviennent, approche qui ne converge pas) ou avant "
                    "de declarer fini : un conseiller plus fort lit ta question, ta consigne et tes derniers appels et rend "
                    "un avis court. 3 appels max par tache."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string", "description": "Ce qui bloque, en une phrase."},
                        "task_id": {"type": "string", "description": "Id de ta tache (plafond compte par tache)."},
                        "consigne": {"type": "string",
                                     "description": "Pointeur consigne:<nom>.md@<sha12> de ta tache, si tu l'as."},
                        "roles": {"type": "array", "items": {"type": "string"}, "maxItems": 6,
                                  "description": "Prismes metier du corps (forge_audit_personas.LENSES) : un avis par "
                                                 "role, sur des fournisseurs distincts. Inconnu = refuse et dit."},
                    },
                    "required": ["question"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "blackboard_read_zone",
                "description": "Lit UNE zone du tableau noir, quand on cherche un fait partage ;key/key_prefix ciblent un fait, limit (defaut 200). Zones : mission, architecture_rules, discovered_facts, active_bugs, scratch, roadmap, tree_locks (cle = agent, fait = fichiers reclames).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "zone_name": {
                            "type": "string",
                            "description": "Nom de la zone (ex: 'active_bugs', 'discovered_facts')",
                        },
                        "filter": {
                            "type": "object",
                            "description": "Optionnel: {category, min_trust}",
                        },
                        "key": {"type": "string"},
                        "key_prefix": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["zone_name"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "blackboard_propose_fact",
                "description": "Propose un fait atomique, quand une decouverte sert aux autres (ecriture serialisee par le hub ; cle = idempotent). ACL : mission/architecture_rules ring<=1, discovered_facts/active_bugs ring<=2.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "zone_name": {"type": "string"},
                        "fact": {"type": "string"},
                        "category": {"type": "string"},
                        "trust": {"type": "number", "description": "Confiance [0.0-1.0], défaut 0.5"},
                        "key": {"type": "string"},
                    },
                    "required": ["zone_name", "fact"],
                    "additionalProperties": False,
                },
            },
            {
                "name": "forge_stats",
                "description": "Observabilité runtime : cache de plans GOAP (hit-rate), sentinelle lag event-loop (events/max_lag/log), ressources (ram/cpu/gpu). Lecture seule, quand le hub semble lent ou la RAM tendue.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            },
            {
                "name": "graph_edge_score",
                "description": "Score [0-1] d'un edge du graphe de code, quand on juge la force d'un lien.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "src": {"type": "string", "description": "Module source (chemin ou nom)"},
                        "dst": {"type": "string", "description": "Module destination"},
                        "edge_type": {
                            "type": "string",
                            "enum": ["import", "call", "inherit", "embed_sim"],
                            "description": "Type de relation",
                        },
                        "metadata": {"type": "object", "description": "Optionnel: sim (float), deprecated (bool)"},
                    },
                    "required": ["src", "dst"],
                },
            },
            {
                "name": "graph_cve_propagate",
                "description": "Quand une CVE touche un module : BFS des modules exposes depuis entry_module.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "cve_id": {"type": "string", "description": "Identifiant CVE (ex: CVE-2025-1234)"},
                        "entry_module": {"type": "string", "description": "Module d'entrée (point d'injection)"},
                        "max_depth": {"type": "integer", "description": "Profondeur BFS max (défaut 3)"},
                    },
                    "required": ["cve_id", "entry_module"],
                },
            },
            {
                "name": "graph_ppr",
                "description": "Modules les plus relies a un seed (PageRank), avant de modifier ce module.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "seed": {"type": "string", "description": "Module de départ (seed PPR)"},
                        "alpha": {"type": "number", "description": "Facteur de téléportation (défaut 0.85)"},
                        "depth": {"type": "integer", "description": "Profondeur de construction du graphe (défaut 3)"},
                    },
                    "required": ["seed"],
                },
            },
        ]

    # -- HANDLERS : File System & DB --

    async def handle_netcfg(self, args: dict, agent: str, ring: int) -> str:
        """Tool unifie netcfg — verb-dispatcher proxy vers netcfg-agent-mcp :8767.

        Remplace les 12 tools netcfg_* par un seul tool (action=...). Passe par
        le dispatch normal -> ring check + access_switches + event bus, ce que
        les anciens netcfg_* contournaient.
        """
        action = str(args.get("action", "")).strip()
        if action not in self._NETCFG_ACTIONS:
            return f"ERR: action netcfg invalide '{action}'. Valides: {', '.join(sorted(self._NETCFG_ACTIONS))}"
        # open_terminal = acces shell SSH -> ring<=1 (CLINE/BRIDGE), pas ring 3
        if action == "open_terminal" and ring > 1:
            return f"SECURITY: netcfg action=open_terminal reserve ring<=1 (agent ring {ring})"
        sub_args = {k: v for k, v in args.items() if k != "action"}
        return await self._handle_netcfg_proxy(f"netcfg_{action}", sub_args, agent, ring)

    async def _handle_netcfg_proxy(self, name: str, args: dict, agent: str, ring: int) -> str:
        """Proxy HTTP vers netcfg-agent-mcp sur le port 8767."""
        url = "http://127.0.0.1:8767/mcp"
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        try:
            headers = {"Content-Type": "application/json"}
            # NETCFG_MCP_TOKEN = bearer token direct :8767 (depuis ~/.netcfg-agent-mcp/token)
            # FORGE_TOKEN_NETCFG = token identité hub (différent — ne pas utiliser ici)
            # Coffre d'abord (derogation owner du 16/10 ; mesure sous SYSTEM : une seule valeur, coffre machine) ;
            # get_secret replie lui-meme sur l'env, et un coffre illisible replie sur l'env en le DISANT.
            try:
                from nokido_agent.app.forge_secrets import get_secret

                token = get_secret("NETCFG_MCP_TOKEN") or ""
            except Exception as _e_nc:  # noqa: BLE001
                import logging as _lg

                _lg.getLogger(__name__).warning("coffre illisible pour NETCFG_MCP_TOKEN (%s) -> repli env",
                                                type(_e_nc).__name__)
                token = os.environ.get("NETCFG_MCP_TOKEN", "")
            if not token:
                _tf = Path.home() / ".netcfg-agent-mcp" / "token"
                try:
                    token = _tf.read_text().strip()
                except Exception as e:
                    import logging as _lg

                    _lg.getLogger("Nokido.Registry").debug(
                        "[netcfg] jeton fichier illisible (%s) — repli sur Nokido.env",
                        type(e).__name__)
            if not token:
                # Coffre, plus jamais Nokido.env (derogation owner 6, 18/12 ; nom absent de .env et du coffre, mesure owner).
                try:
                    from nokido_agent.app.forge_secrets import get_secret

                    token = get_secret("NETCFG_MCP_TOKEN") or ""
                except Exception as e:
                    logger.debug("[netcfg_proxy] lecture token via coffre impossible (%s) | consequence: requete proxy netcfg envoyee sans authentification bearer", type(e).__name__, exc_info=True)
            if token:
                headers["Authorization"] = f"Bearer {token}"

            req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)

            # DEPORT — mesure 2026-09-21. `urlopen` est SYNCHRONE et cette
            # methode est `async def` : l'appel s'executait DANS la boucle
            # d'evenements, qu'il immobilisait jusqu'a 10 s. Le serveur entier
            # attendait, pas seulement l'appelant de `netcfg`.
            #
            # Portee plus faible que le cas `ui_generate` traite le meme jour :
            # la cible est netcfg (:8767), un AUTRE service. Il n'y a donc pas
            # de deadlock -- la boucle n'a pas besoin d'etre libre pour que la
            # reponse arrive -- seulement un gel. La distinction se mesure :
            # un appel a SOI-MEME ne peut pas aboutir depuis la boucle, un
            # appel a un tiers finit par revenir.
            #
            # Le cout demeure ; il cesse d'etre PARTAGE.
            def _appel_synchrone():
                with urllib.request.urlopen(req, timeout=10) as response:
                    return json.loads(response.read().decode())

            res_data = await asyncio.get_running_loop().run_in_executor(
                None, _appel_synchrone)
            if "result" in res_data and "content" in res_data["result"]:
                return res_data["result"]["content"][0].get("text", str(res_data["result"]))
            return str(res_data)
        except Exception as e:
            return f"ERR: netcfg-agent-mcp proxy error: {e}"

    async def _handle_trigger_audit(self, name: str, args: dict, agent: str, ring: int) -> str:
        """Verbe MCP ForgeAudit — Ultra-Review locale read-only. ring<=2."""
        if ring > 2:
            return "SECURITY: forge_trigger_audit réservé ring<=2"
        files = args.get("target_files") or []
        if not isinstance(files, list) or not files:
            return "ERR: forge_trigger_audit: 'target_files' (liste non vide) requis"

        import sys as _s
        from pathlib import Path as _P

        _app = str(_P(__file__).resolve().parent)
        if _app not in _s.path:
            _s.path.insert(0, _app)
        from nokido_agent.app.forge_audit import run_forge_audit

        root = args.get("root") or str(getattr(self, "root", "."))

        def _emit(kind, data):  # events live -> bus topic=audit
            try:
                from nokido_agent.app.forge_swarm_bus import publish

                publish(kind, data, topic="audit")
            except Exception as e:  # noqa: BLE001
                import logging as _lg

                # Chemin CHAUD : deduplication par compteur porte par la fonction,
                # sinon le remede noierait le journal qu'il repare.
                _n = getattr(_emit, "_pertes", 0) + 1
                _emit._pertes = _n
                if _n == 1 or _n % 200 == 0:
                    _lg.getLogger("Nokido.Registry").warning(
                        "[bus] evenement d'AUDIT non publie (%s: %s) — %d perdu(s) | "
                        "consequence: la piste d'audit a des trous et ne peut pas "
                        "servir de preuve", type(e).__name__, str(e)[:80], _n)

        try:
            rep = await run_forge_audit(files, root, lenses=args.get("lenses"), emit=_emit)
        except Exception as e:  # noqa: BLE001
            return f"ERR: forge_trigger_audit: {type(e).__name__}: {e}"
        return rep.get("report_md", "") + (
            f"\n<!-- kept={len(rep.get('kept', []))} dropped={rep.get('dropped', 0)} -->"
        )

    async def _handle_spawn_swarm(self, name: str, args: dict, agent: str, ring: int) -> str:
        """Verbe MCP ForgeSwarm — branche run_forge_swarm (validator+workers+overlay) +
        pool inférence local + bus events live. ring<=2 (édition de code)."""
        if ring > 2:
            return "SECURITY: forge_spawn_swarm réservé ring<=2 (édition de code)"
        tasks = args.get("tasks") or []
        if not isinstance(tasks, list) or not tasks:
            return "ERR: forge_spawn_swarm: 'tasks' (liste non vide) requis"

        import json as _j
        import sys as _s
        from pathlib import Path as _P

        _app = str(_P(__file__).resolve().parent)
        if _app not in _s.path:
            _s.path.insert(0, _app)
        from nokido_agent.app.forge_local_inference_pool import LocalInferencePool
        from nokido_agent.app.forge_swarm_orchestrator import run_forge_swarm

        root = args.get("root") or str(getattr(self, "root", "."))

        # 7/11 (job_36d79edd) : un delegue confine a ecrit dans l'ARBRE PRINCIPAL en omettant `root`. Meme resolveur que
        # governed_edit, pas de garde parallele : l'IDENTITE decide, avec ou sans en-tete LaForge-Tache.
        # PARTAGE (owner, inconnu) : inchange. WORKTREE (executeur) : `root` absent = ce worktree, hors de lui = refus.
        # REFUS, ou resolution impossible : refus, jamais la racine.
        _tache_liee = str(args.get("_tache", "") or "").strip()
        try:
            from nokido_agent.tools.forge_worktree import cible_ecriture as _cible_ecriture

            _cible = _cible_ecriture(agent, args.get("_provenance", ""),
                                     self.root.parent / "nokido_worktrees", tache=_tache_liee)
        except Exception as _e_wt:  # noqa: BLE001 - fail-closed : jamais la racine
            _cible = {"cible": "REFUS", "racine": None,
                      "raison": "resolution du worktree impossible (%s)" % type(_e_wt).__name__}
        if _cible["cible"] == "REFUS":
            return ("GOVERNED EDIT BLOCKED (REFUS worktree_introuvable): forge_spawn_swarm de %s : %s"
                    % (agent, _cible.get("raison") or "worktree non resolu"))
        if _cible["cible"] == "WORKTREE":
            _wt = _P(_cible["racine"]).resolve()
            if args.get("root"):
                try:
                    _P(root).resolve().relative_to(_wt)
                except ValueError:
                    return ("SECURITY: forge_spawn_swarm root hors worktree de %s refuse: %s (worktree: %s)"
                            % (agent, root, _wt))
            else:
                root = str(_cible["racine"])

        def _emit(kind, data):  # events live -> bus topic=swarm -> /forge/swarm
            try:
                from nokido_agent.app.forge_swarm_bus import publish

                publish(kind, data, topic="swarm")
            except Exception as e:  # noqa: BLE001
                import logging as _lg

                _n = getattr(_emit, "_pertes", 0) + 1
                _emit._pertes = _n
                if _n == 1 or _n % 200 == 0:
                    _lg.getLogger("Nokido.Registry").warning(
                        "[bus] evenement SWARM non publie (%s: %s) — %d perdu(s) | "
                        "consequence: /forge/swarm affiche un essaim plus calme qu'il "
                        "ne l'est", type(e).__name__, str(e)[:80], _n)

        pool = LocalInferencePool()  # llama-server slots préféré, ollama fallback
        try:
            res = await run_forge_swarm(
                tasks, root, pool.make_infer_fn(),
                import_graph=None,  # règle 4 (repo_map) : câblage ultérieur
                emit=_emit, dry_run=bool(args.get("dry_run", False)),
            )
        except Exception as e:  # noqa: BLE001
            return f"ERR: forge_spawn_swarm: {type(e).__name__}: {e}"
        return _j.dumps(res, ensure_ascii=False, default=str)[:4000]




    async def _handle_docker_proxy(self, name: str, args: dict, agent: str, ring: int) -> str:
        """
        Proxy stdio vers `docker mcp gateway run` (lazy-spawn singleton).
        Le prefix `docker_` est strippe avant l appel natif au gateway.
        """
        try:
            from nokido_agent.app.forge_docker_supervisor import get_supervisor, DockerSupervisorError
        except Exception as e:
            return f"ERR: docker supervisor import: {e}"

        sup = get_supervisor()
        native_name = name[len("docker_") :] if name.startswith("docker_") else name
        try:
            res = await sup.call_tool(native_name, args or {}, timeout=15)
            # Gateway prouve vivant : rafraichir le catalogue s'il n'est pas frais (tools/list le lit en cache).
            try:
                from nokido_agent.app.forge_docker_supervisor import catalogue_en_cache
                if catalogue_en_cache().get("etat") != "FRAIS":
                    await sup.list_tools(force=True)
            except Exception as e:
                logger.debug("[docker] catalogue non rafraichi : %s", e)
            return res
        except DockerSupervisorError as e:
            return f"ERR: docker gateway: {e}"
        except Exception as e:
            return f"ERR: docker proxy unexpected: {type(e).__name__}: {e}"

    async def list_docker_tools(self, force: bool = False) -> List[Dict[str, Any]]:
        """
        Liste dynamique des tools Docker MCP (namespace docker_*).
        Cache au niveau supervisor. Tolerant : retourne [] si gateway down.
        """
        try:
            from nokido_agent.app.forge_docker_supervisor import get_supervisor
        except Exception:
            return []
        sup = get_supervisor()
        try:
            tools = await sup.list_tools(force=force)
        except Exception as e:
            logger.debug(f"list_docker_tools: gateway unavailable: {e}")
            return []
        out: List[Dict[str, Any]] = []
        for t in tools:
            try:
                native = t.get("name", "")
                if not native:
                    continue
                out.append(
                    {
                        "name": f"docker_{native}",
                        "description": t.get("description", f"Docker MCP gateway tool: {native}"),
                        "inputSchema": t.get("inputSchema", {"type": "object", "properties": {}}),
                    }
                )
            except Exception as e:
                logger.debug("[docker_tools] parsing definition outil docker impossible (%s) | consequence: outil docker ignore de la liste exposee", type(e).__name__, exc_info=True)
                continue
        return out

    async def handle_agy_run(self, args: dict, agent: str, ring: int) -> dict:
        """Handle executing an agy command safely."""
        command = args.get("command", "")
        timeout = args.get("timeout")

        # 1. Enforce command length <= 500
        if len(command) > 500:
            return {"success": False, "error": "Command too long (invalid)"}

        # 2. Command injection check using regex [;&|`$<>\(\)\*!\[\]\{\}\n\r\^\%]
        import re
        injection_pattern = re.compile(r"[;&|`$<>\(\)\*!\[\]\{\}\n\r\^\%]")
        if injection_pattern.search(command):
            return {"success": False, "error": "Command rejected: forbidden characters (injection/invalid)"}

        # 3. Subprocess command parsing via shlex.split
        import shlex
        import subprocess
        import shutil

        try:
            cmd_args = shlex.split(command)
        except Exception as e:
            return {"success": False, "error": f"Failed to parse command: {str(e)} (invalid)"}

        # Resolve the absolute path of the agy CLI binary
        # `which` cherche dans le PATH du PROCESS HUB (compte de service) : le
        # PATH utilisateur de l'owner n'y est pas, donc `agy` est introuvable et
        # l'appel meurt en WinError 2 — ce qui se lit « AGY n'est pas installe ».
        # Mesure 2026-08-28 : le binaire EXISTE et est lisible. Ordre explicite :
        # override, PATH, emplacements connus, puis le nom nu en dernier recours.
        _agy_connus = [
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "agy", "bin", "agy.exe"),
            r"%USERPROFILE%\AppData\Local\agy\bin\agy.exe",
        ]
        agy_bin = (
            os.environ.get("LAFORGE_AGY_BIN")
            or shutil.which("agy")
            or next((p for p in _agy_connus if p and os.path.exists(p)), None)
            or "agy"
        )

        # Strip redundant agy token
        if cmd_args and cmd_args[0] == "agy":
            cmd_args = cmd_args[1:]

        full_cmd = [agy_bin] + cmd_args

        # Default timeout of 60 seconds
        if timeout is None:
            timeout = 60

        # 4. Execution with shell=False
        try:
            kwargs = {
                "capture_output": True,
                "text": True,
                "shell": False,
                "timeout": timeout,
            }

            proc = await asyncio.to_thread(lambda: subprocess.run(full_cmd, **kwargs))

            if proc.returncode == 0:
                return {
                    "success": True,
                    "exit_code": proc.returncode,
                    "stdout": proc.stdout,
                    "stderr": proc.stderr
                }
            else:
                return {
                    "success": False,
                    "exit_code": proc.returncode,
                    "stdout": proc.stdout,
                    "stderr": proc.stderr
                }

        except subprocess.TimeoutExpired as e:
            return {
                "success": False,
                "exit_code": -1,
                "stderr": f"Command timed out: {str(e)}",
                "error": f"Timeout expired: {str(e)}"
            }
        except Exception as e:
            return {
                "success": False,
                "exit_code": -1,
                "stderr": str(e),
                "error": f"Execution failed: {str(e)}"
            }

    async def handle_acp(self, args: dict, agent: str, ring: int) -> dict:
        """Depose un job ACP signe (jamais d'attente) ou relit son etat. Aucune cle lue ici."""
        op = args.get("op")
        if op not in ("ouvrir", "envoyer", "fermer", "lister", "resultat"):
            return {"ok": False, "raison": "op inconnue"}
        from nokido_agent.tools import forge_acp_hub as H  # convention du registre (cf. forge_recon_breaker)
        if op == "resultat":
            return H.resultat(args.get("job_id"))
        cli = args.get("agent")
        if cli is not None and cli not in ("claude", "codex", "opencode", "agy"):
            return {"ok": False, "raison": "agent hors enum"}
        params = {k: args[k] for k in ("agent", "sid", "prompt", "mode", "profil") if args.get(k) is not None}
        # 29/10 (audit AGY ACP (a), derogation owner) : l'APPELANT authentifie entre dans le job signe ; le worker
        # en fait le proprietaire de la session (envoyer/fermer/lister d'un autre refuses). `agent` dans args est le
        # CLI vise, jamais l'appelant. NR tests/nr/test_acp_session_proprietaire_nr.py.
        params["appelant"] = agent
        try:
            from nokido_agent.app.forge_semantic_firewall import redact_str_for_log
            logging.getLogger("Nokido.Registry").info(
                "[acp] op=%s agent=%s prompt=%s", op, cli, redact_str_for_log(str(params.get("prompt", "")))[:200])
        except Exception:  # noqa: BLE001 - pas de caviardeur : on ne journalise pas le prompt
            logging.getLogger("Nokido.Registry").info("[acp] op=%s agent=%s (prompt non journalise)", op, cli)
        try:
            jid = H.deposer(op, **params)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "raison": f"depot impossible : {type(e).__name__}: {e}"[:300]}
        return {"ok": True, "job_id": jid, "etat": "REQUESTED"}

    async def handle_agy_config(self, args: dict, agent: str, ring: int, _fichier: "Path | None" = None) -> dict:
        """Lit/ecrit une cle du settings.json d'AGY dans CHAQUE profil AGY reel (owner + delegue).

        16/11 (mesure) : le fichier etait Path.home() = profil du COMPTE DU HUB, qu'aucun AGY ne lit ; la decision
        owner useG1Credits=false y etait ecrite sans effet. Les profils viennent de `_profils_agy()` cote serveur ;
        `_fichier` est un parametre PYTHON interne, jamais un argument MCP : aucun appelant ne choisit le fichier."""
        action = args.get("action")
        key = args.get("key")
        value = args.get("value")

        if not action or not key:
            return {"success": False, "error": "Missing 'action' or 'key' arguments."}

        import os
        import json
        import tempfile

        if _fichier is None:
            par = {}
            for f in _profils_agy():
                par[str(f)] = await self.handle_agy_config(args, agent, ring, _fichier=f)
            if not par:
                return {"success": False, "error": "aucun profil AGY resolu (LAFORGE_OWNER_HOME / LAFORGE_AGY_HOME)"}
            premier = next(iter(par.values()))
            return {"success": all(r.get("success") for r in par.values()), "key": key,
                    "value": premier.get("value"),
                    "par_profil": {k: (r.get("value") if r.get("success") else "ERREUR: %s" % r.get("error"))
                                   for k, r in par.items()}}

        settings_file = Path(_fichier)
        settings_dir = settings_file.parent

        # Symbolic link check
        if settings_file.exists():
            if settings_file.is_symlink() or any(p.is_symlink() for p in settings_file.parents):
                return {"success": False, "error": "Symbolic link detected (not allowed)"}

        if action == "read":
            if not settings_file.exists():
                return {"success": True, "key": key, "value": None}

            try:
                with open(settings_file, "r", encoding="utf-8") as f:
                    # TOCTOU: check size on open file descriptor
                    size = os.fstat(f.fileno()).st_size
                    if size > 1024 * 1024:
                        return {"success": False, "error": "settings.json size exceeds 1MB limit"}
                    config_data = json.load(f)
            except Exception as e:
                return {"success": False, "error": f"Failed to parse settings.json: {str(e)}"}

            if not isinstance(config_data, dict):
                return {"success": False, "error": "settings.json content is not a dictionary"}

            val = config_data.get(key)
            return {"success": True, "key": key, "value": val}

        elif action == "write":
            SETTINGS_SCHEMA = {
                "allowNonWorkspaceAccess": bool,
                "altScreenMode": str,
                "artifactReviewPolicy": str,
                "colorScheme": str,
                "editor": str,
                "enableTelemetry": bool,
                "enableTerminalSandbox": bool,
                "gcp": dict,
                "historySize": int,
                "model": str,
                "notifications": bool,
                "permissions": dict,
                "runningLightSpeed": str,
                "showFeedbackSurvey": bool,
                "showTips": bool,
                "statusLine": dict,
                "title": dict,
                "toolPermission": str,
                "trustedWorkspaces": list,
                "useG1Credits": bool,
                "verbosity": str,
            }

            expected_type = SETTINGS_SCHEMA.get(key)
            if expected_type is None:
                return {"success": False, "error": f"Unknown key '{key}'"}

            # Type checking
            if expected_type is bool:
                if not isinstance(value, bool):
                    return {"success": False, "error": f"Invalid type for key '{key}'. Expected bool."}
            elif isinstance(value, bool):
                return {"success": False, "error": f"Invalid type for key '{key}'. Expected {expected_type.__name__}."}
            elif not isinstance(value, expected_type):
                return {"success": False, "error": f"Invalid type for key '{key}'. Expected {expected_type.__name__}."}

            if key == "trustedWorkspaces":
                if not all(isinstance(x, str) for x in value):
                    return {"success": False, "error": "trustedWorkspaces must be a list of strings."}

            # Read existing config
            config_data = {}
            if settings_file.exists():
                try:
                    with open(settings_file, "r", encoding="utf-8") as f:
                        # TOCTOU: check size on open file descriptor
                        size = os.fstat(f.fileno()).st_size
                        if size > 1024 * 1024:
                            return {"success": False, "error": "settings.json size exceeds 1MB limit"}
                        config_data = json.load(f)
                except Exception as e:
                    return {"success": False, "error": f"Failed to parse settings.json: {str(e)}"}

                if not isinstance(config_data, dict):
                    return {"success": False, "error": "settings.json content is not a dictionary"}

            config_data[key] = value

            # Size check of new config
            try:
                json_str = json.dumps(config_data)
                if len(json_str.encode('utf-8')) > 1024 * 1024:
                    return {"success": False, "error": "New config size would exceed 1MB"}
            except Exception as e:
                return {"success": False, "error": f"Failed to serialize config: {str(e)}"}

            # Atomic write using temp file
            try:
                settings_dir.mkdir(parents=True, exist_ok=True)
                temp_fd, temp_path = tempfile.mkstemp(dir=str(settings_dir), prefix="settings_tmp_")
                with os.fdopen(temp_fd, 'w', encoding='utf-8') as f:
                    f.write(json_str)
                os.replace(temp_path, str(settings_file))
            except Exception as e:
                if os.path.exists(temp_path):
                    try:
                        os.remove(temp_path)
                    except Exception:  # muet-ok : suppression du fichier temporaire best-effort en cas d'erreur d'ecriture
                        pass
                return {"success": False, "error": f"Failed to write settings.json: {str(e)}"}

            return {"success": True, "key": key, "value": value}

        else:
            return {"success": False, "error": f"Invalid action '{action}'"}

    async def handle_agy_add_dir(self, args: dict, agent: str, ring: int) -> dict:
        """Handle adding a directory path to trustedWorkspaces."""
        path = args.get("path", "").strip()

        # 1. Enforce path is non-empty and absolute
        if not path:
            return {"success": False, "error": "Path cannot be empty."}

        from pathlib import Path
        import os
        import json
        import tempfile

        # Enforce input path is absolute using Path(path).is_absolute()
        if not Path(path).is_absolute():
            return {"success": False, "error": f"Path '{path}' is not absolute."}

        # Reject path if it contains traversal tokens `..`
        path_obj = Path(path)
        if ".." in path_obj.parts or "../" in path or "..\\" in path:
            return {"success": False, "error": "Path contains directory traversal sequences."}

        settings_dir = Path.home() / ".gemini" / "antigravity-cli"
        settings_file = settings_dir / "settings.json"

        # Symbolic link check
        if settings_file.exists():
            if settings_file.is_symlink() or any(p.is_symlink() for p in settings_file.parents):
                return {"success": False, "error": "Symbolic link detected (not allowed)"}

        # Read existing config
        config_data = {}
        if settings_file.exists():
            try:
                with open(settings_file, "r", encoding="utf-8") as f:
                    # TOCTOU: check size on open file descriptor
                    size = os.fstat(f.fileno()).st_size
                    if size > 1024 * 1024:
                        return {"success": False, "error": "settings.json size exceeds 1MB limit"}
                    config_data = json.load(f)
            except Exception as e:
                return {"success": False, "error": f"Failed to parse settings.json: {str(e)}"}

            if not isinstance(config_data, dict):
                return {"success": False, "error": "settings.json content is not a dictionary"}

        # Append path to trustedWorkspaces
        trusted = config_data.get("trustedWorkspaces")
        if not isinstance(trusted, list):
            trusted = []
        if path not in trusted:
            trusted.append(path)
        config_data["trustedWorkspaces"] = trusted

        # Size check of new config
        try:
            json_str = json.dumps(config_data)
            if len(json_str.encode('utf-8')) > 1024 * 1024:
                return {"success": False, "error": "New config size would exceed 1MB"}
        except Exception as e:
            return {"success": False, "error": f"Failed to serialize config: {str(e)}"}

        # Atomic write using temp file
        try:
            settings_dir.mkdir(parents=True, exist_ok=True)
            temp_fd, temp_path = tempfile.mkstemp(dir=str(settings_dir), prefix="settings_tmp_")
            with os.fdopen(temp_fd, 'w', encoding='utf-8') as f:
                f.write(json_str)
            os.replace(temp_path, str(settings_file))
        except Exception as e:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except Exception:  # muet-ok : suppression du fichier temporaire best-effort en cas d'erreur d'ecriture
                    pass
            return {"success": False, "error": f"Failed to write settings.json: {str(e)}"}

        return {"success": True, "path": path}

    async def handle_read(self, args: dict, agent: str, ring: int) -> str:
        """v3 : SecretGuard remplace l'ancien check honeytoken contournable."""
        # CCR retrieve : récupère un blob stashé par le guard de sortie (read sans path).
        if args.get("action") == "archived":
            import re as _re

            _mid = args.get("id", "")
            if not _re.fullmatch(r"ccr_[A-Za-z0-9]+", _mid or ""):  # anti path-traversal
                return "CCR: 'id' invalide (action=archived)."
            _p = self.root / "sandbox" / "ccr" / f"{_mid}.txt"
            if not _p.is_file():
                return f"CCR: aucun blob id={_mid} (expiré ou inexistant)."
            _contenu = _p.read_text(encoding="utf-8", errors="replace")
            try:
                try:
                    from nokido_agent.app.forge_context_ledger import observer_relecture
                except ImportError:
                    try:
                        from app.forge_context_ledger import observer_relecture
                    except ImportError:
                        from forge_context_ledger import observer_relecture
                observer_relecture("ccr://" + _mid, agent, racine=self.root)
            except Exception as _e_obs:
                logger.debug(f"CCR observer_relecture failed: {_e_obs}")
            return _contenu

        path_str = args.get("path", "") or args.get("file_path", "")
        path = self.root / path_str

        # v3 : SecretGuard bloque meme en RING 0
        # Verifier sur path_str (forme passee) ET sur path resolu
        assert_can_read(path_str, agent, ring)
        assert_can_read(str(path), agent, ring)

        if args.get("action") != "tail_logs":
            # 31/10 : parametre absent NOMME, dossier LISTE (plus d'Errno 13 qui accuse un droit)
            _p_lu, _err_lu = _chemin_lecture(args, self.root)
            if _err_lu:
                return _err_lu
            _refus_portee = _hors_portee(agent, path)
            if _refus_portee:
                return _refus_portee
            if path.is_dir():
                return _lister_dossier(path)

        if args.get("action") == "tail_logs":
            from pathlib import Path as _P

            _lines = int(args.get("lines", 100))
            _pattern = args.get("pattern", "")
            # `path` ABSENT -> self.root / "" == le DOSSIER racine : path.exists()
            # renvoie True et read_text() levait « PermissionError [Errno 13] ...
            # \LaForge ». Le reflexe FONDATEUR (« le LOG de l'organe AVANT toute
            # sonde ») etait donc casse et l'agent contournait par un shell (mesure
            # 2026-07-25). On RESOUT le log de l'organe depuis `pattern` : le plus
            # recemment ecrit parmi logs/ et logs/supervisor/ dont le nom matche.
            if (not path_str) or path.is_dir():
                _cands = []
                for _d in (self.root / "logs", self.root / "logs" / "supervisor"):
                    if not _d.is_dir():
                        continue
                    for _f in _d.glob("*.log"):
                        # Motif « docker_keeper » vs fichier « NokidoDockerKeeper.log » :
                        # on compare sans casse NI separateurs, sinon le match echoue
                        # toujours (mesure 2026-07-25, juste apres le 1er correctif).
                        _nf = _f.name.lower().replace("_", "").replace("-", "").replace(" ", "")
                        _np = _pattern.lower().replace("_", "").replace("-", "").replace(" ", "")
                        if not _pattern or _np in _nf:
                            try:
                                _cands.append((_f.stat().st_mtime, str(_f)))
                            except OSError:  # muet-ok : fichier journal disparu ou inaccessible pendant le listage
                                continue
                if not _cands:
                    # « rien trouve » != « pas pu voir » : dire OU l'on a cherche.
                    return (f"tail_logs: aucun .log correspondant a pattern={_pattern!r} "
                            f"dans logs/ et logs/supervisor/ (racine {self.root})")
                path = _P(max(_cands)[1])
                assert_can_read(str(path), agent, ring)
            if not path.exists():
                return f"Log introuvable: {path}"
            # TAIL par la FIN (seek) au lieu de charger tout le fichier : un log de
            # 2,3 Mo saturait la sortie pour un simple tail (mesure du jour).
            _budget = min(max(1, _lines) * (4096 if _pattern else 512), 4 * 1024 * 1024)
            try:
                with open(path, "rb") as _fh:
                    _fh.seek(0, 2)
                    _size = _fh.tell()
                    _fh.seek(max(0, _size - _budget))
                    _raw = _fh.read()
            except OSError as _e:
                return f"tail_logs: illisible ({type(_e).__name__}: {_e}): {path}"
            lines = _raw.decode("utf-8", errors="replace").splitlines()
            if _size > _budget and lines:
                lines = lines[1:]   # 1re ligne tronquee au milieu par le seek
            if _pattern:
                lines = [l for l in lines if _pattern.lower() in l.lower()]
            try:
                _shown = _P(path).relative_to(self.root)
            except ValueError:
                _shown = path
            return (f"[tail_logs {_shown} — {len(lines)} lignes, tail {_budget // 1024} Ko]\n"
                    + "\n".join(lines[-_lines:]))
        contenu = path.read_text(encoding="utf-8", errors="replace")
        if args.get("offset") not in (None, "") or args.get("limit") not in (None, ""):
            contenu = _fenetre_lignes(contenu, args.get("offset"), args.get("limit"))
        return self._appliquer_cache_conditionnel(
            chemin_abs=str(path.resolve()),
            texte_rendu=contenu,
            si_etag=args.get("si_etag"),
            depuis_etag=args.get("depuis_etag"),
        )

    async def handle_write(self, args: dict, agent: str, ring: int) -> str:
        """v3 : SecretGuard bloque l'ecriture sur fichiers proteges."""
        path_str = args.get("path", "")
        path = self.root / path_str
        content = args.get("content", "")

        # WorkspaceGuard — aucun write hors de l'arbre projet, meme ring 0.
        # path_str absolu hors ROOT -> self.root/path_str garde l'absolu -> rejet.
        try:
            path.resolve().relative_to(self.root.resolve())
        except ValueError:
            return f"SECURITY: write hors projet refuse: {path_str}"

        # v3 : SecretGuard bloque meme en RING 0
        assert_can_write(path_str, agent, ring)
        assert_can_write(str(path), agent, ring)

        if path.suffix == ".py" and (path.name.startswith("forge_") or path.name == "Nokido.py"):
            try:
                compile(content, str(path), "exec")
            except Exception as e:
                return f"COMMIT GUARD FAIL: {e}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self.state_mgr.add_notification(f"fichier ecrit: {path.name}", source=agent)
        # ── Qualité DB (avertissement Gemini inventaire) ─────────────────────
        _warnings = []
        if path.suffix == ".py":
            try:
                from nokido_agent.app.forge_mcp_security import check_db_quality as _cdbq

                _warnings = _cdbq(content, path_str, agent)
                for w in _warnings:
                    import logging as _wl

                    _wl.getLogger("Nokido.Registry").warning(w)
                    print(f"\033[33m[DB_QUALITY] {w}\033[0m", flush=True)
            except Exception as e:  # noqa: BLE001
                import logging as _lg

                _lg.getLogger("Nokido.Registry").warning(
                    "[db_quality] avertissements NON restitues (%s: %s) | consequence: "
                    "des defauts de qualite ont ete detectes puis perdus en chemin",
                    type(e).__name__, str(e)[:100])
        # ─────────────────────────────────────────────────────────────────────
        suffix = f" | WARN: {len(_warnings)} DB patterns" if _warnings else ""
        return f"SUCCESS: {path.name} mis a jour.{suffix}"

    @staticmethod
    def _dedoublonner_champs(verdict: dict, agent: str, maintenant: float | None = None) -> dict:
        """Retire de `verdict` les champs de _CHAMPS_DEDOUBLONNABLES deja rendus a `agent` depuis moins de
        _DEJA_DIT_TTL_S, et les nomme dans `deja_dit`. Ne touche jamais ok/verified/path ni un refus.
        Statique, appelee par la CLASSE : des tests appellent handle_governed_edit avec un faux `self`."""
        if not isinstance(verdict, dict) or not verdict.get("ok"):
            return verdict
        t = time.time() if maintenant is None else float(maintenant)
        vus = _CHAMPS_DEJA_DITS.setdefault(str(agent or "?"), {})
        omis = []
        for champ in _CHAMPS_DEDOUBLONNABLES:
            if champ not in verdict:
                continue
            if t - vus.get(champ, float("-inf")) < _DEJA_DIT_TTL_S:
                verdict.pop(champ)
                omis.append(champ)
            else:
                vus[champ] = t
        if omis:
            verdict["deja_dit"] = ",".join(omis)
        return verdict

    async def handle_governed_edit(self, args: dict, agent: str, ring: int) -> str:
        """Edition GOUVERNEE in-process : content complet OU blocs SEARCH/REPLACE.

        Comble le gap : le sandbox est ACL-bloque sur app/ ; CE handler tourne DANS le process
        hub = peut ecrire app/. Gouvernance deleguee a forge_governed_edit.governed_write
        (AST .py + secret scan + tree_lock claim anti-clobber). Mode blocs = forge_search_replace
        (edition chirurgicale : le LLM renvoie des blocs cibles au lieu du fichier entier)."""
        # Un argument inconnu est une INTENTION NON EXECUTEE, jamais un detail.
        # Mesure 2026-08-20 : un appel a passe `mode="append"` -- parametre qui
        # n'existe pas ici. Il a ete jete en silence, `content` a ete traite
        # comme un fichier COMPLET, et `route_subtask` -- fonction de
        # production -- a disparu. Le retour annoncait pourtant
        # "relecture disque identique" : l'outil relit ce qu'il vient d'ecrire,
        # ce qui reste vrai quand il a ecrase autre chose.
        # Ce controle precede TOUT effet de bord (y compris sys.path) : un
        # refus ne doit rien avoir modifie.
        _CONNUS = {"path", "content", "blocks", "explanation", "allow_critical"}
        _inconnus = sorted(k for k in args if k not in _CONNUS and not k.startswith("_"))
        if _inconnus:
            return ("EDIT FAIL: argument(s) inconnu(s) %s -- refus. Modes reels : "
                    "'content' (fichier COMPLET, ecrase) ou 'blocks' "
                    "(SEARCH/REPLACE chirurgical). Il n'y a pas de mode append."
                    % ", ".join(_inconnus))

        import sys as _s

        _td = str(self.root / "tools")
        if _td not in _s.path:
            _s.path.insert(0, _td)
        path_str = args.get("path", "")
        path = self.root / path_str
        _chantier = None
        try:
            path.resolve().relative_to(self.root.resolve())
        except ValueError:
            # 12/12 (decision owner « ACL + cablage ») : un chemin ABSOLU dans un worktree de CHANTIER declare
            # (branche chantier/*) est ecrivable par l'owner -- regle unique forge_worktree.racine_chantier_declare.
            try:
                from nokido_agent.tools.forge_worktree import racine_chantier_declare as _rcd

                _chantier = _rcd(path_str)
            except Exception:  # noqa: BLE001  # muet-ok : regle illisible = hors projet, refus ci-dessous
                _chantier = None
            if _chantier is None:
                return f"SECURITY: edit hors projet refuse: {path_str}"
            path = type(_chantier)(path_str)

        # ETAPE 2 de P1_worktree_par_provenance_et_reconciliation_20261018 (decision owner 22/10) : une provenance
        # EXECUTEUR (identite CLAUDE_HEADLESS / OPENCODE_* / ANTIGRAVITY / MISTRAL, ou en-tete LaForge-Provenance
        # TASK_EXECUTOR transmis en `_provenance`) ecrit dans SON worktree (nokido_worktrees/<agent>), jamais dans
        # l'arbre partage. Owner / inconnu : inchange. Worktree introuvable : REFUS, jamais de repli silencieux.
        # Mesure 22/10 : chaque livraison de `claude -p` laissait une copie de ses tests dans l'arbre partage.
        _agent_ecriture = agent
        try:
            from nokido_agent.tools.forge_worktree import cible_ecriture as _cible_ecriture

            _cible = _cible_ecriture(agent, args.get("_provenance", ""), self.root.parent / "nokido_worktrees",
                                    tache=args.get("_tache", ""))
        except Exception as _e_wt:  # noqa: BLE001 - fail-closed pour un executeur, inchange pour l'owner
            _nom_wt = str(agent or "").strip().upper()
            _exec_wt = (_nom_wt in ("CLAUDE_HEADLESS", "ANTIGRAVITY", "MISTRAL") or _nom_wt.startswith("OPENCODE_")
                        or str(args.get("_provenance", "")).strip().upper() == "TASK_EXECUTOR")
            _cible = ({"cible": "REFUS", "racine": None,
                       "raison": "resolution du worktree impossible (%s) : refus, jamais d'arbre partage"
                                 % type(_e_wt).__name__}
                      if _exec_wt else {"cible": "PARTAGE", "racine": None, "raison": ""})
        if _cible["cible"] == "REFUS":
            return f"GOVERNED EDIT BLOCKED (worktree_introuvable): {_cible['raison']}"
        if _chantier is not None and _cible["cible"] != "PARTAGE":
            return ("SECURITY: worktree de chantier reserve a l'owner, refuse a l'executeur %s : %s"
                    % (agent, path_str))
        if _cible["cible"] == "WORKTREE" and _chantier is None:
            path = _cible["racine"] / path_str
            try:
                path.resolve().relative_to(_cible["racine"].resolve())
            except ValueError:
                return f"SECURITY: edit hors worktree refuse: {path_str}"
            # SECURITE lot 2a (owner 20/11, « bornes par tache ») : un delegue n'ecrit que les chemins de SON contrat de
            # livrable (+ tests/), refus par defaut, formes canoniques. L'owner (cible PARTAGE) n'entre pas ici.
            # NR tests/nr/test_lot2a_borne_ecriture_par_tache_nr.py
            try:
                from nokido_agent.tools import forge_worktree as _fwt_borne

                _ok_b, _motif_b = _fwt_borne.borne_ecriture(
                    {"owner": False, "worktree": _cible["racine"]},
                    _fwt_borne.contrat_de_tache(_cible.get("tache")), path_str)
            except Exception as _e_b:  # noqa: BLE001 - fail-closed : la borne indisponible refuse
                _ok_b, _motif_b = False, "borne_ecriture[indisponible] : %s, refus" % type(_e_b).__name__
            if not _ok_b:
                return f"GOVERNED EDIT BLOCKED (borne_ecriture): {_motif_b}"
            # Le garde « arbre_partage » de governed_write vise le NOM de l'agent (OPENCODE_*), pas le chemin :
            # l'ecriture est ici hors de l'arbre partage, on l'etiquette donc `<agent>@worktree` pour ce garde.
            _agent_ecriture = f"{agent}@worktree"

        # Separation of Powers: check if agent is trying to edit its own judge/scorer
        try:
            from nokido_agent.app.forge_separation import enforce_separation
            ok, reason = enforce_separation(agent, "governed_edit", path_str)
            if not ok:
                return f"SECURITY: Separation of powers violation: {reason}"
        except Exception as e:
            return f"SECURITY: Separation of powers check error: {e}"
        blocks_raw = args.get("blocks")
        from nokido_agent.tools.forge_governed_edit import governed_write, verrou_chemin

        def _ecrire_hors_boucle():
            """HORS de la boucle (21/11, logs/loop_lag.log : 5 pics sous governed_write -- noms_non_definis,
            _verdict_troncature). Lecture des blocs -> gate cognitif -> ecriture, SOUS le verrou du chemin : la
            boucle ne serialise plus, le verrou si (ni lecture-modification-ecriture perdue, ni ecriture croisee).
            Rend (refus, None) ou (None, (verdict, _cog)) ; refus et messages inchanges, dans le meme ordre."""
            with verrou_chemin(str(path)):
                if blocks_raw:
                    from nokido_agent.tools.forge_search_replace import apply_to_text, parse_blocks

                    cur = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
                    res = apply_to_text(cur, parse_blocks(blocks_raw))
                    if not res["ok"]:
                        return f"EDIT FAIL (blocs SEARCH/REPLACE): {res['failed']}", None
                    content = res["text"]
                else:
                    content = args.get("content", "")
                    if not content:
                        return "EDIT FAIL: fournir 'content' (complet) ou 'blocks' (SEARCH/REPLACE)", None

                # Derogation CRITICAL_FILE : parametre d outil, RESERVE au ring <= 1.
                # Mesure 2026-08-16 : l owner a autorise une ecriture critique et cette
                # autorisation n avait aucun canal — LAFORGE_ALLOW_CRITICAL_WRITE est lue
                # dans l environnement du process hub, qu aucun appel client ne modifie.
                # Le correctif d un incident a donc du etre applique hors gouvernance.
                # Un garde dont la seule derogation est inatteignable ne protege pas :
                # il deporte l ecriture la ou plus personne ne la verifie.
                _allow_crit = bool(args.get("allow_critical"))
                if _allow_crit and ring > 1:
                    return f"SECURITY: allow_critical refuse pour ring {ring} (reserve au ring <= 1)", None
                # GATE COGNITIF (phase 2 cote hub, owner 17/10) : un symbole neuf ou un fichier cree sans consultation
                # de CE domaine par CET agent (forge_introspect.verdict_cognitif). Juge AVANT l'ecriture : en mode
                # refus (LAFORGE_GARDES_HUB, interrupteur owner) une absence PROUVEE bloque ; en observation,
                # l'avertissement accompagne l'ecriture reussie. Mesure 17/10 : 3 fonctions ajoutees dans des modules
                # jamais consultes. Hors boucle depuis l'alerte ANTI-EMBOLIE du 2026-11-08 (gel 1,7 a 5,6 s).
                _cog = None
                try:
                    from nokido_agent.app.forge_introspect import mode_gardes_hub as _mode_gh, verdict_cognitif as _vcog

                    _cog = _vcog(agent, str(path), content)
                    if _cog and _cog.startswith("COGNITIF :") and _mode_gh() == "refus":
                        return f"GOVERNED EDIT BLOCKED (cognitif): {_cog}", None
                except Exception as _e:  # noqa: BLE001 - le gate ne casse jamais l'edition
                    _cog = "COGNITIF INCONNU : gate indisponible (%s)" % type(_e).__name__
                return None, (governed_write(str(path), content, agent=_agent_ecriture, allow_critical=_allow_crit),
                              _cog)

        import asyncio as _aio_ge

        _refus, _ecrit = await _aio_ge.to_thread(_ecrire_hors_boucle)
        if _refus is not None:
            return _refus
        verdict, _cog = _ecrit
        if not verdict.get("ok"):
            return f"GOVERNED EDIT BLOCKED ({verdict.get('blocked')}): {verdict.get('reason')}"
        if _cible["cible"] == "WORKTREE":
            verdict["cible"] = "worktree:%s" % _cible["racine"].name
        if _cog:
            verdict["avertissement_cognitif"] = _cog
        try:  # impulsion : seule une edition REUSSIE remet la fenetre a zero (revue adverse Codex 17/10)
            from nokido_agent.tools import forge_recon_breaker as _brk4

            _brk4.impulsion_remise(_brk4.cle_de_garde(str(agent or "HUB")))
        except Exception:  # noqa: BLE001 - muet-ok : un garde ne casse jamais l'edition
            pass
        if blocks_raw:  # symbiose (owner 31/10) : rayon d'impact OBSERVE, jamais bloquant, calcul en tache de fond
            try:
                from nokido_agent.app.forge_callgraph_jit import observer_rayon_impact as _ori

                _obs = _ori(path_str, str(blocks_raw), agent=str(agent or "?"))
                if _obs:
                    verdict["rayon_impact_observe"] = _obs
            except Exception as _e:  # noqa: BLE001 - l'observation ne casse jamais l'edition
                verdict["rayon_impact_indisponible"] = type(_e).__name__
        self.state_mgr.add_notification(f"governed_edit: {path.name}", source=agent)
        import json as _j

        # GARDE ANTI-REINVENTION, en AVERTISSEMENT (2026-08-31). On MESURE avant
        # de refuser : un garde pose sans connaitre son taux de fausse alerte se
        # fait desarmer au premier cri a faux -- piege consigne sur CE site le
        # 2026-08-01. N'agit que sur une ecriture REUSSIE : avertir sur un refus
        # ajouterait du bruit a une erreur.
        try:
            from nokido_agent.app.forge_introspect import consultation_recente, noter_edition

            _c = consultation_recente(agent)
            noter_edition(agent, _c["vu"], str(path))
            if not _c["vu"]:
                verdict["avertissement_reflexe"] = (
                    "aucune consultation `introspect` %s avant cette ecriture. "
                    "Nokido a peut-etre deja une procedure pour ce probleme : "
                    "l'interroger AVANT d'ecrire evite de reinventer."
                    % ("recente (%s s)" % _c["age_s"] if _c["etat"] == "PERIMEE"
                       else "sur cette session"))
        except Exception as _e:  # noqa: BLE001 - la trace ne casse jamais l'edition
            verdict["avertissement_reflexe_indisponible"] = type(_e).__name__

        # INVARIANT HISTORIQUE. On SAIT que cette capacite marchait, et on sait
        # avec quel test le verifier. Ne pas le dire ici reviendrait a posseder
        # la preuve sans jamais s'en servir.
        try:
            from nokido_agent.tools.forge_success_oplog import capacites_touchees

            _cap = await asyncio.to_thread(capacites_touchees, [str(path)])
            if _cap:
                _tests = sorted({t for c in _cap for t in c["tests"]})
                _absents = sorted({t for c in _cap for t in c.get("tests_absents") or []})
                verdict["capacites_prouvees_touchees"] = _cap[:3]
                verdict["avertissement_invariant"] = (
                    "cette ecriture touche le perimetre de %d capacite(s) PROUVEE(s). "
                    "Ce n'est pas un changement ordinaire : rejouer %s avant de "
                    "committer." % (len(_cap), ", ".join(_tests) or "leurs tests"))
                if _absents:
                    # Cites par le commit qui a prouve la capacite, disparus depuis :
                    # les DIRE, sinon la liste ci-dessus semble complete.
                    verdict["avertissement_invariant"] += (
                        " Tests cites mais ABSENTS du depot (renommes ou retires) : %s."
                        % ", ".join(_absents))
        except Exception as _e:  # noqa: BLE001 - jamais bloquer une edition
            verdict["invariant_indisponible"] = type(_e).__name__

        return _j.dumps(ToolRegistry._dedoublonner_champs(verdict, agent), ensure_ascii=False)

    async def handle_query(self, args: dict, agent: str, ring: int) -> str:
        """HORS DE LA BOUCLE (2026-10-01, GO owner) : tout le travail SQLite part dans un fil.

        Journal de forge_loop_sentinel : 5 gels, 45 s de boucle figee ICI (~9 s chacun) --
        le budget de 20 s protege le hub d'une MORT, pas d'un GEL : pendant que la requete
        tourne, plus aucun appel n'est servi. Le corps n'a aucun `await` : il est execute
        tel quel par `_handle_query_sync`, budget et SecretGuard compris.
        """
        return await asyncio.to_thread(self._handle_query_sync, args, agent, ring)

    def _handle_query_sync(self, args: dict, agent: str, ring: int) -> str:
        """v3 : SecretGuard bloque les SELECT sur tables sensibles.

        action=schema : introspecteur SQLite read-only (proprioception/audit).
        - sans table -> liste {table: row_count} de la db.
        - avec table -> PRAGMA table_info + COUNT(*) + 3 lignes sample.
        - db (optionnel) : autre .db dans le repo (resolu sous root, mode=ro).
        """
        if (args.get("action") or "").strip().lower() == "schema":
            _tbl = (args.get("table") or "").strip()
            _dbarg = (args.get("db") or "").strip()
            db_path = self.db_path
            if _dbarg:
                cand = (self.root / _dbarg).resolve()
                if (not str(cand).startswith(str(self.root.resolve()))
                        or cand.suffix != ".db" or not cand.exists()):
                    return json.dumps({"error": f"db invalide/hors-root: {_dbarg}"}, ensure_ascii=False)
                db_path = cand
            try:
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
                # budget schema (porte non gardee du 2026-09-03) : `timeout=10` est
                # un delai d'attente de VERROU, pas une borne sur le travail du
                # moteur. Sans progress handler, un COUNT sur une table de 22 Go
                # gele l'event loop du hub — mesure : 19 760 ms, puis la chute.
                _budget_s = float(os.environ.get("LAFORGE_QUERY_BUDGET_S", "20"))
                _echeance = time.monotonic() + _budget_s
                conn.set_progress_handler(
                    lambda: 1 if time.monotonic() > _echeance else 0, 20000)
                names = [r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
                if not _tbl:
                    tbls = {}
                    for _n in names:
                        # MAX(rowid) : instantane (index) la ou COUNT(*) BALAYE. La
                        # valeur change de sens — c'est une BORNE SUPERIEURE, les
                        # suppressions ne rendent pas leur rowid — donc la sortie le
                        # dit au lieu de laisser croire a un compte exact.
                        try:
                            _v = conn.execute(f'SELECT MAX(rowid) FROM "{_n}"').fetchone()[0]
                            tbls[_n] = int(_v) if _v is not None else 0
                        except Exception:
                            tbls[_n] = None   # illisible : PAS zero
                    conn.close()
                    return json.dumps({"db": str(db_path), "tables": tbls,
                                       "note": "valeurs = MAX(rowid), BORNE SUPERIEURE "
                                               "et non COUNT(*) : un balayage sur une "
                                               "grosse table gele le hub (2026-09-03). "
                                               "null = table non comptable ou illisible."},
                                      indent=2, ensure_ascii=False)
                if _tbl not in names:
                    conn.close()
                    return json.dumps({"error": f"table inconnue: {_tbl}", "tables": names}, ensure_ascii=False)
                cols = [{"cid": c[0], "name": c[1], "type": c[2], "notnull": c[3],
                         "default": c[4], "pk": c[5]}
                        for c in conn.execute(f'PRAGMA table_info("{_tbl}")').fetchall()]
                # idem : borne, pas compte — voir la note renvoyee au client.
                _mx = conn.execute(f'SELECT MAX(rowid) FROM "{_tbl}"').fetchone()[0]
                n_rows = int(_mx) if _mx is not None else 0
                colnames = [c["name"] for c in cols]
                sample = [dict(zip(colnames, r)) for r in
                          conn.execute(f'SELECT * FROM "{_tbl}" LIMIT 3').fetchall()]
                conn.close()
                return json.dumps({"db": str(db_path), "table": _tbl,
                                   "rows_max_rowid": n_rows,
                                   "note": "rows_max_rowid = BORNE SUPERIEURE "
                                           "(MAX(rowid)), pas un COUNT(*)",
                                   "columns": cols, "sample": sample},
                                  indent=2, ensure_ascii=False, default=str)
            except Exception as e:
                return f"Erreur schema: {e}"
        sql = args.get("sql", "")

        # v3 : SecretGuard
        violation = sanitize_sql(sql, agent, ring)
        if violation:
            return violation

        try:
            # Scission M2M : une requete qui NOMME agent_messages vise la base des
            # messages (interrupteur sandbox/m2m.switch). Sinon, apres la bascule,
            # les agents qui lisent leur boite par `query` (doctrine des daemons :
            # « SELECT * FROM agent_messages WHERE to_agent=... ») liraient la copie
            # figee restee dans la base du RAG. Une jointure avec une table du RAG
            # echoue alors en « no such table » : dit, jamais silencieux.
            import re as _re
            _db_q = str(self.db_path)
            if _re.search(r"\bagent_messages\b", sql, _re.I):
                from nokido_agent.app.forge_db_path import m2m_path as _m2m_path
                _db_q = _m2m_path()
            # L'ECRITURE PAR CETTE ROUTE EST UNE CAPACITE ASSUMEE, pas un oubli :
            # la branche `else` plus bas fait `conn.commit()` et repond
            # « Mutation OK ». On ne la supprime donc pas — c'est `sanitize_sql`
            # qui a ete etendu aux verbes d'ecriture (audit 2026-09-18), parce
            # que le defaut PROUVE n'etait pas l'existence de l'ecriture mais son
            # INVERSION : `SELECT ... FROM system_rules` etait bloque quand
            # `UPDATE system_rules ...` passait, journal d'audit `event_log`
            # compris.
            #
            # Un `mode=ro` a ete essaye ici puis RETIRE : il fermait la capacite
            # au lieu de la gouverner, et rien ne mesurait qui en depend.
            conn = sqlite3.connect(_db_q, timeout=10)
            # GARDE DE COUT (mesure 2026-08-23) : une LECTURE cliente a fait tomber
            # le hub DEUX fois dans la meme heure — une sous-requete non bornee sur
            # rag_fts, puis un GROUP BY source sur rag_chunks (1,3 M lignes). Le port
            # mourait, emportant toutes les surfaces clientes et les jobs en vol.
            # `timeout=10` ci-dessus ne protege PAS de cela : c'est le delai d'attente
            # d'un VERROU, pas une borne sur le travail du moteur — confusion qui rend
            # la route lisible comme protegee alors qu'elle ne l'est pas. Le progress
            # handler, lui, est appele toutes les N instructions de la VM SQLite et
            # ABANDONNE la requete des que le budget est depasse, quel que soit le plan
            # choisi. Une afference trop forte doit declencher un retrait, pas un arret
            # cardiaque : la requete chere est REFUSEE, l'organe survit.
            _budget_s = float(os.environ.get("LAFORGE_QUERY_BUDGET_S", "20"))
            _echeance = time.monotonic() + _budget_s
            conn.set_progress_handler(
                lambda: 1 if time.monotonic() > _echeance else 0, 20000)
            try:
                cur = conn.execute(sql)
            except sqlite3.OperationalError as _e_budget:
                if "interrupt" not in str(_e_budget).lower():
                    raise
                conn.close()
                return (
                    "REQUETE REFUSEE : budget de %.0f s depasse — la requete balayait "
                    "la table au lieu d'utiliser un index, et ce balayage a deja fait "
                    "tomber le hub deux fois le 2026-08-23. Reformuler avec un filtre "
                    "indexe (id, cle exacte), un MATCH FTS qui borne l'ensemble "
                    "candidat, ou un LIMIT sur une table connue petite. Budget "
                    "ajustable via LAFORGE_QUERY_BUDGET_S." % _budget_s
                )
            if cur.description is not None:
                # Toute requete qui produit des lignes (SELECT, WITH, EXPLAIN, PRAGMA de lecture, RETURNING).
                # Cap lignes (frugalité) : fetchmany au lieu de fetchall — PLUS SÛR
                # qu'injecter LIMIT dans le SQL (ne casse ni subquery/UNION ni un
                # LIMIT déjà présent ni les agrégats). Le json.dumps n'est PAS
                # couvert par le guard global (qui laisse le JSON intact).
                _cap = int(os.environ.get("FORGE_QUERY_MAX_ROWS", "200"))
                rows = cur.fetchmany(_cap + 1)
                _over = len(rows) > _cap
                rows = rows[:_cap]
                if not sql.strip().upper().startswith(("SELECT", "EXPLAIN", "PRAGMA")):
                    conn.commit()   # WITH ... INSERT/UPDATE ... RETURNING : l'ecriture doit etre validee
                res = json.dumps(rows, indent=2, ensure_ascii=False)
                if _over:
                    res += (
                        f"\n\n[… {_cap}+ lignes — tronqué (cap FORGE_QUERY_MAX_ROWS). "
                        "Ajoute LIMIT/WHERE ou agrège (COUNT/GROUP BY). …]"
                    )
            else:
                conn.commit()
                res = "Mutation OK"
            conn.close()
            return res
        except Exception as e:
            return f"Erreur SQL: {e}"

    # -- HANDLERS : Run (Sub-actions) --

    # -- Sandbox routing (docs/sandbox_user_plan.md) -----------------------
    # Types de bac RECONNUS. Toute autre valeur est REFUSEE avant l'aiguillage.
    #
    # POURQUOI (mesure 2026-09-01, P0 securite). La condition d'aiguillage testait
    # `sandbox not in ("local", "")` : une valeur INCONNUE etait donc prise pour un
    # "type explicite", contournait le confinement par compte, puis ne matchait
    # AUCUNE branche de `_exec_sandboxed` et tombait sur la branche finale, qui
    # execute `pwsh` IN-PROCESS DU HUB. Mesure : `sandbox="zzz_valeur_inexistante"`,
    # `"online"` et `"trusted"` rendaient tous NT AUTHORITY\SYSTEM (SeTcbPrivilege et
    # SeDebugPrivilege ACTIVES), alors que `sandbox="local"` rendait bien
    # LaForgeSbxOffline. Une entree INVALIDE obtenait donc PLUS de privileges qu'une
    # entree valide -- fail-OPEN sur une frontiere de privilege.
    #
    # `""` et `"local"` restent acceptes : c'est le comportement historique quand
    # SANDBOX_EXEC est desactive. On ferme le chemin que PERSONNE n'a choisi, pas un
    # chemin voulu.
    _SANDBOX_TYPES = ("", "local", "console", "ps_clm", "docker", "windows", "wasm", "gvisor")

    def _sandbox_valide(self, sandbox: str) -> str:
        """'' si le type est reconnu, sinon le message de REFUS.

        Un parametre de securite inconnu doit echouer FERME, jamais choisir le chemin
        le plus puissant. Le message nomme la forme correcte, sinon l'appelant reessaie
        la meme erreur : l'egress se demande par `network=true`, et un script
        git-tracke privilegie par `action=trusted_script`.
        """
        if str(sandbox or "") in self._SANDBOX_TYPES:
            return ""
        return (
            "SECURITY: sandbox=%r inconnu -- REFUSE (fail-closed). Types valides : %s. "
            "Une valeur inconnue ne retombe JAMAIS sur un contexte plus privilegie. "
            "Egress : network=true. Script git-tracke privilegie : action=trusted_script."
            % (str(sandbox)[:40], ", ".join(t for t in self._SANDBOX_TYPES if t))
        )

    def _run_python_wasm(self, code: str, timeout: int) -> str:
        """Code python dans CPython WASI (`forge_sandbox_exec.executer_wasm`) : aucun reseau, aucun disque de
        l'hote, dossier monte purge au retour. Tout echec est un REFUS, jamais un repli natif."""
        import tempfile
        from nokido_agent.app import forge_sandbox_exec as _sx

        if not _sx.wasm_pret():
            return "ERR: sandbox=wasm indisponible (wasmtime ou python.wasm absent) : aucun repli natif."
        try:
            with tempfile.TemporaryDirectory(prefix="wasm_run_", ignore_cleanup_errors=True) as dossier:
                with open(os.path.join(dossier, "entree.py"), "w", encoding="utf-8") as f:
                    f.write(code)
                rc, out, err = _sx.executer_wasm(
                    dossier, "import runpy; runpy.run_path('/outil/entree.py', run_name='__main__')",
                    delai_s=timeout)
        except Exception as e:  # noqa: BLE001 : le motif part a l'appelant, le code n'a pas tourne en natif
            return "ERR: sandbox=wasm en echec (%s: %s) : aucun repli natif." % (type(e).__name__, str(e)[:300])
        sortie = (out or "") + (err or "")
        return sortie if rc == 0 else "[wasm rc=%s]\n%s" % (rc, sortie)

    def _sandbox_decision(self, args: dict, agent: str) -> tuple:
        """(use_sandbox, online, reason). BAC PAR DEFAUT (EXG-C15, 12/12).

        Avant le 12/12 : l'absence de la variable SANDBOX_EXEC dans l'environnement du hub rendait « disabled », et
        `run python` / `run shell` partaient dans le pool de workers du hub, SOUS LE COMPTE DU HUB (owner), sans un mot.
        Une variable d'environnement ne decide plus de la frontiere : seul le mode dev ATTESTE (sceau signe,
        forge_mcp_security._mode_dev_atteste) peut la lever, et c'est alors dit dans la raison."""
        import os as _os

        if _os.environ.get("SANDBOX_EXEC", "").lower() in ("0", "false", "off"):
            try:
                from nokido_agent.app.forge_mcp_security import _mode_dev_atteste

                if _mode_dev_atteste():
                    return False, False, "disabled-dev-atteste"
            except Exception:  # noqa: BLE001  # muet-ok : attestation illisible -> le bac reste, fail-closed
                pass
        online = bool(args.get("network"))
        if args.get("privileged"):
            # Fix B: the caller must PRESENT the dev-mode token. That file
            # (sandbox/.dev_mode_token) is ACL'd SYSTEM+Administrators only,
            # so a sandboxed or non-admin process cannot read it and cannot
            # escalate. X-Agent-Name alone is NOT trusted -- it is spoofable
            # by anything holding the master token.
            try:
                import hmac as _hmac
                import sys as _s

                _s.path.insert(0, str(self.root / "tools"))
                from nokido_agent.tools.forge_dev_mode import TOKEN_FILE, is_armed

                armed, _rem = is_armed()
                presented = str(args.get("dev_token", ""))
                if armed and presented and TOKEN_FILE.exists():
                    actual = TOKEN_FILE.read_text(encoding="utf-8").strip()
                    if actual and _hmac.compare_digest(presented, actual):
                        return False, online, "privileged-granted"
            except Exception as e:  # noqa: BLE001
                import logging as _lg

                _lg.getLogger("Nokido.Registry").debug(
                    "[privilege] octroi dev_token non evalue (%s) — repli fail-CLOSED "
                    "sur sandboxed", type(e).__name__)
        return True, online, "sandboxed"

    def _parite_sous_processus(self, args: dict, agent: str, ring: int) -> bool:
        """Un sous-processus lance depuis `action=python` est-il a PARITE avec `run shell` ?

        Oui SEULEMENT si le code tourne sous le compte bac a sable (`_sandbox_decision`),
        le meme que celui du shell (mesure 2026-09-27) : l'enfant n'y a aucun droit que
        `run shell` n'ait deja. Non pour gVisor (agent untrusted) ni pour le pool du hub
        (privileged-granted ou SANDBOX_EXEC coupe) : la, l'enfant heriterait d'un compte
        plus large. Decide ICI, cote hub -- jamais dans le code de l'agent."""
        if args.get("sandbox") == "gvisor" or (ring >= 4 and not args.get("sandbox")):
            return False
        return bool(self._sandbox_decision(args, agent)[0])

    def _run_sandboxed_python(self, code: str, online: bool, timeout: float) -> str:
        import sys as _s
        import uuid as _u

        _s.path.insert(0, str(self.root / "app"))
        from nokido_agent.app.forge_sandbox_exec import compte_code_non_fiable, dossier_scripts_bac, spawn_as_sandbox

        script = dossier_scripts_bac() / f"_run_{_u.uuid4().hex[:12]}.py"
        script.write_text(code, encoding="utf-8")
        try:
            # R5 (12/12) : code non fiable sous le compte SANS secrets des qu'il est provisionne.
            r = spawn_as_sandbox(f'"{_s.executable}" "{script}"', online=online, timeout=max(5, int(timeout)),
                                 user=compte_code_non_fiable(online))
            sortie = (r.get("stdout") or "") + (r.get("stderr") or "")
            code = r.get("exit_code")
            if code not in (0, None) or r.get("timed_out"):
                # 12/12 : python refuse en conteneur sortait VIDE -- un echec muet se lisait comme un succes sans
                # print. Le code de sortie se dit toujours quand il n'est pas 0.
                sortie += f"\n[run python : code de sortie {code}{' (expire)' if r.get('timed_out') else ''}]"
            return sortie
        finally:
            try:
                script.unlink()
            except Exception:  # noqa: BLE001  # muet-ok : suppression du script temporaire en best-effort dans finally
                pass

    def _run_sandboxed_shell(self, cmd: str, online: bool, timeout: int,
                             agent: str | None = None) -> dict:
        """Shell sandboxe. `agent` = identite AUTHENTIFIEE par le hub, propagee a
        l'enfant : sans elle un `git commit` lance ici ne peut se reclamer que du
        compte sandbox, et la note de provenance sort `GIT:<user>|UNKNOWN`.

        Le canal est fixe a HUB_SHELL : c'est une propriete du CHEMIN, pas de
        l'agent -- le meme agent commit tantot par le pont stdio, tantot ici.

        PORTEE : ceci rend une provenance OPERATIONNELLE (le hub sait qui il a
        authentifie) sous forme de TRACE LOCALE. Ce n'est PAS une attestation
        infalsifiable : la commande executee peut reposer la variable elle-meme.
        Ne jamais presenter ces notes comme une preuve d'origine.
        """
        import sys as _s

        _s.path.insert(0, str(self.root / "app"))
        from nokido_agent.app.forge_sandbox_exec import compte_code_non_fiable, spawn_as_sandbox

        _ag = (agent or "").strip().upper()
        _prov = {"LAFORGE_AGENT": _ag, "LAFORGE_AGENT_CHANNEL": "HUB_SHELL"} if _ag else None
        # EXG-C15 (12/12) : une commande shell d'agent est du code non fiable -> compte sans acces aux secrets.
        return spawn_as_sandbox(f"cmd.exe /c {cmd}", online=online,
                                timeout=max(5, int(timeout)), env_extra=_prov,
                                user=compte_code_non_fiable(online))

    async def _handle_oracle_python_repl(self, name: str, args: dict, agent: str, ring: int) -> str:
        """Oracle d'exécution déterministe : exécute un snippet en sandbox OFFLINE (non-admin,
        zéro réseau, timeout court) → renvoie la VÉRITÉ brute (stdout) ou l'ÉCHEC (stderr).
        Pont LLM↔réalité : l'agent TESTE son hypothèse au lieu d'halluciner. Réutilise
        spawn_as_sandbox (pas de docker brut) ; l'isolation vient du user non-admin + no-net + timeout."""
        if ring is not None and ring > 3:
            return f"SECURITY: oracle_python_repl exige ring<=3 (ring={ring})"
        code = (args.get("code") or "").strip()
        if not code:
            return "ERR: oracle_python_repl: 'code' requis (snippet Python autonome avec print())."
        timeout = max(2, min(int(args.get("timeout", 10) or 10), 60))
        import sys as _s
        import uuid as _u

        _s.path.insert(0, str(self.root / "app"))
        from nokido_agent.app.forge_sandbox_exec import (argv_wasm, compte_code_non_fiable, dossier_scripts_bac,
                                                          oracle_en_wasm, spawn_as_sandbox)

        compte = compte_code_non_fiable(False)
        if oracle_en_wasm(code, compte):
            # EXG-C16 G6 (owner 13/12) : extrait PUR -> CPython WASI DANS le conteneur (AppContainer + WASI). /outil =
            # sous-dossier jetable de CET appel seul, purge au retour.
            import shutil as _sh_o
            import subprocess as _sp_o
            import asyncio as _aio_w

            d = dossier_scripts_bac() / f"_oracle_wasm_{_u.uuid4().hex[:12]}"
            d.mkdir()
            try:
                (d / "oracle.py").write_text(code, encoding="utf-8")
                cmd = _sp_o.list2cmdline(argv_wasm(d, delai_s=max(1, timeout - 3), script="oracle.py"))
                r = await _aio_w.to_thread(spawn_as_sandbox, cmd, online=False, timeout=timeout,
                                           user=compte_code_non_fiable(False))
            finally:
                _sh_o.rmtree(d, ignore_errors=True)
            try:
                from nokido_agent.app.forge_swarm_bus import publish

                publish(kind="ORACLE_INVOKED",
                        data={"agent": agent, "exit": r.get("exit_code"), "moteur": "wasi_conteneur",
                              "timed_out": r.get("timed_out"), "out_len": len(r.get("stdout") or "")},
                        topic="oracle")
            except Exception as e:  # noqa: BLE001
                logger.debug("[oracle] publication ORACLE_INVOKED (wasi) impossible (%s) | consequence: invocation non "
                             "tracee sur le bus swarm", type(e).__name__, exc_info=True)
            if r.get("timed_out"):
                return f"ÉCHEC DE L'ORACLE : timeout > {timeout}s (moteur : CPython WASI dans le conteneur)."
            out = (r.get("stdout") or "").strip()
            err = (r.get("stderr") or "").strip()
            if r.get("exit_code") == 0:
                tail = f"\n[stderr]\n{err[:500]}" if err else ""
                return (f"VÉRITÉ DE L'ORACLE (stdout) :\n{out[:3500] or '(vide — ajoute des print())'}{tail}\n"
                        "[moteur : CPython WASI dans le conteneur]")
            return (f"ÉCHEC DE L'ORACLE (exit={r.get('exit_code')}) :\n{(err or out)[:3500]}\n"
                    "[moteur : CPython WASI dans le conteneur ; un extrait qui importe forge_* passe en natif]")

        script = dossier_scripts_bac() / f"_oracle_{_u.uuid4().hex[:12]}.py"
        # Préambule : CWD=ROOT + sys.path += app -> l'oracle peut importer les forge_* et
        # résoudre les chemins relatifs (RAG/*, logs/*, sandbox/*). Sinon ImportError
        # forge_metrics + 'db not found' (Gemini/tout agent bloqué). N'affecte PAS
        # l'isolation : le sandbox reste offline + non-admin + timeout.
        _root = str(self.root)
        _appdir = str(self.root / "app")
        _preamble = (
            "import sys as _S, os as _O\n"
            "try:\n    _O.chdir(r'" + _root + "')\nexcept Exception:\n    pass\n"
            "_appp = r'" + _appdir + "'\n"
            "if _appp not in _S.path:\n    _S.path.insert(0, _appp)\n"
        )
        script.write_text(_preamble + code, encoding="utf-8")
        try:
            # online=False : un ORACLE de vérité n'a JAMAIS de réseau (pas de fetch, pas d'exfil).
            # 19/11 (alerte anti-embolie owner, loop_lag 6338 ms) : HORS de la boucle -- l'appel synchrone gelait le hub.
            import asyncio as _aio_o

            # EXG-C15 (12/12) : l'oracle tournait sous LaForgeSbxOffline, qui LIT le coffre (mesure 12/12).
            r = await _aio_o.to_thread(spawn_as_sandbox, f'"{_s.executable}" "{script}"', online=False, timeout=timeout,
                                       user=compte_code_non_fiable(False))
        finally:
            try:
                script.unlink()
            except Exception:  # noqa: BLE001  # muet-ok : suppression du script temporaire oracle en best-effort
                pass
        try:
            from nokido_agent.app.forge_swarm_bus import publish

            publish(kind="ORACLE_INVOKED",
                    data={"agent": agent, "exit": r.get("exit_code"),
                          "timed_out": r.get("timed_out"), "out_len": len(r.get("stdout") or "")},
                    topic="oracle")
        except Exception as e:  # noqa: BLE001
            logger.debug("[oracle] publication evenement ORACLE_INVOKED impossible (%s) | consequence: invocation oracle non tracee sur le bus swarm", type(e).__name__, exc_info=True)
            pass
        if r.get("timed_out"):
            return f"ÉCHEC DE L'ORACLE : timeout > {timeout}s (ton code boucle ou est trop lent — simplifie l'hypothèse)."
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if r.get("exit_code") == 0:
            tail = f"\n[stderr]\n{err[:500]}" if err else ""
            return f"VÉRITÉ DE L'ORACLE (stdout) :\n{out[:3500] or '(vide — ajoute des print())'}{tail}"
        return (f"ÉCHEC DE L'ORACLE (exit={r.get('exit_code')}) :\n{(err or out)[:3500]}\n"
                "Corrige ton code et re-soumets ton hypothèse.")

    async def _handle_trusted_script(self, args: dict, agent: str, ring: int) -> str:
        """Run a git-tracked, unmodified tools/ or app/ script under the
        dedicated LaForgeTrusted account (repo+DB write, subprocess OK, no
        audit hook). Trust gate = the file is committed AND clean vs HEAD,
        i.e. reviewed code only. Ad-hoc / agent code stays sandboxed via
        action=python. See docs/sandbox_user_plan.md."""
        import asyncio as _aio
        import os as _os
        import subprocess as _sp
        import sys as _s
        from pathlib import Path as _P

        if ring is not None and ring > 2:
            return f"ERR: trusted_script: reserve ring<=2 (ring={ring})"
        logger.info("[trusted_script] keys=%s script_args=%r", sorted(args.keys()), args.get("script_args"))

        rel = str(args.get("path", "")).strip()
        if not rel:
            return "ERR: trusted_script: 'path' requis (relatif au repo, sous tools/ ou app/)"

        root = _P(self.root).resolve()
        target = (root / rel).resolve()
        allowed = (root / "tools", root / "app")
        if not any(target == d or str(target).startswith(str(d) + _os.sep) for d in allowed):
            return f"ERR: trusted_script: chemin hors tools/ ou app/ : {rel}"
        if target.suffix != ".py" or not target.is_file():
            return f"ERR: trusted_script: script .py introuvable : {rel}"

        relg = str(target.relative_to(root)).replace("\\", "/")

        def _git(*cmd):
            # encoding + errors EXPLICITES. `text=True` seul décode avec l'encodage
            # préféré du process, et le hub tourne sous PYTHONUTF8=1 -> UTF-8 STRICT.
            # Or git écrit ses messages dans la locale du système (cp1252 en FR) : un
            # seul accent lève UnicodeDecodeError DANS LE THREAD LECTEUR de subprocess.
            # Le trusted_script réussit quand même (exit 0) — c'est ce qui rend le
            # défaut pernicieux : traceback parasite, et une sortie git pourrait être
            # PERDUE sans qu'on le voie. Mesuré 2026-07-29 : octet 0x82, position 13.
            return _sp.run(
                ["git", "-C", str(root), *cmd],
                capture_output=True, text=True, timeout=30,
                encoding="utf-8", errors="replace",
            )

        if _git("ls-files", "--error-unmatch", relg).returncode != 0:
            return (
                f"ERR: trusted_script: '{relg}' non suivi par git -- commit d'abord (privilege = code revu uniquement)"
            )
        if _git("diff", "--quiet", "HEAD", "--", relg).returncode != 0:
            return (
                f"ERR: trusted_script: '{relg}' modifie vs HEAD -- commit "
                f"les changements (execute = exactement le code revu)"
            )

        extra = _extra_args_trusted_script(args)
        try:
            script_sha_avant = hashlib.sha256(target.read_bytes()).hexdigest()
        except OSError as exc:
            return f"ERR: trusted_script: lecture impossible ({type(exc).__name__}: {exc})"
        contenu_avant = {"path": relg, "script_sha256": script_sha_avant, "script_args": list(extra)}
        sha_accord_avant = sha256_canonique_rfc8785(contenu_avant)

        if args.get("accord_id") is not None:
            ok_acc, motif_acc = verifier_et_consommer_accord_patch(
                args.get("accord_id"), _session_courante(agent, args), "run:trusted_script",
                contenu_avant, consommer=True,
            )
            if not ok_acc:
                return f"ERR: trusted_script: {motif_acc}"

        _s.path.insert(0, str(root / "app"))
        from nokido_agent.app.forge_sandbox_exec import profil_requis, spawn_as_trusted, trusted_ready

        ok, why = trusted_ready()
        if not ok:
            return f"ERR: trusted_script: compte LaForgeTrusted indispo -- {why}"

        # Anti-TOCTOU : le script ne doit pas avoir change entre validation/accord et lancement.
        try:
            script_sha_apres = hashlib.sha256(target.read_bytes()).hexdigest()
        except OSError as exc:
            return f"ERR: trusted_script: relecture impossible ({type(exc).__name__}: {exc})"
        sha_accord_apres = sha256_canonique_rfc8785(
            {"path": relg, "script_sha256": script_sha_apres, "script_args": list(extra)}
        )
        if not hmac.compare_digest(sha_accord_avant, sha_accord_apres):
            return "ERR: trusted_script: REFUS : script modifie apres validation/accord (sha256 RFC 8785 diverge)"

        argstr = " ".join(f'"{a}"' for a in extra)
        cmd = f'"{_s.executable}" "{target}" {argstr}'.strip()
        timeout = max(5, min(int(args.get("timeout", 120)), 3600))

        # 18/11 (GO owner) : provenance de l'appelant authentifie, meme patron que HUB_SHELL / HUB_JOB ; appelant non
        # identifiable -> rien pose (UNKNOWN). Preuve du trou : reconciliation cf9ac8859 notee GIT:user|RECONCILE.
        _ag = (agent or "").strip().upper()
        _prov = {"LAFORGE_AGENT": _ag, "LAFORGE_AGENT_CHANNEL": "HUB_TRUSTED"} if _ag else None
        loop = _aio.get_event_loop()
        try:
            # 08/12 (choix owner) : profil du compte charge pour la seule liste blanche (trousseau err 1312, DPAPI err 2).
            _opt = {"charger_profil": True} if profil_requis(str(target)) else {}   # appel inchange hors liste
            r = await loop.run_in_executor(None, lambda: spawn_as_trusted(cmd, timeout=timeout, env_extra=_prov, **_opt))
        except Exception as exc:  # noqa: BLE001
            return f"ERR: trusted_script: {type(exc).__name__}: {exc}"
        logger.info(
            "[trusted_script] %s ran %s exit=%s timed_out=%s", agent, relg, r.get("exit_code"), r.get("timed_out")
        )
        return (
            f"[trusted_script {relg} exit={r.get('exit_code')} "
            f"timed_out={r.get('timed_out')} user={r.get('sandbox_user')}]\n"
            + (r.get("stdout") or "")
            + (r.get("stderr") or "")
        )

    async def handle_run(self, args: dict, agent: str, ring: int) -> str:
        """P1 levier 2 (GO owner 22/10) : la sortie est bornee A L'ENTREE pour les seuls agents LLM (liste blanche,
        app/forge_run_sortie.py) -- tete + fin + chemin du fichier complet caviarde ; demons internes intacts."""
        if args.get("action") in ("python", "shell"):
            from nokido_agent.app.forge_resource_manager import refus_synchrone_lourd
            _refus = refus_synchrone_lourd(args)
            if _refus:
                return _refus
        res = await self._handle_run_brut(args, agent, ring)
        try:
            from nokido_agent.app.forge_run_sortie import borner
            return borner(res, agent, args)
        except Exception:  # noqa: BLE001 -- muet-ok : borne indisponible = sortie rendue entiere (jamais de perte)
            return res

    @staticmethod
    def _valider_args_integrer(args: dict, agent: str, ring: int, depot: Path) -> tuple[dict | None, str | None]:
        """Liste blanche stricte pour run action=integrer (jamais de commande libre)."""
        cles_ok = frozenset({
            "action", "mode", "sha", "base", "sauvegarde", "fichiers", "tests",
            "sujet", "agent", "apply", "allow_critical", "task_id", "attempt",
            "timeout", "accord_id", "explanation", "_meta", "_provenance", "_tache",
        })
        # 23/11 : le pont OAuth injecte ses metadonnees `_br_*` (agent, horodatage) dans chaque appel ; le premier
        # usage reel etait refuse. Seules ces cles-la sont tolerees (NR test_integrer_meta_pont_oauth_nr).
        inconnues = sorted(k for k in set(args.keys()) - cles_ok if not str(k).startswith("_br_"))
        if inconnues:
            return None, "REFUS : argument(s) hors liste blanche : %s" % ", ".join(inconnues)
        try:
            ring_val = int(ring)
        except (TypeError, ValueError):
            return None, "SECURITY: ring invalide pour run action=integrer"
        if ring_val > 1:
            return None, f"SECURITY: run action=integrer reserve au ring <= 1 (ring={ring_val})"

        # 23/11 : le schema MCP en cache d'un client peut ne pas declarer ces champs -> la valeur arrive en CHAINE.
        # Seules "true"/"false" EXACTES (casse ignoree) sont converties ; tout le reste reste refuse.
        def _bool_strict(v):
            if isinstance(v, bool):
                return v
            if isinstance(v, str) and v.strip().lower() in ("true", "false"):
                return v.strip().lower() == "true"
            return None

        allow_critical = _bool_strict(args.get("allow_critical", False))
        if allow_critical is None:
            return None, "REFUS : allow_critical doit etre un booleen"
        # 25/11 (choix owner « elicitation » + repli tray, NR test_integrer_critique_elicitation_nr /
        # test_integrer_critique_repli_tray_nr) : ring 1 + allow_critical exige l'accord de l'owner par elicitation
        # MCP (confirmer_owner) ; si INDISPONIBLE, repli sur decision Oui/Non au tray ; REFUSE reste un refus sec.
        # Ring > 1 : refuse plus haut.

        mode = args.get("mode", "reconcilier")
        if mode not in ("reconcilier", "reconcilier_sauvegarde", "verifier_livraison"):
            return None, f"REFUS : mode hors liste blanche ({mode!r})"

        apply = _bool_strict(args.get("apply", True))
        if apply is None:
            return None, "REFUS : apply doit etre un booleen"

        # 23/11 : `tests`/`fichiers` peuvent arriver en CHAINE JSON (schema en cache du client) : on n'accepte qu'une
        # chaine qui se decode en liste de chaines ; tout autre contenu reste refuse par les controles qui suivent.
        def _liste_stricte(v):
            if isinstance(v, str):
                try:
                    import json as _json_l
                    d = _json_l.loads(v)
                except ValueError:
                    return v
                if isinstance(d, list) and all(isinstance(x, str) for x in d):
                    return d
            return v

        tests_raw = _liste_stricte(args.get("tests"))
        if not isinstance(tests_raw, list) or not tests_raw:
            return None, "REFUS : tests obligatoire et non vide (une liste vide jouerait toute la suite)"
        tests_dir = (depot / "tests").resolve()
        re_test = re.compile(
            r"^tests/(?:[A-Za-z0-9_][A-Za-z0-9_.-]*/)*(?:test_[A-Za-z0-9_.-]+|[A-Za-z0-9_.-]+_test)\.py(?:::[A-Za-z0-9_.-]+)*$"
        )
        tests_valides: list[str] = []
        for item in tests_raw:
            if not isinstance(item, str) or not item or len(item) > 240:
                return None, f"REFUS : test invalide ({item!r})"
            norm = item.replace("\\", "/")
            while norm.startswith("./"):
                norm = norm[2:]
            if not re_test.match(norm):
                return None, f"REFUS : test doit matcher ^tests/.../(test_*.py|*_test.py) ({item!r})"
            test_file = norm.split("::", 1)[0]
            if any(not seg or seg in (".", "..") or seg.startswith((".", "-")) for seg in test_file.split("/")):
                return None, f"REFUS : chemin de test interdit ({item!r})"
            try:
                resolved = (depot / test_file).resolve()
                if resolved == tests_dir or not resolved.is_relative_to(tests_dir):
                    return None, f"REFUS : test hors repertoire tests/ ({item!r})"
                if resolved.exists() and not resolved.is_file():
                    return None, f"REFUS : cible test doit etre un fichier .py ({item!r})"
            except OSError:
                return None, f"REFUS : chemin de test non resolu ({item!r})"
            tests_valides.append(norm)

        fichiers_raw = _liste_stricte(args.get("fichiers"))
        if not isinstance(fichiers_raw, list) or not fichiers_raw:
            return None, "REFUS : fichiers obligatoire et non vide"
        re_rel = re.compile(r"^[A-Za-z0-9_./+@-]+$")
        fichiers_valides: list[str] = []
        for item in fichiers_raw:
            if not isinstance(item, str) or not item or len(item) > 240:
                return None, f"REFUS : chemin de fichier invalide ({item!r})"
            norm = item.replace("\\", "/")
            while norm.startswith("./"):
                norm = norm[2:]
            if (not norm or norm.startswith(("/", "-")) or ":" in norm
                    or any(not seg or seg in (".", "..") or seg.startswith("-") for seg in norm.split("/"))
                    or not re_rel.match(norm)):
                return None, f"REFUS : fichier hors liste blanche ({item!r})"
            try:
                if not (depot / norm).resolve().is_relative_to(depot):
                    return None, f"REFUS : fichier hors depot ({item!r})"
            except OSError:
                return None, f"REFUS : chemin de fichier non resolu ({item!r})"
            fichiers_valides.append(norm)

        re_sha = re.compile(r"^[0-9a-f]{7,40}$")
        sha = args.get("sha")
        base = args.get("base")
        sauvegarde = args.get("sauvegarde")
        if mode in ("reconcilier", "verifier_livraison"):
            if not isinstance(sha, str) or not re_sha.match(sha):
                return None, f"REFUS : sha invalide (attendu 7-40 hex minuscules, recu {sha!r})"
        elif sha is not None:
            return None, "REFUS : sha interdit en mode reconcilier_sauvegarde"

        if mode == "verifier_livraison":
            if not isinstance(base, str) or not re_sha.match(base):
                return None, f"REFUS : base invalide pour verifier_livraison ({base!r})"
        elif base is not None:
            return None, "REFUS : base reserve au mode verifier_livraison"

        sauv_norm = None
        if mode == "reconcilier_sauvegarde":
            if not isinstance(sauvegarde, str) or not sauvegarde:
                return None, "REFUS : sauvegarde obligatoire en mode reconcilier_sauvegarde"
            sauv_norm = sauvegarde.replace("\\", "/")
            while sauv_norm.startswith("./"):
                sauv_norm = sauv_norm[2:]
            if (not sauv_norm.startswith("sandbox/sauvegardes_executeurs/")
                    or ".." in sauv_norm.split("/") or not re_rel.match(sauv_norm)):
                return None, f"REFUS : dossier sauvegarde hors whitelist ({sauvegarde!r})"
            sauv_root = (depot / "sandbox" / "sauvegardes_executeurs").resolve()
            if not (depot / sauv_norm).resolve().is_relative_to(sauv_root):
                return None, f"REFUS : sauvegarde hors sandbox/sauvegardes_executeurs ({sauvegarde!r})"
        elif sauvegarde is not None:
            return None, "REFUS : sauvegarde reserve au mode reconcilier_sauvegarde"

        sujet = args.get("sujet", "")
        if not isinstance(sujet, str) or len(sujet) > 120:
            return None, "REFUS : sujet doit etre une chaine <= 120 caracteres"
        if sujet.startswith("-") or any(ord(ch) < 32 for ch in sujet):
            return None, "REFUS : sujet contient un caractere de controle ou un tiret initial"
        if any(ch in "&|;<>^%!`$" for ch in sujet):
            return None, "REFUS : sujet contient un caractere special interdit"

        agent_val = str(args.get("agent") if args.get("agent") is not None else (agent or "hub")).strip()
        if not re.match(r"^[A-Za-z0-9_.-]{1,64}$", agent_val) or agent_val.startswith("-"):
            return None, f"REFUS : identifiant agent invalide ({agent_val!r})"

        task_id = str(args.get("task_id", "") or "").strip()
        if task_id and (not re.match(r"^[A-Za-z0-9_.-]{1,80}$", task_id) or task_id.startswith("-")):
            return None, f"REFUS : task_id invalide ({task_id!r})"
        try:
            attempt = int(args.get("attempt", 1))
            timeout = int(args.get("timeout", 600))
        except (TypeError, ValueError):
            return None, "REFUS : attempt/timeout doit etre un entier"
        if attempt < 1 or attempt > 100 or timeout < 10 or timeout > 1800:
            return None, "REFUS : attempt (1..100) ou timeout (10..1800) hors bornes"

        accord_id = args.get("accord_id")
        if accord_id is not None:
            if not isinstance(accord_id, str) or not re.match(r"^[A-Za-z0-9_-]{8,80}$", accord_id):
                return None, f"REFUS : accord_id invalide ({accord_id!r})"

        return {
            "mode": mode, "sha": sha, "base": base, "sauvegarde": sauv_norm,
            "fichiers": fichiers_valides, "tests": tests_valides, "sujet": sujet,
            "agent": agent_val, "apply": apply, "allow_critical": allow_critical,
            "task_id": task_id, "attempt": attempt, "timeout": timeout,
            "accord_id": accord_id,
        }, None

    @staticmethod
    def _dossier_sortie_integrer(depot: Path) -> Path:
        """23/11 : la sortie de forge_merge_gate (lance sous le compte OWNER) vivait dans le temp du hub (LocalSystem),
        non ecrivable par l'owner -> rc=1 sans JSON. Dossier unique sous <depot>/sandbox/workspace/integrer."""
        import uuid as _uuid_i
        d = Path(depot) / "sandbox" / "workspace" / "integrer" / _uuid_i.uuid4().hex[:12]
        d.mkdir(parents=True, exist_ok=True)
        return d

    async def _handle_integrer(self, args: dict, agent: str, ring: int) -> str:
        """Voie hub sous compte owner pour tools/forge_merge_gate.py (consigne 23/11)."""
        import subprocess
        import sys
        import tempfile

        depot = Path(self.root).resolve()
        val, err = self._valider_args_integrer(args, agent, ring, depot)
        if err:
            return json.dumps({"applique": False, "decision": err}, ensure_ascii=False)
        # Accord lie au patch : (session, outil, sha256 RFC 8785 du contenu), usage unique.
        session_int = _session_courante(agent, args)
        # 13/12 (coagulation sev=high, lag 3652 ms, pile logs/loop_lag.log) : les git de l'empreinte canonique
        # tournaient SUR la boucle du hub. Hors boucle, comme le reste de cette fonction.
        # NR tests/nr/test_integrer_hors_boucle_nr.py
        contenu_avant = await asyncio.to_thread(_contenu_canonique_integrer, val, depot, args)
        sha_avant = sha256_canonique_rfc8785(contenu_avant)
        accord_fourni = val.get("accord_id")
        if accord_fourni is not None:
            ok_acc, motif_acc = verifier_et_consommer_accord_patch(
                accord_fourni, session_int, "run:integrer", contenu_avant, consommer=True
            )
            if not ok_acc:
                return json.dumps({"applique": False, "sha256": sha_avant, "decision": motif_acc},
                                  ensure_ascii=False)
        if val.get("allow_critical") and int(ring) != 0 and accord_fourni is None:
            # Derogation CRITICAL_FILE hors ring 0 : l'owner la confirme LUI-MEME (dialogue MCP), le modele ne
            # remplit pas le formulaire. Si INDISPONIBLE (ex. sans Mcp-Session-Id), repli sur decision Oui/Non
            # au tray (`integrer-critique`) ; REFUSE / ANNULE / EXPIRE = refus sec, rien n'est fait.
            from nokido_agent.app import forge_mcp_elicitation as _eli
            _ref_aff = val.get("sha") or val.get("sauvegarde") or args.get("sha")
            _r = await _eli.confirmer_owner(
                "integrer %s (fichier(s) CRITIQUE(S)) par forge_merge_gate, pour %s"
                % (_ref_aff, args.get("agent") or agent),
                "fichiers : %s\ntests : %s\nsha256 (RFC 8785) : %s"
                % (", ".join(map(str, args.get("fichiers") or [])),
                   ", ".join(map(str, args.get("tests") or [])), sha_avant))
            _etat = (_r or {}).get("etat")
            if _etat == _eli.INDISPONIBLE:
                if val.get("apply", True) is False:
                    return json.dumps({
                        "applique": False, "elicitation": _r,
                        "decision": "REFUS : repli tray reserve a apply=True (INDISPONIBLE)",
                    }, ensure_ascii=False, default=str)
                from nokido_agent.app import forge_ordres_bureau as _ob
                _dep = _ob.deposer_integrer_critique(
                    agent,
                    sha=val.get("sha") if "sha" in val else args.get("sha"),
                    fichiers=val.get("fichiers") if "fichiers" in val else args.get("fichiers"),
                    tests=val.get("tests") if "tests" in val else args.get("tests"),
                    sujet=val.get("sujet", ""),
                    agent=val.get("agent") or args.get("agent") or agent,
                    mode=val.get("mode", "reconcilier"),
                    sauvegarde=val.get("sauvegarde"),
                    depot=depot,
                )
                if _dep.get("etat") == _ob.DEPOSE:
                    return json.dumps({
                        "applique": False,
                        "decision": "EN_ATTENTE_TRAY",
                        "ordre": _dep["ordre"],
                        "elicitation": _r,
                        "note": _dep.get("note", ""),
                    }, ensure_ascii=False, default=str)
                return json.dumps({
                    "applique": False, "elicitation": _r,
                    "decision": "REFUS : depot tray impossible (%s)" % (_dep.get("raison") or _dep.get("etat")),
                }, ensure_ascii=False, default=str)
            if _etat != _eli.ACCEPTE:
                return json.dumps({"applique": False, "elicitation": _r,
                                   "decision": "REFUS : derogation critique non confirmee par l'owner (%s)"
                                               % _etat}, ensure_ascii=False, default=str)
            # Anti-TOCTOU pendant l'elicitation : le patch courant doit avoir le sha256 approuve.
            sha_apres = sha256_canonique_rfc8785(
                await asyncio.to_thread(_contenu_canonique_integrer, val, depot, args))
            if not hmac.compare_digest(sha_avant, sha_apres):
                return json.dumps({
                    "applique": False, "elicitation": _r,
                    "sha256_accord": sha_avant, "sha256_actuel": sha_apres,
                    "decision": "REFUS : patch/contenu modifie apres accord (sha256 RFC 8785 diverge)",
                }, ensure_ascii=False, default=str)

        gate_script = (Path(__file__).resolve().parent.parent / "tools" / "forge_merge_gate.py").resolve()

        def _rev_parse_head() -> tuple[int, str]:
            p = subprocess.run(
                ["git", "-C", str(depot), "rev-parse", "--verify", "HEAD^{commit}"],
                capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace",
            )
            return p.returncode, (p.stdout or "").strip()

        rc_before, head_before = await asyncio.to_thread(_rev_parse_head)

        from nokido_agent.app.forge_sandbox_exec import run_argv_as_owner

        with __import__("contextlib").nullcontext(str(self._dossier_sortie_integrer(depot))) as tmp_dir:
            sortie_path = Path(tmp_dir) / "resultat.json"
            argv = [sys.executable, str(gate_script), "--depot", str(depot), "--agent", val["agent"]]
            if val["mode"] == "verifier_livraison":
                argv.extend([
                    "--verifier-livraison",
                    "--commit", val["sha"],
                    "--base", val["base"],
                    "--attempt", str(val["attempt"]),
                    "--timeout", str(val["timeout"]),
                ])
                if val["task_id"]:
                    argv.extend(["--task-id", val["task_id"]])
            else:
                if val["mode"] == "reconcilier_sauvegarde":
                    argv.extend(["--sauvegarde", val["sauvegarde"]])
                else:
                    argv.extend(["--commit", val["sha"]])
                if val["sujet"]:
                    argv.extend(["--sujet", val["sujet"]])
                if val["apply"]:
                    argv.append("--apply")
                if val["allow_critical"]:
                    argv.append("--allow-critical")
            argv.append("--fichiers")
            argv.extend(val["fichiers"])
            argv.append("--tests")
            argv.extend(val["tests"])
            argv.extend(["--sortie", str(sortie_path)])

            try:
                exec_res = await asyncio.to_thread(
                    run_argv_as_owner, argv, timeout=float(val["timeout"]), cwd=str(depot)
                )
            except Exception as exc:  # noqa: BLE001
                return json.dumps({
                    "applique": False,
                    "decision": f"ABANDON : execution owner impossible ({type(exc).__name__}: {exc})",
                }, ensure_ascii=False)

            data: dict[str, Any] = {}
            if sortie_path.is_file():
                try:
                    loaded = json.loads(sortie_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        data = loaded
                except (OSError, ValueError):
                    data = {}

        if not data:
            return json.dumps({
                "applique": False,
                "decision": (
                    f"ABANDON : aucune sortie JSON de forge_merge_gate "
                    f"(rc={exec_res.get('rc')}, timed_out={exec_res.get('timed_out')})"
                ),
            }, ensure_ascii=False)

        if val["mode"] in ("reconcilier", "reconcilier_sauvegarde"):
            if data.get("applique") is True:
                rc_after, head_after = await asyncio.to_thread(_rev_parse_head)
                if rc_after != 0 or not head_after or (rc_before == 0 and head_after == head_before):
                    data["applique"] = False
                    data["decision"] = "ECHEC_VERIFICATION : commit d'integration non confirme par git rev-parse HEAD"
                else:
                    data["commit_sha"] = head_after
            data.setdefault("applique", False)
        return json.dumps(data, ensure_ascii=False)

    @staticmethod
    def _valider_args_gordon(args: dict, ring: int) -> tuple[dict | None, str | None]:
        """Liste blanche stricte pour run action=gordon (jamais de commande libre ni de drapeau CLI)."""
        cles_ok = frozenset({
            "action", "question", "timeout", "explanation", "_meta", "_provenance", "_tache",
        })
        inconnues = sorted(k for k in set(args.keys()) - cles_ok if not str(k).startswith("_br_"))
        if inconnues:
            return None, "REFUS : argument(s) hors liste blanche : %s" % ", ".join(inconnues)
        try:
            ring_val = int(ring)
        except (TypeError, ValueError):
            return None, "SECURITY: ring invalide pour run action=gordon"
        if ring_val > 1:
            return None, f"SECURITY: run action=gordon reserve au ring <= 1 (ring={ring_val})"

        question_raw = args.get("question")
        if not isinstance(question_raw, str):
            return None, "REFUS : question obligatoire (chaine non vide)"
        question = question_raw.strip()
        if not question or len(question) > 1000:
            return None, "REFUS : question doit etre une chaine non vide <= 1000 caracteres"
        if question.startswith("-") or any(ord(ch) < 32 for ch in question):
            return None, "REFUS : question contient un caractere de controle ou un tiret initial"
        if any(ch in "&|;<>^%!`$" for ch in question):
            return None, "REFUS : question contient un caractere special interdit"

        raw_timeout = args.get("timeout", 150)
        if isinstance(raw_timeout, bool):
            return None, "REFUS : timeout doit etre un entier"
        try:
            timeout = int(raw_timeout)
        except (TypeError, ValueError):
            return None, "REFUS : timeout doit etre un entier"
        if timeout < 10 or timeout > 300:
            return None, "REFUS : timeout hors bornes (10..300 s)"

        return {"question": question, "timeout": timeout}, None

    async def _handle_gordon(self, args: dict, agent: str, ring: int) -> str:
        """Voie hub sous session owner pour tools/forge_gordon.py apres elicitation (decision owner 25/11)."""
        import sys

        val, err = self._valider_args_gordon(args, ring)
        if err:
            return json.dumps({"verdict": "REFUS_VALIDATION", "motif": err}, ensure_ascii=False)

        # Tout appel Gordon sous session owner exige l'accord explicite de l'owner (elicitation MCP).
        # Tout etat autre que ACCEPTE (REFUSE, ANNULE, EXPIRE, INDISPONIBLE) = rien n'est lance.
        from nokido_agent.app import forge_mcp_elicitation as _eli
        _r = await _eli.confirmer_owner("consulter Gordon (lecture seule)", val["question"])
        if (_r or {}).get("etat") == _eli.INDISPONIBLE:
            # 07/12 (owner « Oui, repli tray » ; NR test_gordon_repli_tray_nr) : client hors liste blanche MRTR ->
            # decision Oui/Non AU TRAY, question exacte scellee ; rien n'est lance avant le Oui (patron moltbook)
            from nokido_agent.app import forge_ordres_bureau as _ob_g
            _dep = _ob_g.deposer_gordon_consulter(val["question"], val["timeout"], agent)
            return json.dumps({"verdict": "EN_ATTENTE_TRAY", "ordre": _dep.get("id"), "elicitation": _r,
                               "note": "fenetre Oui/Non au tray ; l'issue est notifiee au demandeur "
                                       "(REQUESTED != ACHIEVED)"}, ensure_ascii=False, default=str)
        if (_r or {}).get("etat") != _eli.ACCEPTE:
            return json.dumps({
                "verdict": "REFUS_ELICITATION",
                "elicitation": _r,
                "motif": "REFUS : consultation Gordon non confirmee par l'owner (%s)" % (_r or {}).get("etat"),
            }, ensure_ascii=False, default=str)

        depot = Path(self.root).resolve()
        try:
            from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON as _py
        except Exception:  # noqa: BLE001 — repli sur l'interpreteur courant du hub
            _py = sys.executable
        gordon_script = (Path(__file__).resolve().parent.parent / "tools" / "forge_gordon.py").resolve()
        argv = [str(_py), str(gordon_script), val["question"]]

        from nokido_agent.app.forge_sandbox_exec import run_argv_as_owner

        try:
            exec_res = await asyncio.to_thread(
                run_argv_as_owner, argv, timeout=float(val["timeout"]), cwd=str(depot), capture_output=True
            )
        except Exception as exc:  # noqa: BLE001
            return json.dumps({
                "verdict": "INDISPONIBLE",
                "motif": f"execution owner impossible ({type(exc).__name__}: {exc})",
            }, ensure_ascii=False)

        if exec_res.get("timed_out"):
            return json.dumps({
                "verdict": "TIMEOUT",
                "motif": f"forge_gordon depasse le delai ({val['timeout']} s)",
            }, ensure_ascii=False)

        raw_out = (exec_res.get("stdout") or "").strip()
        if raw_out:
            try:
                loaded = json.loads(raw_out)
                if isinstance(loaded, dict):
                    return raw_out
            except ValueError:  # muet-ok : sortie non JSON -> le verdict ECHEC est rendu juste en dessous
                pass

        return json.dumps({
            "verdict": "ECHEC",
            "rc": exec_res.get("rc"),
            "timed_out": bool(exec_res.get("timed_out")),
            "motif": ((exec_res.get("stderr") or raw_out or "aucune sortie JSON de forge_gordon")[-300:]),
        }, ensure_ascii=False)

    _WOLFRAM_JETONS_MATH = frozenset({
        # Constantes usuelles
        "pi", "inf", "infinity", "infty", "oo", "euler", "gamma", "phi", "tau", "true", "false",
        # Fonctions mathematiques standard
        "sin", "cos", "tan", "cot", "sec", "csc",
        "asin", "acos", "atan", "atan2", "arcsin", "arccos", "arctan",
        "sinh", "cosh", "tanh", "coth", "asinh", "acosh", "atanh", "arcsinh", "arccosh", "arctanh",
        "exp", "log", "ln", "log2", "log10", "sqrt", "cbrt", "abs", "sign", "sgn",
        "floor", "ceil", "ceiling", "round", "trunc", "mod", "rem", "div",
        "gcd", "lcm", "min", "max", "pow", "factorial", "binomial", "binom", "choose", "comb", "perm",
        "beta", "zeta", "erf", "erfc", "lambertw", "polylog", "harmonic", "fibonacci", "fib",
        "catalan", "prime", "isprime", "totient", "eulerphi", "mu", "mobius", "sigma", "divisors",
        "re", "im", "arg", "conj", "conjugate", "det", "tr", "trace", "rank", "norm", "dot", "cross",
        "bitand", "bitor", "bitxor", "bitnot", "bitshift", "popcount", "isqrt",
        # Mots-cles de requete mathematique
        "integrate", "integral", "diff", "differentiate", "derivative",
        "sum", "summation", "prod", "product",
        "limit", "lim", "series", "taylor", "asymptotic", "asymptotics",
        "solve", "nsolve", "reduce", "simplify", "fullsimplify", "expand", "factor", "collect",
        "apart", "together", "cancel", "evaluate", "eval", "compute", "calculate", "find",
        "roots", "root", "zeros", "extremum", "extrema", "minimize", "maximize", "sup",
        "recurrence", "rsolve", "dsolve", "ode",
        "for", "from", "to", "as", "with", "where", "when", "over", "in", "of", "by", "at",
        "and", "or", "not", "if", "then", "modulo", "equals", "equal", "bound", "upper", "lower",
        "order", "big", "theta", "omega", "approaches", "tends", "real", "integer", "integers",
        "positive", "negative", "all", "exact", "numeric", "numerical", "value",
    })
    _RE_WOLFRAM_JETON = re.compile(
        r"\s+"
        r"|(?P<num>0[xX][0-9a-fA-F]+|0[bB][01]+|(?:\d+\.\d+|\d+)(?:[eE][+-]?\d+)?)"
        r"|(?P<id>[A-Za-z][A-Za-z0-9_]*)"
        r"|(?P<op>->|<=|>=|==|!=|\*\*|<<|>>|//|[+\-*/^%=<>(),\[\]{}|&~!π∞≤≥≠×÷−√∑∫→])"
        r"|(?P<bad>.)"
    )

    @classmethod
    def _valider_grammaire_wolfram(cls, question: str) -> str | None:
        """Liste blanche grammaticale mathematique pure. Rend None si valide, sinon le motif de refus."""
        if any(s in question for s in ("\\", "://", "..", "_", ";", ":", '"', "'", "`", "$", "@", "#", "?")):
            return "caractere ou motif hors expression mathematique pure"
        a_jeton = False
        for m in cls._RE_WOLFRAM_JETON.finditer(question):
            k = m.lastgroup
            if k is None:
                continue
            a_jeton = True
            if k == "bad":
                return f"caractere hors liste blanche ({m.group(0)!r})"
            if k == "id":
                tok = m.group(0)
                if len(tok) > 1 and tok.lower() not in cls._WOLFRAM_JETONS_MATH:
                    return f"jeton hors liste blanche math ({tok!r})"
        if not a_jeton:
            return "expression vide"
        return None

    @classmethod
    def _valider_args_wolfram(cls, args: dict, ring: int) -> tuple[dict | None, str | None, str | None]:
        """Liste blanche stricte pour run action=wolfram. Rend (val, err, code_refus)."""
        cles_ok = frozenset({
            "action", "question", "network", "timeout", "explanation", "_meta", "_provenance", "_tache",
        })
        inconnues = sorted(k for k in set(args.keys()) - cles_ok if not str(k).startswith("_br_"))
        if inconnues:
            return None, "REFUS : argument(s) hors liste blanche : %s" % ", ".join(inconnues), "ILLISIBLE_REFUS_LOCAL"
        try:
            ring_val = int(ring)
        except (TypeError, ValueError):
            return None, "SECURITY: ring invalide pour run action=wolfram", "SECURITY"
        if ring_val > 2:
            return None, f"SECURITY: run action=wolfram reserve au ring <= 2 (ring={ring_val})", "SECURITY"

        raw_net = args.get("network", False)
        if isinstance(raw_net, bool):
            network_ok = raw_net
        elif isinstance(raw_net, str) and raw_net.strip().lower() in ("true", "false"):
            network_ok = raw_net.strip().lower() == "true"
        else:
            return None, "REFUS : network doit etre un booleen (seul levier d'egress)", "ILLISIBLE_API"
        if not network_ok:
            return None, "REFUS : egress reseau gouverne requis (network=true)", "ILLISIBLE_API"

        question_raw = args.get("question")
        if not isinstance(question_raw, str):
            return None, "REFUS : question obligatoire (chaine non vide)", "ILLISIBLE_REFUS_LOCAL"
        question = question_raw.strip()
        if not question or len(question) > 1000:
            return None, "REFUS : question doit etre une chaine non vide <= 1000 caracteres", "ILLISIBLE_REFUS_LOCAL"
        if any(ord(ch) < 32 for ch in question):
            return None, "REFUS : question contient un caractere de controle", "ILLISIBLE_REFUS_LOCAL"

        motif_gram = cls._valider_grammaire_wolfram(question)
        if motif_gram:
            return None, f"ILLISIBLE_REFUS_LOCAL : {motif_gram}", "ILLISIBLE_REFUS_LOCAL"

        raw_timeout = args.get("timeout", 30)
        if isinstance(raw_timeout, bool):
            return None, "REFUS : timeout doit etre un nombre", "ILLISIBLE_REFUS_LOCAL"
        try:
            timeout = float(raw_timeout)
        except (TypeError, ValueError):
            return None, "REFUS : timeout doit etre un nombre", "ILLISIBLE_REFUS_LOCAL"
        if timeout < 1 or timeout > 120:
            return None, "REFUS : timeout hors bornes (1..120 s)", "ILLISIBLE_REFUS_LOCAL"

        return {"question": question, "timeout": timeout, "network": True}, None, None

    @classmethod
    def _valider_args_moltbook(cls, args: dict, ring: int) -> tuple[dict | None, str | None]:
        """Liste blanche stricte pour run action=moltbook (lecture seule). Rend (val, err)."""
        cles_ok = frozenset({"action", "operation", "post_id", "question", "network", "timeout", "explanation",
                             "titre", "contenu", "submolt", "brouillon", "sha", "parent_id", "_meta", "_provenance",
                             "_tache"})
        inconnues = sorted(k for k in set(args.keys()) - cles_ok if not str(k).startswith("_br_"))
        if inconnues:
            return None, "REFUS : argument(s) hors liste blanche : %s" % ", ".join(inconnues)
        try:
            if int(ring) > 2:
                return None, "SECURITY: run action=moltbook reserve au ring <= 2 (ring=%s)" % ring
        except (TypeError, ValueError):
            return None, "SECURITY: ring invalide pour run action=moltbook"
        op = str(args.get("operation") or "")
        if op == "publier":  # 07/12 choix owner « Hub + defi par LLM » (NR test_moltbook_publier_hub_nr)
            import re as _re_p
            if int(ring) > 1:
                return None, "SECURITY: publication Moltbook reservee au ring <= 1 (ring=%s)" % ring
            net_p = args.get("network", False)
            if not (net_p is True or (isinstance(net_p, str) and net_p.strip().lower() == "true")):
                return None, "REFUS : egress reseau gouverne requis (network=true)"
            bid, sha = str(args.get("brouillon") or ""), str(args.get("sha") or "").strip().lower()
            if not _re_p.fullmatch(r"mb_\d{14}_[0-9a-f]{6}", bid):
                return None, "REFUS : identifiant de brouillon invalide"
            if not _re_p.fullmatch(r"[0-9a-f]{12}", sha):
                return None, "REFUS : sha attendu = 12 caracteres hexadecimaux (empreinte du brouillon)"
            return {"operation": "publier", "brouillon": bid, "sha12": sha}, None
        if op == "capter":  # 07/12 decision owner « Organe seul lit le brut » (NR test_moltbook_capter_reponses_nr)
            net_c = args.get("network", False)
            if not (net_c is True or (isinstance(net_c, str) and net_c.strip().lower() == "true")):
                return None, "REFUS : egress reseau gouverne requis (network=true)"
            return {"operation": "capter"}, None
        if op.startswith("preparer_"):  # 06/12 ecritures gouvernees : preparation SANS envoi, publication = owner
            # 07/12 (NR test_moltbook_hub_reponse_dans_le_fil_nr) : parent_id = reponse DANS le fil, UUID seul
            pid = args.get("parent_id")
            if pid is not None:
                import re as _re_pid
                if not isinstance(pid, str) or not _re_pid.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}",
                                                                      pid.strip().lower()):
                    return None, "REFUS : parent_id attendu = identifiant Moltbook (UUID)"
                pid = pid.strip().lower()
            return {"operation": op, "post_id": args.get("post_id"), "titre": args.get("titre"),
                    "contenu": args.get("contenu"), "submolt": args.get("submolt"), "parent_id": pid}, None
        net = args.get("network", False)
        if not (net is True or (isinstance(net, str) and net.strip().lower() == "true")):
            return None, "REFUS : egress reseau gouverne requis (network=true)"
        try:
            timeout = float(args.get("timeout", 30))
        except (TypeError, ValueError):
            return None, "REFUS : timeout doit etre un nombre"
        if not 1 <= timeout <= 60:
            return None, "REFUS : timeout hors bornes (1..60 s)"
        return {"operation": str(args.get("operation") or ""), "post_id": args.get("post_id"),
                "q": args.get("question"), "timeout": timeout}, None

    async def _moltbook_publier(self, val: dict, agent: str = "?") -> str:
        """07/12 choix owner « Hub + defi par LLM » (decision_moltbook_publication_hub_defi_llm ; NR
        test_moltbook_publier_hub_nr). Brouillon PREPARE et empreinte verifies AVANT de solliciter l'owner ; preuve
        owner = elicitation qui montre le TEXTE EXACT ; seul ACCEPTE lance la CLI sous session owner (gabarit Gordon) :
        `--publier <id> <sha12> --defi-auto` (une tentative, defi par grand modele, coupe-circuit dans la CLI)."""
        import sys as _sys_p

        depot = Path(self.root).resolve()
        f = depot / "sandbox" / "moltbook" / "brouillons" / ("%s.json" % val["brouillon"])
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return json.dumps({"ok": False, "verdict": "REFUS_BROUILLON",
                               "motif": "brouillon absent ou illisible (%s) : rien demande, rien envoye"
                                        % type(exc).__name__}, ensure_ascii=False)
        if d.get("statut") != "PREPARE":
            return json.dumps({"ok": False, "verdict": "REFUS_BROUILLON",
                               "motif": "brouillon deja %s : jamais renvoye" % d.get("statut")}, ensure_ascii=False)
        if not str(d.get("sha256") or "").startswith(val["sha12"]):
            return json.dumps({"ok": False, "verdict": "REFUS_BROUILLON",
                               "motif": "empreinte differente : texte modifie depuis sa preparation"},
                              ensure_ascii=False)
        cible = ("post dans m/%s, titre : %s" % (d.get("submolt"), d.get("titre")) if d.get("type") == "post"
                 else "commentaire sous le post %s" % d.get("post_id"))
        detail = ("%s\nempreinte %s\n\nTEXTE EXACT :\n%s\n\nDefi de verification : resolu par un grand modele, une "
                  "tentative ; delai = INCERTAIN, jamais de renvoi." % (cible, val["sha12"], d.get("contenu")))
        from nokido_agent.app import forge_mcp_elicitation as _eli
        _r = await _eli.confirmer_owner("publier sur Moltbook (compte Nokido)", detail)
        from nokido_agent.app import forge_ordres_bureau as _ob
        if (_r or {}).get("etat") == _eli.ENTREE_REQUISE:
            # 07/12 MRTR (NR test_mrtr_confirmation_owner_nr) : le hub rend input_required ; rien n'est depose ni envoye
            return json.dumps({"ok": False, "verdict": "ENTREE_REQUISE", "note": "accord demande au client (MRTR)"},
                              ensure_ascii=False)
        if (_r or {}).get("etat") == _eli.INDISPONIBLE:
            # 07/12 (choix owner « Ligne maintenant, tray apres » ; NR test_moltbook_publier_tray_nr) : pont sans
            # Mcp-Session-Id -> decision Oui/Non AU TRAY, texte exact montre, parametres scelles ; rien ne part avant.
            _dep = _ob.deposer_moltbook_publier(val["brouillon"], val["sha12"], agent, cible=cible,
                                                texte=str(d.get("contenu") or ""))
            return json.dumps({"ok": False, "verdict": "EN_ATTENTE_TRAY", "ordre": _dep.get("id"),
                               "elicitation": _r, "note": "fenetre Oui/Non au tray ; l'issue est notifiee au "
                                                          "demandeur (REQUESTED != ACHIEVED)"},
                              ensure_ascii=False, default=str)
        if (_r or {}).get("etat") != _eli.ACCEPTE:
            return json.dumps({"ok": False, "verdict": "REFUS_ELICITATION", "elicitation": _r,
                               "motif": "publication non confirmee par l'owner (%s)" % (_r or {}).get("etat")},
                              ensure_ascii=False, default=str)
        res = await asyncio.to_thread(_ob._publier_moltbook_owner, val["brouillon"], val["sha12"])
        return json.dumps(res, ensure_ascii=False, default=str)

    async def _handle_moltbook(self, args: dict, agent: str, ring: int) -> str:
        """Voie hub pour tools/forge_moltbook.py (owner 06/12 : Moltbook se joint par le hub seul ; lecture seule,
        sujet prive fail-closed avant toute recherche sortante). NR tests/nr/test_forge_moltbook_nr.py."""
        import sys as _sys_m

        val, err = self._valider_args_moltbook(args, ring)
        if err:
            return json.dumps({"ok": False, "raison": err, "donnees": ""}, ensure_ascii=False)
        if val["operation"] == "publier":
            return await self._moltbook_publier(val, agent)
        tools_dir = str(Path(self.root).resolve() / "tools")
        if val["operation"] == "capter":
            # reponses tierces rangees en Ring 3 par l'organe ; l'appelant ne recoit que des pointeurs
            if tools_dir not in _sys_m.path:
                _sys_m.path.insert(0, tools_dir)
            _fc = (_sys_m.modules.get("nokido_agent.tools.forge_moltbook")
                   or _sys_m.modules.get("tools.forge_moltbook") or _sys_m.modules.get("forge_moltbook"))
            if _fc is None:
                import tools.forge_moltbook as _fc
            return json.dumps(await asyncio.to_thread(_fc.capter), ensure_ascii=False)
        if tools_dir not in _sys_m.path:
            _sys_m.path.insert(0, tools_dir)
        if val["operation"].startswith("preparer_"):
            _fm = (_sys_m.modules.get("nokido_agent.tools.forge_moltbook")
                   or _sys_m.modules.get("tools.forge_moltbook") or _sys_m.modules.get("forge_moltbook"))
            if _fm is None:
                import tools.forge_moltbook as _fm
            res = await asyncio.to_thread(_fm.preparer, val["operation"][len("preparer_"):], contenu=val["contenu"],
                                          titre=val["titre"], submolt=val["submolt"], post_id=val["post_id"],
                                          parent_id=val.get("parent_id"))
            return json.dumps(res, ensure_ascii=False)
        if val["operation"] == "search":
            try:
                _te = (_sys_m.modules.get("nokido_agent.tools.forge_task_executor")
                       or _sys_m.modules.get("tools.forge_task_executor")
                       or _sys_m.modules.get("forge_task_executor"))
                if _te is None:
                    import tools.forge_task_executor as _te
                motif = _te._declencheur_sujet_prive(str(val["q"] or ""))
            except Exception as exc:  # noqa: BLE001 -- fail-closed avant egress
                return json.dumps({"ok": False, "donnees": "", "raison": "ILLISIBLE_REFUS_LOCAL : controle sujet "
                                   "prive indisponible (%s)" % type(exc).__name__}, ensure_ascii=False)
            if motif:
                return json.dumps({"ok": False, "donnees": "", "raison": "ILLISIBLE_REFUS_LOCAL : sujet prive (%s)"
                                   % motif}, ensure_ascii=False)
        _fm = (_sys_m.modules.get("nokido_agent.tools.forge_moltbook") or _sys_m.modules.get("tools.forge_moltbook")
               or _sys_m.modules.get("forge_moltbook"))
        if _fm is None:
            import tools.forge_moltbook as _fm
        res = await asyncio.to_thread(_fm.lire, val["operation"], post_id=val["post_id"], q=val["q"],
                                      timeout=val["timeout"])
        # 07/12 decision owner « Organe seul lit le brut » (NR test_moltbook_lecture_pointeur_nr) : pointeur seul
        return json.dumps(_fm.ranger_lecture(res), ensure_ascii=False)

    async def _handle_wolfram(self, args: dict, agent: str, ring: int) -> str:
        """Voie hub pour tools/forge_wolfram.py (ring<=2, network=true, math pure, sujet prive fail-closed)."""
        import sys as _sys_w

        val, err, code = self._valider_args_wolfram(args, ring)
        if err:
            return json.dumps(
                {"ok": False, "texte": "", "raison": err, "verdict": code or "ILLISIBLE_REFUS_LOCAL"},
                ensure_ascii=False,
            )

        # Controle sujet prive LOCAL avant tout egress (fail-closed si indisponible).
        tools_dir = str(Path(self.root).resolve() / "tools")
        if tools_dir not in _sys_w.path:
            _sys_w.path.insert(0, tools_dir)
        try:
            _te = (
                _sys_w.modules.get("nokido_agent.tools.forge_task_executor")
                or _sys_w.modules.get("tools.forge_task_executor")
                or _sys_w.modules.get("forge_task_executor")
            )
            if _te is None:
                import tools.forge_task_executor as _te
            motif_prive = _te._declencheur_sujet_prive(val["question"])
        except Exception as exc:  # noqa: BLE001 -- fail-closed avant egress
            return json.dumps(
                {
                    "ok": False,
                    "texte": "",
                    "verdict": "ILLISIBLE_REFUS_LOCAL",
                    "raison": f"ILLISIBLE_REFUS_LOCAL : controle sujet prive indisponible ({type(exc).__name__})",
                },
                ensure_ascii=False,
            )
        if motif_prive:
            return json.dumps(
                {
                    "ok": False,
                    "texte": "",
                    "verdict": "ILLISIBLE_REFUS_LOCAL",
                    "raison": f"ILLISIBLE_REFUS_LOCAL : sujet prive ({motif_prive})",
                },
                ensure_ascii=False,
            )

        _fw = (
            _sys_w.modules.get("nokido_agent.tools.forge_wolfram")
            or _sys_w.modules.get("tools.forge_wolfram")
            or _sys_w.modules.get("forge_wolfram")
        )
        if _fw is None:
            import tools.forge_wolfram as _fw

        res = await asyncio.to_thread(_fw.interroger, val["question"], timeout=val["timeout"])
        return json.dumps(res, ensure_ascii=False)

    async def _handle_run_brut(self, args: dict, agent: str, ring: int) -> str:
        """v3 : SecretGuard sur action 'python' pour empecher contournement."""
        from nokido_agent.app.forge_utils import safe_shell_run
        import sys

        act = args.get("action", "")
        # Journal d'intention UNIFIE (audit-trail SSoT) — chaque run = une intention tracee.
        try:
            from nokido_agent.app import forge_intention_journal as _ij
            _ij.record(agent=agent, intent_type=f"run:{act}",
                       target=str(args.get("script") or args.get("path") or args.get("sha") or args.get("sauvegarde") or args.get("question") or args.get("code", "")[:60] or "")[:120],
                       payload={"ring": ring, "sandbox": args.get("sandbox")}, decision="executed")
        except Exception as e:
            logger.debug("[intention_journal] enregistrement intention run impossible (%s) | consequence: intention d'execution non consignee dans le journal d'audit", type(e).__name__, exc_info=True)
            pass
        if act == "integrer":
            return await self._handle_integrer(args, agent, ring)
        if act == "gordon":
            return await self._handle_gordon(args, agent, ring)
        if act == "wolfram":
            return await self._handle_wolfram(args, agent, ring)
        if act == "moltbook":
            return await self._handle_moltbook(args, agent, ring)
        if act == "trusted_script":
            return await self._handle_trusted_script(args, agent, ring)
        if act == "run_job":
            # Verbe MCP first-class du job détaché (avant : REST /admin/run_job
            # uniquement). Lance un .py détaché survivant déconnexion + restart,
            # rend un job_id immédiat -> le hub ne bloque JAMAIS sur une tâche
            # longue (pattern OS). Reprise = poll job_status (état sur disque).
            if ring > 2:
                return "ERR: run_job: reserve ring<=2 (lancement code detache)"
            from nokido_agent.app.forge_job_runner import launch_job

            # Admission control : 1 job lourd par lane (anti-stacking -> anti-wedge hub).
            # lane optionnel ; si fourni et deja tenu -> refus REACTIF (router ailleurs, pas empiler).
            _lane = args.get("lane") or ""
            _lane_acq = None
            # ADMISSION UNIQUE (2026-10-16) : LANE DEDUITE (2026-08-29), embolie FAIL-CLOSED, lane
            # occupee -- dans l'organe qui lance (forge_job_runner.admettre_lancement, l'historique de
            # chaque garde y est ecrit), appelee aussi par POST /admin/run_job qui lancait sans aucun
            # des trois. Le marqueur ci-dessus est celui de tools/forge_patch_lane_auto.py : present,
            # le patch historique se sait applique et ne reinjecte jamais l'ancien bloc.
            # HORS DE LA BOUCLE (2026-10-01, GO owner) : appele ici en direct, ce controle a fige la
            # boucle du hub 567 s en 7 jours (292 gels, jusqu'a 5,5 s -- journal de forge_loop_sentinel).
            from nokido_agent.app.forge_job_runner import admettre_lancement as _admettre
            from nokido_agent.app.forge_job_runner import params_depuis_corps as _params_corps

            # CI-RAM-ADMISSION-004 (owner 10/12) : le poids declare atteint l'admission, meme lecture que la voie REST.
            _adm = await asyncio.to_thread(_admettre, args.get("script") or args.get("path") or "",
                                           bool(args.get("online", False)), _lane,
                                           _params_corps(args)["rss_cap_mb"])
            if not _adm.get("ok"):
                return json.dumps(_adm, ensure_ascii=False)
            _lane = _adm["lane"]
            try:
                from nokido_agent.app.forge_lane_admission import acquire as _lane_acq
            except ImportError:
                _lane = None  # module absent -> pas d'admission, on laisse passer

            # 29/10 (chantier coffre cloisonne, derogation owner) : jeton de JOB (RFC 8693) pose dans l'env du job,
            # pour que le job echange au lieu de lire au coffre le secret d'une identite ring <= 3 ; NOKIDO_JOB_ID
            # etait ABSENT de tout run_job (mesure job_9a9e8163b463). Echec d'emission = job lance sans jeton, dit
            # par launch_job. NR tests/nr/test_run_job_emet_jeton_de_job_nr.py.
            try:
                from nokido_agent.app.forge_oauth_route import emettre_pour_job as _emettre_pour_job
            except ImportError:
                _emettre_pour_job = None
            _ag = (agent or "").strip().upper()
            _prov = {"LAFORGE_AGENT": _ag, "LAFORGE_AGENT_CHANNEL": "HUB_JOB"} if _ag else None
            res = await asyncio.to_thread(lambda: launch_job(
                args.get("script") or args.get("path") or "", bool(args.get("online", False)),
                _lane or "", args.get("rss_cap_mb"),
                # 2026-08-20 : `script_args` existait pour trusted_script mais run_job
                # le JETAIT en silence. Un `--once` perdu = daemon infini a la place
                # d'un drain one-shot, qu'il faut ensuite tuer a la main.
                args.get("script_args") or "",
                jeton_factory=_emettre_pour_job,
                provenance=_prov,
            ))
            if _lane and _lane_acq and res.get("ok"):
                try:
                    _lane_acq(_lane, res["job_id"])
                except Exception as e:
                    import logging as _lg

                    _lg.getLogger("Nokido.Registry").warning(
                        "[lane] bail NON pris sur %s (%s) | consequence: le job tourne "
                        "hors admission, un second job peut demarrer sur la meme lane",
                        _lane, type(e).__name__)
            notify = args.get("notify_agent")
            if res.get("ok") and (notify or _lane):
                # Watcher asyncio (MÊME event loop -> INBOX.push thread-safe) : poll le .rc,
                # libere la lane d'admission a la fin du job, notifie l'agent si demande.
                import asyncio as _aio

                async def _watch_job(jid: str, who: str, lane: str = ""):
                    # JOBS_DIR a bouge (C:/tmp/nokido_jobs -> sandbox/jobs,
                    # 2026-07-28) : ce poll du .rc pointait l'ANCIEN dossier ->
                    # lane jamais liberee avant le cap 2 h (garde branche sur
                    # un signal que rien n'emet).
                    from nokido_agent.app.forge_job_runner import JOBS_DIR as _jobs_dir
                    rcf = _jobs_dir / f"{jid}.rc"
                    for _ in range(2400):  # cap ~2h (2400 x 3s) = TTL lease
                        if rcf.exists():
                            break
                        await _aio.sleep(3)
                    if lane:  # libere la lane d'admission (job termine)
                        try:
                            from nokido_agent.app.forge_lane_admission import release as _lane_rel

                            _lane_rel(lane, jid)
                        except Exception as e:
                            import logging as _lg

                            _lg.getLogger("Nokido.Registry").warning(
                                "[lane] bail NON rendu sur %s (%s) | consequence: bail "
                                "ORPHELIN, toute reprise refusee jusqu'au TTL en "
                                "designant un detenteur mort", lane, type(e).__name__)
                    if who:
                        try:
                            from nokido_agent.app.forge_message_frame import INBOX as _IN
                            from nokido_agent.app.forge_message_frame import MessageFrame as _MF

                            _IN.push(
                                _MF(
                                    to_agent=who,
                                    from_agent="agt_laforge",
                                    action="status",
                                    intent="report_status",
                                    text=f"job {jid} termine",
                                    parameters={"job_id": jid},
                                )
                            )
                        except Exception as e:
                            logger.debug("[job_runner] notification fin de job dans INBOX impossible (%s) | consequence: agent demandeur non notifie de la fin du job", type(e).__name__, exc_info=True)
                            pass

                _aio.ensure_future(_watch_job(res["job_id"], notify or "", _lane or ""))
            return json.dumps(res, ensure_ascii=False)
        if act == "job_status":
            jid = args.get("job_id", "")
            if not jid:
                return "ERR: job_status: 'job_id' requis"
            from nokido_agent.app.forge_job_runner import read_job

            return json.dumps(read_job(jid), ensure_ascii=False)
        if act == "job_kill":
            # Symetrique de run_job : le hub est l'ANCETRE du job, lui seul peut
            # l'arreter (AccessDenied mesure 4 formes cote clients). Offload
            # executor : terminate+wait peut tenir ~13 s, jamais dans l'event loop.
            jid = args.get("job_id", "")
            if not jid:
                return "ERR: job_kill: 'job_id' requis"
            if ring > 2:
                return "ERR: job_kill: reserve ring<=2 (arret code detache)"
            from nokido_agent.app.forge_job_runner import kill_job
            import asyncio as _aio_k

            res_k = await _aio_k.get_event_loop().run_in_executor(
                None, lambda: kill_job(jid, bool(args.get("force", False))))
            return json.dumps(res_k, ensure_ascii=False)
        if act == "python":
            if args.get("code_file"):
                import os as _os

                _f = args["code_file"]
                if not _os.path.exists(_f):
                    logger.warning(f"code_file disparu: {_f} -- retry lecture directe")
                    code = args.get("code", "")
                else:
                    code = open(_f, encoding="utf-8", errors="replace").read()
                try:
                    _os.unlink(_f)
                except Exception:  # muet-ok : suppression du code_file temporaire en best-effort apres lecture
                    pass
            else:
                code = args.get("code", "")

            # v3 : SecretGuard sur le code Python
            violation = sanitize_python_code(code, agent, ring)
            if violation:
                return violation

            # LE BAC DEMANDE EST TENU, OU REFUSE (owner 2026-11-05). Mesure : sandbox=wasm rendait
            # sys.platform=win32, lancait git et listait C:\ ; cette branche ne lisait `sandbox` que
            # pour gvisor, et toute autre valeur, meme inconnue, finissait dans l'interpreteur du hub.
            # NR : tests/nr/test_run_python_bac_reel_nr.py
            _bac_py = str(args.get("sandbox") or "")
            _refus_bac_py = self._sandbox_valide(_bac_py)
            if _refus_bac_py:
                return _refus_bac_py
            if _bac_py == "wasm":
                if args.get("network"):
                    return ("ERR: sandbox=wasm n'a aucun reseau : network=true refuse. "
                            "Pour de l'egress : run_job online=true.")
                import asyncio as _aio_wasm
                _t_wasm = int(min(float(args.get("timeout", 30)), 300.0))
                return await _aio_wasm.get_event_loop().run_in_executor(
                    None, lambda: self._run_python_wasm(code, _t_wasm))
            if _bac_py not in ("", "local", "gvisor"):
                return ("ERR: sandbox=%s n'est pas porte par action=python : aucun repli natif. "
                        "Bacs de python : local, wasm, gvisor. Ce bac-ci : action=shell." % _bac_py)

            # WorkspaceGuard — confine TOUT agent à une zone fs via audit hook
            # injecté en sous-processus. Superviseur -> arbre projet (ROOT) ;
            # agent zoné -> sous-dossiers AGENT_WRITE_PATHS. Ferme le trou :
            # `run` python = exec arbitraire = write/spawn partout sur le
            # disque, meme pour CLAUDE/BRIDGE ring 0. Header multiline -> force
            # _run_isolated (subprocess frais), pas de pollution du pool.
            try:
                from nokido_agent.app.forge_workspace_guard import run_guard_header_for

                _wg = run_guard_header_for(agent, ring, self.root,
                                           sous_processus=self._parite_sous_processus(args, agent, ring))
                if _wg:
                    code = _wg + "\n" + code
            except Exception as _wge:
                logger.warning(f"[run-guard] header non injecte: {_wge}")

            # Auto-route untrusted-ring (#5 part B) : code d'un agent UNTRUSTED
            # (ring >= 4, sans token) -> tier2 gVisor (isolation kernel), AVANT le
            # chemin user-restreint. Fail-closed si gVisor indispo. Skip si l'appelant
            # demande explicitement un autre sandbox.
            if args.get("sandbox") == "gvisor" or (ring >= 4 and not args.get("sandbox")):
                import asyncio as _aio_gv
                from nokido_agent.tools.forge_exec_tier import run_sandboxed as _rsb_py
                _t_gv = min(float(args.get("timeout", 30)), 300.0)
                _rgv = await _aio_gv.get_event_loop().run_in_executor(
                    None, lambda: _rsb_py(code, kind="python", trust="untrusted",
                                          network="none", timeout=int(_t_gv)))
                return str(_rgv.get("stdout", _rgv.get("result", ""))) + str(_rgv.get("stderr", _rgv.get("error", "")))

            # Sandbox routing (flag-gated, SANDBOX_EXEC) -- runs the code as a
            # low-privilege sandbox user instead of SYSTEM.
            _sbx, _online, _ = self._sandbox_decision(args, agent)
            if _sbx:
                # OFFLOAD obligatoire : spawn_as_sandbox bloque sur WaitForSingleObject
                # (jusqu'a 300s). En SYNC ici -> gele l'event-loop hub -> /health KO ->
                # WEDGE (root cause incidents 2026-06-03/04 : egress 5-URL action=python).
                # trusted_script + parallel-shell sont deja offloades ; on aligne.
                import asyncio as _aio_py
                _t_py = min(float(args.get("timeout", 30)), 300.0)
                return await _aio_py.get_event_loop().run_in_executor(
                    None, lambda: self._run_sandboxed_python(code, _online, _t_py))

            # v4 : Pool de workers Python pre-warmed
            try:
                import asyncio as _asyncio
                from nokido_agent.app.forge_python_runner import get_runner

                loop = _asyncio.get_event_loop()
                _t = min(float(args.get("timeout", 30)), 300.0)
                result = await loop.run_in_executor(None, get_runner().run_code, code, _t)
                return result.get("stdout", "") + result.get("stderr", "")
            except Exception as e:
                # Fallback via safe_shell_run (REMPART)
                res = safe_shell_run([sys.executable, "-c", code], cwd=str(self.root))
                return f"[runner-fallback: {e}]\n" + res["stdout"] + res["stderr"]

        if act == "shell":
            cmd_str = args.get("code", "")
            commands = args.get("commands")
            sandbox = args.get("sandbox", "local")
            timeout = int(args.get("timeout", 30))
            container = args.get("container", "")

            if not cmd_str and not commands:
                return "ERR: shell: code ou commands requis"

            # Controle souverain git/gh et anti-injection AVANT toute execution
            try:
                try:
                    from nokido_agent.app.forge_git_shell_guard import refus_commande_shell
                except ImportError:
                    from app.forge_git_shell_guard import refus_commande_shell
            except Exception:
                refus_commande_shell = None

            import re as _re_guard
            _candidats = []
            if cmd_str:
                _candidats.append(cmd_str)
            if isinstance(commands, list):
                _candidats.extend(commands)
            elif commands:
                _candidats.append(commands)

            for _c in _candidats:
                _c_str = str(_c)
                if refus_commande_shell is None:
                    if _re_guard.search(r"\b(git|gh)(?:\.exe)?\b", _c_str, _re_guard.I):
                        return "ERR: shell: module forge_git_shell_guard indisponible et commande git/gh detectee (fail-closed)"
                else:
                    _motif = refus_commande_shell(_c_str)
                    if _motif:
                        return f"ERR: shell: {_motif}"

            # FAIL-CLOSED sur le type de bac, AVANT tout aiguillage (P0 2026-09-01).
            _refus_sbx = self._sandbox_valide(sandbox)
            if _refus_sbx:
                return _refus_sbx

            # gVisor tier2 (isolation kernel) AVANT _sandbox_decision : explicit
            # sandbox=gvisor OU auto-route agent UNTRUSTED (ring>=4). Doit precede le
            # chemin user-restreint (SANDBOX_EXEC) pour gagner. Fail-closed si indispo.
            if args.get("sandbox") == "gvisor" or (ring >= 4 and not args.get("sandbox")):
                import asyncio as _aio_gv

                _loop_gv = _aio_gv.get_event_loop()
                _cmds_gv = commands if (commands and isinstance(commands, list)) else [cmd_str]
                _res_gv = await _aio_gv.gather(*[
                    _loop_gv.run_in_executor(
                        None, lambda c=c: self._exec_sandboxed(c, "gvisor", container, timeout, agent, ring))
                    for c in _cmds_gv], return_exceptions=True)
                if commands and isinstance(commands, list):
                    _out_gv = []
                    for c, r in zip(_cmds_gv, _res_gv):
                        if isinstance(r, Exception):
                            _out_gv.append({"cmd": str(c)[:80], "ok": False, "error": str(r)[:200]})
                        else:
                            _out_gv.append({"cmd": str(c)[:80], **r})
                    return json.dumps(_out_gv, ensure_ascii=False)
                _rr_gv = _res_gv[0]
                if isinstance(_rr_gv, Exception):
                    return f"ERR gvisor: {_rr_gv}"
                return (_rr_gv.get("stdout", "") or "") + (_rr_gv.get("stderr", "") or "")

            if commands and isinstance(commands, list):
                # ── Parallel batch ───────────────────────────────────────────
                import asyncio as _aio

                loop = _aio.get_event_loop()
                _sbx, _online, _ = self._sandbox_decision(args, agent)

                def _run_one(cmd):
                    # Un TYPE de sandbox explicite (wasm/docker/ps_clm/windows/
                    # console) PRIME sur le sandboxing par defaut : sinon
                    # _run_sandboxed_shell passe le module a cmd.exe -> « Acces
                    # refuse » (un .wasm n'est pas un exe). Mesure 2026-07-28.
                    if sandbox and sandbox not in ("local", ""):
                        return self._exec_sandboxed(cmd, sandbox, container, timeout, agent, ring)
                    if _sbx:
                        return self._run_sandboxed_shell(cmd, _online, timeout, agent)
                    return self._exec_sandboxed(cmd, sandbox, container, timeout, agent, ring)

                # RESSOURCE EXCLUSIVE : deux commandes qui ecrivent le meme index
                # git ne peuvent PAS tourner en parallele (.git/index.lock est un
                # verrou FICHIER exclusif, aucun WAL ne le couvre). On SERIALISE
                # par cle de ressource ; les groupes restent paralleles entre eux.
                import re as _re_x

                _RE_REPO = _re_x.compile(r'-C\s+"?([^"\s]+)"?')

                def _excl_key(cmd):
                    s = str(cmd).lstrip().lower()
                    if not s.startswith("git "):
                        return None
                    m = _RE_REPO.search(str(cmd))
                    return "git:" + (m.group(1) if m else "cwd")

                _groups = {}
                _order = []
                for _i, _c in enumerate(commands):
                    _k = _excl_key(_c) or ("__par%d" % _i)
                    if _k not in _groups:
                        _groups[_k] = []
                        _order.append(_k)
                    _groups[_k].append((_i, _c))

                def _run_group(items):
                    outs = []
                    for _idx, _cmd in items:
                        try:
                            outs.append((_idx, _run_one(_cmd)))
                        except Exception as _e:  # noqa: BLE001 - remonte par item
                            outs.append((_idx, _e))
                    return outs

                tasks = [loop.run_in_executor(None, _run_group, _groups[k]) for k in _order]
                _gres = await _aio.gather(*tasks, return_exceptions=True)
                results = [None] * len(commands)
                for _k, _gr in zip(_order, _gres):
                    if isinstance(_gr, Exception):
                        for _idx, _c in _groups[_k]:
                            results[_idx] = _gr
                    else:
                        for _idx, _r in _gr:
                            results[_idx] = _r
                out = []
                for cmd, r in zip(commands, results):
                    if isinstance(r, Exception):
                        out.append({"cmd": cmd[:80], "ok": False, "error": str(r)[:200]})
                    else:
                        out.append({"cmd": cmd[:80], **r})
                return json.dumps(out, ensure_ascii=False)
            else:
                _sbx, _online, _ = self._sandbox_decision(args, agent)
                if not (sandbox and sandbox not in ("local", "")) and _sbx:
                    # OFFLOAD : idem action=python -> ne pas bloquer l'event-loop hub.
                    # (sandbox explicite non-local -> _exec_sandboxed ci-dessous.)
                    import asyncio as _aio_sh
                    rr = await _aio_sh.get_event_loop().run_in_executor(
                        None, lambda: self._run_sandboxed_shell(cmd_str, _online, timeout, agent))
                    return (rr.get("stdout", "") or "") + (rr.get("stderr", "") or "")
                # OFFLOAD (2026-08-17) : DERNIER chemin d'execution encore
                # synchrone sur l'event-loop. Les commandes multiples passent deja
                # par run_in_executor (_run_group), gvisor aussi (plus haut), et
                # _run_sandboxed_shell juste au-dessus ; ce cas — commande UNIQUE
                # avec sandbox EXPLICITE (ps_clm, docker, wasm, windows) — restait
                # bloquant. La stack coupable relevee par LoopSentinel s'arrete
                # exactement ici : _exec_sandboxed -> subprocess.communicate() ->
                # threading.join(), sous run_forever. N'importe quelle commande
                # longue gelait donc le hub ENTIER jusqu'a la coupure du watchdog
                # (deux morts le 2026-08-17). Le sandbox wasm est couvert par le
                # meme deport : run_wasm_deno lance Deno en subprocess.
                import asyncio as _aio_x

                r = await _aio_x.to_thread(
                    self._exec_sandboxed, cmd_str, sandbox, container, timeout, agent, ring
                )
                return r.get("stdout", "") + r.get("stderr", "")
        if act == "atlas_get":
            p = self.root / "project_atlas.json"
            return p.read_text("utf-8") if p.exists() else "Atlas non trouve."
        if act == "worker_status":
            from nokido_agent.app.forge_python_runner import get_runner
            import json as _j

            ws = get_runner().worker_status()
            return _j.dumps(ws, indent=2)
        if act == "setup_check":
            return f"System OK | Agent: {agent} | Ring: {ring} | Time: {datetime.now().strftime('%H:%M:%S')}"
        if act == "restart_claude":
            import subprocess as _sp

            _sp.Popen(["python", str(self.root / "tools" / "restart_claude.py"), "full"])
            return "Restart lance en arriere-plan"
        if act == "github":
            # Appel GitHub API : liste les repos, lis un fichier, cherche des commits
            import urllib.request as _ur, json as _j, base64 as _b64

            repo = args.get("repo", "")  # ex: "az0/linkgopher"
            action2 = args.get("sub", "info")  # info | files | read | commits | search
            path = args.get("path", "")
            _gh_headers = {"User-Agent": "LaForge/1.0", "Accept": "application/vnd.github.v3+json"}
            # Coffre d'abord (DPAPI -> WCM -> Nokido.env -> env). L'environnement
            # reste joignable en dernier recours, mais il n'est plus la PREMIERE
            # source : c'est la couche qu'aucune rotation ne met a jour.
            token = ""
            try:
                import sys as _sy

                _app = str(Path(__file__).resolve().parent)
                if _app not in _sy.path:
                    _sy.path.insert(0, _app)
                from nokido_agent.app.forge_secrets import get_secret as _gs_gh

                token = (_gs_gh("GITHUB_TOKEN") or "").strip()
            except Exception as _e_gh:  # noqa: BLE001
                import logging as _lg

                _lg.getLogger("Nokido.Registry").warning(
                    "[github] jeton lu hors coffre (%s) : repli sur l'environnement, "
                    "couche qu'aucune rotation ne met a jour", type(_e_gh).__name__)
            if not token:
                token = __import__("os").environ.get("GITHUB_TOKEN", "")
            if token:
                _gh_headers["Authorization"] = f"token {token}"
            base_url = f"https://api.github.com/repos/{repo}"
            try:
                if action2 == "info" or not repo:
                    url = base_url
                elif action2 == "files":
                    url = f"{base_url}/contents/{path}"
                elif action2 == "read":
                    url = f"{base_url}/contents/{path}"
                elif action2 == "commits":
                    url = f"{base_url}/commits?per_page={args.get('limit', 10)}&path={path}"
                elif action2 == "search":
                    query = args.get("query", "")
                    url = f"https://api.github.com/search/code?q={_ur.parse.quote(query)}+repo:{repo}"
                elif action2 == "branches":
                    url = f"{base_url}/branches"
                elif action2 == "prs":
                    state = args.get("state", "all")
                    url = f"{base_url}/pulls?state={state}&per_page=20"
                else:
                    return f"github sub-action inconnue: {action2}"
                req = _ur.Request(url, headers=_gh_headers)
                with _ur.urlopen(req, timeout=10) as r:
                    d = _j.loads(r.read())
                    # Si read/files sur un fichier, décoder le contenu base64
                    if action2 == "read" and isinstance(d, dict) and d.get("encoding") == "base64":
                        content = _b64.b64decode(d["content"]).decode("utf-8", errors="replace")
                        size = d.get("size", 0)
                        return f"=== {path} ({size}b) ===\n" + content[:8000]
                    return _j.dumps(d, ensure_ascii=False, indent=2)[:6000]
            except Exception as e:
                return f"github ERR: {e}"
        if act in ("atlas_build", "save_situation", "make_snapshot", "audit_log"):
            return f"Action {act} : non disponible dans cette instance (registre standalone)."
        return f"Action {act} non implementee dans le Registry."

    # -- HANDLERS : Web & Agents --

    async def handle_web_search(self, args: dict, agent: str, ring: int) -> str:
        """Recherche web par SearXNG (moteurs, puis duckduckgo seul). Une recherche qui n'a PAS pu se
        faire (SearXNG eteint, delai, moteurs bloques) le DIT : ce n'est jamais « aucun resultat »."""
        import sys as _sys

        _sys.path.insert(0, str(self.root / "app"))
        from nokido_agent.app.forge_web_fallback import rendre_diag, web_search_diag

        query = args.get("query", "")
        max_res = int(args.get("max_results", 5))
        # Rendu dans l'organe (rendre_diag, NR test_web_search_rendu_repli_nr) : un repli qui rend le DIT.
        return rendre_diag(await web_search_diag(query, max_results=max_res))

    async def handle_absorb_rfc_knowledge(self, args: dict, agent: str, ring: int) -> str:
        import sys as _sys
        import json as _j
        _sys.path.insert(0, str(self.root / "tools"))
        from nokido_agent.tools.forge_rfc_ingest import LocalRFCIngestionTool
        
        query = args.get("concept_query", "")
        if not query:
            return "Erreur: concept_query est vide."
            
        tool = LocalRFCIngestionTool()
        res = tool.process_and_ingest(query)
        return _j.dumps(res, ensure_ascii=False, indent=2)

    async def handle_query_documentation(self, args: dict, agent: str, ring: int) -> str:
        import sys as _sys
        import json as _j
        _sys.path.insert(0, str(self.root / "tools"))
        from nokido_agent.tools.forge_docset_reader import DocsetReaderTool
        
        docset = args.get("docset_name", "")
        query = args.get("search_query", "")
        if not docset or not query:
            return "Erreur: docset_name et search_query sont requis."
            
        tool = DocsetReaderTool()
        res = tool.query_documentation(docset, query)
        return _j.dumps(res, ensure_ascii=False, indent=2)

    async def handle_search_local_file(self, args: dict, agent: str, ring: int) -> str:
        import re as _re, os as _os
        path = self.root / args.get("path", "")
        pattern = args.get("pattern", "")
        ctx = int(args.get("context_lines", 2))
        if not _os.path.exists(path): return f"Fichier introuvable: {path}"
        
        matches = []
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
                for i, line in enumerate(lines):
                    if _re.search(pattern, line, _re.IGNORECASE):
                        start = max(0, i - ctx)
                        end = min(len(lines), i + ctx + 1)
                        matches.append(f"--- Ligne {i+1} ---\n" + "".join(lines[start:end]))
            if not matches: return "Aucun match trouvé."
            return "\n".join(matches[:10]) + (f"\n... ({len(matches)-10} de plus)" if len(matches) > 10 else "")
        except Exception as e: return f"Erreur: {e}"

    async def handle_query_local_json(self, args: dict, agent: str, ring: int) -> str:
        import json as _j, os as _os
        path = self.root / args.get("path", "")
        filter_str = args.get("key_filter", "").lower()
        last_n = int(args.get("last_n", 10))
        if not _os.path.exists(path): return "Fichier introuvable."
        
        results = []
        try:
            # Detect JSONL vs JSON
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                if str(path).endswith(".jsonl"):
                    lines = f.readlines()[-last_n:]
                    for line in lines:
                        if filter_str in line.lower(): results.append(_j.loads(line))
                else:
                    data = _j.load(f)
                    if isinstance(data, list):
                        results = [x for x in data if filter_str in str(x).lower()][:last_n]
                    else:
                        results = {k: v for k, v in data.items() if filter_str in k.lower()}
            return _j.dumps(results, indent=2, ensure_ascii=False)
        except Exception as e: return f"Erreur: {e}"

    async def handle_delegate_to_local_scout(self, args: dict, agent: str, ring: int) -> str:
        import requests as _req, os as _os
        path = self.root / args.get("path", "")
        prompt = args.get("prompt", "")
        if not _os.path.exists(path): return "Fichier introuvable."
        
        content = ""
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()[-10000:] # On limite au 10k derniers caractères pour le SLM
            
        try:
            # Appel à Ollama local (on suppose qu'il tourne sur 11434)
            # On utilise un modèle léger comme Qwen 2.5 1.5B/3B si dispo, sinon le défaut
            r = _req.post("http://127.0.0.1:11434/api/generate", json={
                "model": "qwen2.5-coder:1.5b", # On tente le scout ultra-rapide
                "prompt": f"FICHIER:\n{content}\n\nQUESTION: {prompt}\n\nSYNTHÈSE COURTE:",
                "stream": False
            }, timeout=30)
            if r.status_code != 200:
                # Fallback sur le modèle par défaut si Qwen n'est pas là
                r = _req.post("http://127.0.0.1:11434/api/generate", json={
                    "model": "llama3.1:8b", 
                    "prompt": f"FICHIER:\n{content}\n\nQUESTION: {prompt}\n\nSYNTHÈSE COURTE:",
                    "stream": False
                }, timeout=30)
            return r.json().get("response", "Erreur Scout local.")
        except Exception as e: return f"Erreur Scout: {e}"

    async def handle_web_search_rag(self, args, agent, ring):
        from nokido_agent.app.forge_web_search import aggregate_search
        import sqlite3
        from datetime import datetime, timezone

        query = args.get("query", "")
        max_res = int(args.get("max_results", 5))
        domain = args.get("domain", "web_search")
        results = await aggregate_search(query, max_res)
        if not results:
            return "Aucun resultat."
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        now = datetime.now(timezone.utc).isoformat()
        for r in results:
            from nokido_agent.app.forge_prompt_guard import admis_a_l_ingestion
            if not admis_a_l_ingestion(r["url"], r["title"] + " " + r["content"]):
                continue
            uid = "ws_" + str(abs(hash(r["url"])) % 10**9)
            text = r["title"] + "\n" + r["content"][:2000] + "\n" + r["url"]
            conn.execute(
                "INSERT OR REPLACE INTO rag_chunks (id,text,source,domain,role_hint,author,ingested_at) VALUES (?,?,?,?,?,?,?)",
                (uid, text, r["url"], domain, query[:100], "SearXNG", now),
            )
        conn.commit()
        conn.close()
        lines = [r["title"][:70] + " | " + r["url"] for r in results]
        return f"Ingere {len(results)} (domain={domain}):\n" + "\n".join(lines)

    async def handle_ask_agent(self, args: dict, agent: str, ring: int) -> str:
        from nokido_agent.app.forge_agent_proxy import ask

        provider = args.get("provider", "gemini")
        # "prompt" est le champ canonical du tool schema — "message" = compat legacy
        message = args.get("prompt", args.get("message", ""))
        thread_id = args.get("thread_id")
        model = args.get("model")
        # Tâches code/generation OU raw=True : AUCUNE persona Nokido (le modèle exécute
        # la tâche brute, ne se présente pas comme "agent de l'écosystème"). rag_context=False
        # ne suffisait PAS (la persona base restait) -> on passe raw=True à ask().
        rag_ctx = args.get("rag_context", True)
        _raw = bool(args.get("raw")) or args.get("task_type") in ("code", "generation", "write")
        if _raw:
            rag_ctx = False
        kw = {"thread_id": thread_id, "rag_context": rag_ctx, "raw": _raw}
        if model:
            kw["model"] = model  # type: ignore[assignment]
        _mt = args.get("max_tokens")
        if _mt:
            kw["max_tokens"] = int(_mt)  # type: ignore[assignment]
        # Anti-wedge (2026-06-20) : timeout EXTERNE borne -> un provider qui hang
        # (OAuth-CLI) ne bloque jamais la requete indefiniment (le hub repond).
        import asyncio as _aio_ask
        _ask_to = int(args.get("max_wait", 0)) or 240
        try:
            result = await _aio_ask.wait_for(ask(provider, message, **kw), timeout=_ask_to)
        except _aio_ask.TimeoutError:
            return json.dumps({"ok": False,
                               "error": "ask timeout %ss provider=%s (borne, hub protege)" % (_ask_to, provider)},
                              ensure_ascii=False)
        return json.dumps(result, indent=2, ensure_ascii=False)

    # -- HANDLERS : Mode & Coordination --

    async def handle_get_mode(self, args: dict, agent: str, ring: int) -> str:
        s = self.state_mgr.read_state()
        lines = [f"mode={s.get('active_mode', 'AUTO')}  agent={agent}"]
        for ag, info in s.get("agents", {}).items():
            lines.append(f"  {ag}: {info.get('status', '?')} {info.get('progress', 0)}%")
        notifs = s.get("pending_notifications", [])
        if notifs:
            lines.append(f"Notifs en attente: {len(notifs)}")
        return "\n".join(lines)

    async def handle_set_mode(self, args: dict, agent: str, ring: int) -> str:
        if ring > 0:
            return "INTERDIT: set_mode reserve RING_0"
        mode = args.get("mode", "AUTO").upper()
        s = self.state_mgr.read_state()
        s["active_mode"] = mode
        s["permissions"] = "FULL" if mode == "CHEF" else "STANDARD"
        s["last_switch"] = datetime.now().isoformat()
        s["switch_reason"] = args.get("reason", f"set par {agent}")
        self.state_mgr.add_notification(f"-> mode {mode}", source=agent)
        self.state_mgr.write_state(s)
        return f"OK mode={mode}"

    async def handle_notify(self, args: dict, agent: str, ring: int) -> str:
        msg = args.get("message", "")
        if not msg:
            return "Erreur: parametre 'message' requis"

        # Sprint 3 M2M : validation du message inter-agents (config/m2m_intents.json).
        # warn (defaut) = annotation + event bus ; error = refus. Fail-open.
        _m2m_note = ""
        try:
            from nokido_agent.app.forge_m2m_protocol import check as _m2m_check
            _m2m_ok, _m2m_v = _m2m_check("notify", msg)
            if not _m2m_ok:
                return f"M2M_REFUSED {_m2m_v.get('code')}: {'; '.join(_m2m_v.get('violations') or [])}"
            if _m2m_v.get("code") not in ("M2M_OK", "M2M_OK_PROSE"):
                _m2m_note = f" [{_m2m_v.get('code')}]"
        except Exception as e:  # noqa: BLE001
            import logging as _lg

            # Un VALIDATEUR qui tombe en silence laisse passer le message NON VALIDE :
            # la gouvernance parait active alors qu'elle est contournee.
            _lg.getLogger("Nokido.Registry").error(
                "[m2m] validation du protocole IMPOSSIBLE (%s: %s) — le message part "
                "SANS avoir ete valide | consequence: la conformite M2M annoncee n'est "
                "pas garantie pour ce message", type(e).__name__, str(e)[:100])

        # ── STEP 1 : Archive immuable (EVENTBUS_ARCHIVE) ─────────────────────
        # Identifier le destinataire depuis le préfixe [AGENT][...]
        import re as _re, time as _nt, json as _nj, hashlib as _nh
        import sqlite3 as _nsq, sys as _ns, os as _no
        from datetime import datetime as _ndt, timezone as _ntz

        _to_map = {
            "GEMINI": "agt_gemini",
            "CLAUDE": "agt_claude",
            "COPILOT": "agt_copilot",
            "CODEX": "agt_codex",
            "DAEMON": "agt_daemon",
            "HUB": "agt_hub",
            "CLINE": "agt_cline",
            "SYSTEM": "agt_hub",
            "NOKIDO": "agt_nokido",
            # alias directs (parametre `to`)
            "gemini": "agt_gemini",
            "claude": "agt_claude",
            "copilot": "agt_copilot",
            "codex": "agt_codex",
            "daemon": "agt_daemon",
            "cline": "agt_cline",
            "hub": "agt_hub",
            "nokido": "agt_nokido",
            # ANTIGRAVITY (alias AGY) : identite canonique ring1, inbox agt_antigravity
            "ANTIGRAVITY": "agt_antigravity",
            "AGY": "agt_antigravity",
            "antigravity": "agt_antigravity",
            "agy": "agt_antigravity",
        }
        # CLIENTS CLI connus = cible du broadcast (pas daemon/hub interne)
        _broadcast_all = ["agt_claude", "agt_gemini", "agt_copilot", "agt_codex", "agt_cline", "agt_nokido", "agt_antigravity"]
        # ── M2M DURABLE : complete les maps figees par les cli_agent du registre
        # LIVE (config/agent_identities.json, reload mtime). Le fige ci-dessus reste
        # un PLANCHER (fallback si registre illisible) ; la derivation ajoute
        # mammouth/zcode/roo/vibe/sixth/vscode + tout futur CLI sans redeploiement.
        # On n'itere QUE les cli_agent : les providers (mistral, cohere) sont exclus.
        try:
            _ns.path.insert(0, _no.path.join(_no.path.dirname(__file__)))
            from nokido_agent.app.forge_videur import cli_agents as _cli_ag, mailbox_de as _mb_de
            for _nm in _cli_ag():
                _bx = _mb_de(_nm)
                if not _bx:
                    continue
                _to_map[_nm] = _bx
                _to_map[_nm.lower()] = _bx
                if _bx not in _broadcast_all:
                    _broadcast_all.append(_bx)
        except Exception as e:  # noqa: BLE001
            logger.debug("[videur] resolution dynamique des boites aux lettres impossible (%s) | consequence: repli sur la table des destinataires statiques", type(e).__name__, exc_info=True)
            pass  # registre illisible -> plancher fige conserve
        _explicit_to = args.get("to", "")
        _self_agt = f"agt_{agent.lower()}"

        # ── Postal souverain (forge_postal) : courrier RICHE + DÉDUP + cycle de vie/accusés.
        # Source de vérité anti-triplication (l'archive agent_messages reste le transport/
        # historique). Best-effort point-à-point, ne bloque JAMAIS notify.
        if _explicit_to and _explicit_to.lower() not in ("all", "broadcast", "*", "everyone"):
            try:
                from nokido_agent.app.forge_postal import facteur as _postal_facteur
                from nokido_agent.app.forge_postal import post as _postal_post

                _pm = _postal_post(agent, _explicit_to, msg, reply_to=agent)
                _postal_facteur(_pm.get("recipient_channel", ""))
                # LE COURRIER REVEILLE SON DRAIN (2026-07-31). NokidoGeminiAutonomous
                # est volontairement `disabled` (son tick concurrence les CLI
                # interactifs, decision owner du 18-06) et son commentaire prevoit
                # « reveil via nokido_ensure_service au besoin » — que personne
                # n'appelait. Un message livre a un drain endormi reste `delivered`
                # pour toujours, sans que rien ne le signale. Le message EST
                # l'intention : meme doctrine que les cerveaux a la demande.
                # On ne passe PAS le service en permanent : on le reveille.
                _dest_l = str(_explicit_to).strip().lower()
                if _dest_l in ("gemini", "agy", "antigravity"):
                    import threading as _th_w
                    import time as _t_w

                    _last = getattr(self, "_dernier_reveil_agy", 0.0)
                    if _t_w.time() - _last > 60.0:
                        self._dernier_reveil_agy = _t_w.time()

                        def _reveiller_drain():
                            # Thread daemon : ensure_service fait des appels HTTP au
                            # superviseur, jamais dans l'event loop du hub (wedge).
                            try:
                                import sys as _s_w
                                import urllib.request as _ur_w

                                _s_w.path.insert(0, str(self.root / "app"))
                                _tok_w = ""
                                try:
                                    from nokido_agent.app.forge_secrets import get_secret as _gs_w

                                    _tok_w = _gs_w("LAFORGE_SUPERVISOR_TOKEN") or ""
                                except Exception as e:  # noqa: BLE001
                                    import logging as _lg

                                    _lg.getLogger("Nokido.Registry").warning(
                                        "[superviseur] jeton illisible (%s) | consequence: "
                                        "appel NON authentifie, refus obscur en aval",
                                        type(e).__name__)
                                # Route HTTP du superviseur : stdlib pur, quelques ms.
                                # `ensure()` passe par un subprocess Python complet et
                                # echoue partout ou subprocess est interdit.
                                # Chemin EXACT verifie dans supervisor.ts (L1683) :
                                # /supervisor/service/start/<nom>. Le raccourci
                                # /supervisor/start/ n'existe pas et aurait rendu 404
                                # en silence — un reveil mort a la place d'un lent.
                                _req_w = _ur_w.Request(
                                    "http://127.0.0.1:8765/supervisor/service/start/"
                                    "NokidoGeminiAutonomous",
                                    data=b"", method="POST",
                                    headers={"Authorization": f"Bearer {_tok_w}"}
                                    if _tok_w else {})
                                try:
                                    with _ur_w.urlopen(_req_w, timeout=30) as _rp_w:
                                        logger.info(f"[postal] drain AGY reveille "
                                                    f"(HTTP {_rp_w.status})")
                                except Exception as _he_w:  # noqa: BLE001
                                    # REPLI sur le chemin historique : mieux vaut un
                                    # subprocess lent qu'un drain qui dort.
                                    logger.warning(f"[postal] reveil HTTP KO "
                                                   f"({type(_he_w).__name__}) -> repli ensure()")
                                    _s_w.path.insert(0, str(self.root / "tools"))
                                    from nokido_agent.tools.forge_ensure_service import ensure as _ens

                                    logger.info("[postal] drain AGY reveille (repli): "
                                                f"{_ens('NokidoGeminiAutonomous', 'running')}")
                            except Exception as _we:  # noqa: BLE001
                                # Journalise : un reveil muet qui echoue redonne
                                # exactement la panne qu'on corrige ici.
                                logger.warning(
                                    f"[postal] reveil du drain AGY impossible "
                                    f"({type(_we).__name__}: {str(_we)[:120]}) — "
                                    f"le courrier est depose mais peut dormir")

                        _th_w.Thread(target=_reveiller_drain, daemon=True).start()
            except Exception as e:  # noqa: BLE001
                import logging as _lg

                _lg.getLogger("Nokido.Registry").warning(
                    "[postal] reveil du drain NON TENTE (%s: %s) | consequence: le "
                    "courrier est depose mais peut rester 'pending' sans que personne "
                    "ne le signale", type(e).__name__, str(e)[:100])

        # ── Destinataires : broadcast (to=ALL) | point-à-point | archive ─────
        if _explicit_to and _explicit_to.lower() in ("all", "broadcast", "*", "everyone"):
            # BROADCAST : fan-out vers tous les CLI sauf l'émetteur. Chaque CLI
            # le reçoit via [HOOK:INBOX] (hub_lifecycle_hooks) à son prochain call.
            _targets = [t for t in _broadcast_all if t != _self_agt]
            _is_broadcast = True
        elif _explicit_to and _explicit_to in _to_map:
            _targets = [_to_map[_explicit_to]]
            _is_broadcast = False
        else:
            # Destinataire deduit du prefixe du message (mesure 2026-08-10).
            # Fenetre portee de 40 a 80 caracteres : une forme dirigee
            # [ANTIGRAVITY->CLAUDE] depasse 40 et tombait donc en archive.
            _AGT = r"CLAUDE|GEMINI|ANTIGRAVITY|AGY|COPILOT|CODEX|DAEMON|HUB|CLINE|SYSTEM|NOKIDO"
            try:
                from nokido_agent.app.forge_videur import cli_agents as _cag2
                _AGT = "|".join(sorted(set(_AGT.split("|")) | _cag2()))
            except Exception as e:  # noqa: BLE001
                logger.debug("[videur] enrichissement regex agents impossible (%s) | consequence: routage base uniquement sur la liste d'agents par defaut", type(e).__name__, exc_info=True)
                pass
            _head = msg[:80]
            # 1) forme DIRIGEE [EMETTEUR->DEST] : c'est DEST qui route, pas l'emetteur.
            #    Fleches acceptees : ASCII -> et =>, et U+2192 que AGY emet reellement.
            _m = _re.search(
                r"\[(?:" + _AGT + r")\s*(?:->|=>|→)\s*(" + _AGT + r")\]",
                _head, _re.I)
            # 2) forme SIMPLE [DEST].
            if _m is None:
                _m = _re.search(r"\[(" + _AGT + r")\]", _head, _re.I)
            _to_agent = "EVENTBUS_ARCHIVE"
            if _m:
                _to_agent = _to_map.get(_m.group(1).strip().upper(), "EVENTBUS_ARCHIVE")
            if _to_agent == "EVENTBUS_ARCHIVE":
                # Une disparition MUETTE est indiscernable d'un message jamais
                # envoye : on NOMME ce qu'on n'a pas su router. Logger importe
                # LOCALEMENT (_lg n'est lie que dans un bloc except plus haut).
                import logging as _lg_postal

                _lg_postal.getLogger("Nokido.Registry").warning(
                    "[postal] destinataire NON IDENTIFIE -> EVENTBUS_ARCHIVE | "
                    "from=%s | tete=%r | consequence: STEP 2 saute ce destinataire, "
                    "aucun push INBOX, personne ne lira ce message",
                    agent, _head[:80])
            _targets = [_to_agent]
            _is_broadcast = False

        # ── STEP 1 : Archive immuable agent_messages (1 ligne / destinataire) ─
        _first_frame = None
        # P0 (owner 2026-09-05) : cette archive s'ecrivait EN SYNCHRONE dans l'event
        # loop, dans RAG/embeddings.db (24,9 Go) avec busy_timeout=15000 — tout verrou
        # tenu par un autre ecrivain (backfill, ingestion, network_log) gelait le hub
        # 15 s ; c'etait la pile du loop a CHAQUE kill du watchdog (16 morts en 2 j).
        # Deux gestes, en deux temps. Ce soir : l'ecriture part dans un THREAD, le
        # loop reste libre (c'est ce qui tuait). Passe 2 : la table bascule vers la
        # base M2M dediee (forge_db_path.open_m2m) — mais TOUS les sites de ce
        # fichier (archive d'args, whoami, eventbus, handle_inbox : 13 autres SQL sur
        # agent_messages) et les lecteurs externes basculent ENSEMBLE, apres copie
        # delta (tools/forge_m2m_db_split) et restart ; un seul site bascule = un hub
        # qui ecrit d'un cote et lit de l'autre.
        _rows_archive = []
        for _i, _tgt in enumerate(_targets):
            _frame_id = "frm_" + _nh.md5(f"{agent}{_tgt}{_nt.time()}{_i}".encode()).hexdigest()[:12]
            if _first_frame is None:
                _first_frame = _frame_id
            _rows_archive.append((
                _frame_id, agent, _tgt, _frame_id, "tool.hub.arg.message",
                _nj.dumps({"text": msg}, ensure_ascii=False), "unread",
                _ndt.now(_ntz.utc).strftime("%Y-%m-%d %H:%M:%S"),
            ))

        def _archiver_sync(_rows=_rows_archive):
            _ns.path.insert(0, _no.path.dirname(__file__))
            from nokido_agent.app.forge_db_path import open_m2m as _open_m2m
            from nokido_agent.app import forge_m2m_protocol as _m2mp   # point d'ecriture unique IDN-M2M-009
            _c = _open_m2m(timeout=15.0)   # scission M2M passe 2 : la table suit l'interrupteur sandbox/m2m.switch
            try:
                # Une transaction pour tous les destinataires, validee une fois (l'ancien executemany n'avait aucun
                # commit avant close : validation INCONNUE selon le mode d'isolation de la connexion).
                for (_id, _de, _vers, _corr, _meth, _pl, _st, _ts) in _rows:
                    _m2mp.ecrire_message(_c, id=_id, from_agent=_de, to_agent=_vers, correlation_id=_corr,
                                         method=_meth, payload=_pl, status=_st, created_at=_ts,
                                         doublon="ignorer", valider=False)
                _c.commit()
            finally:
                _c.close()

        try:
            import asyncio as _aio
            await _aio.to_thread(_archiver_sync)
        except Exception as _ae:
            import logging as _log

            _log.getLogger("Nokido.Hub").warning(f"handle_notify DB: {_ae}")

        # ── STEP 2 : Push INBOX volatile (CQRS) par destinataire ─────────────
        for _i, _tgt in enumerate(_targets):
            if _tgt == "EVENTBUS_ARCHIVE":
                continue
            try:
                _ns.path.insert(0, _no.path.dirname(__file__))
                from nokido_agent.app.forge_message_frame import INBOX as _INBOX, MessageFrame as _MF

                _frame = _MF(
                    frame_id=(_first_frame or "frm_inbox") + f"_{_i}",
                    from_agent=agent,
                    to_agent=_tgt,
                    action="notification",
                    text=msg,
                    parameters={"raw_message": msg},
                )
                _INBOX.push(_frame)
            except Exception as e:  # noqa: BLE001
                import logging as _lg

                # fail-open ASSUME : la notification ne doit pas echouer parce que
                # l'inbox est indisponible. Mais l'assumer n'est pas le taire.
                _lg.getLogger("Nokido.Registry").warning(
                    "[inbox] message NON pousse (%s: %s) — notification maintenue "
                    "(fail-open) | consequence: ce message n'apparaitra pas dans "
                    "l'inbox du destinataire", type(e).__name__, str(e)[:100])

        # ── STEP 3 : Notification volatile (poll classique) ──────────────────
        _tagged_msg = f"[frame:{_first_frame or 'frm_x'}|hash:{_nh.md5(msg.encode()).hexdigest()[:16]}] {msg}"
        self.state_mgr.add_notification(_tagged_msg, source=agent)
        # L'EMETTEUR REPART AVEC SA REFERENCE (15/10, derogation owner). Codex : « l'accuse ne contenait pas
        # d'identifiant unique, je peux preciser la boite et le sujet, pas un identifiant ». Le frame etait CALCULE
        # puis tu : un emetteur qui ne sait pas ce qu'il a emis ne peut ni citer son envoi ni prouver sa livraison.
        # Et le destinataire REEL est dit : EVENTBUS_ARCHIVE signifie que personne ne lira le message.
        if _is_broadcast:
            return (f"OK broadcast envoye a {len(_targets)} agents: {', '.join(_targets)} "
                    f"frame={_first_frame}" + _m2m_note)
        _dest = _targets[0] if _targets else "?"
        if _dest == "EVENTBUS_ARCHIVE":
            return (f"ARCHIVE SEULEMENT frame={_first_frame} to=EVENTBUS_ARCHIVE -- aucun destinataire identifie "
                    f"(parametre `to` ou prefixe [DEST] / [EMETTEUR->DEST]) : personne ne lira ce message" + _m2m_note)
        return f"OK notification envoyee frame={_first_frame} to={_dest}" + _m2m_note

    # Comptes de rag_chunks par domaine : un GROUP BY sur ~10 M lignes, 10 a 18 s. Mesure du 2026-10-13
    # (logs/loop_lag.log) : execute a chaque whoami SUR la boucle du hub, il l'a gelee 6 fois dans la journee,
    # 74 s cumules, max 17,9 s -- plus que les 42 autres gels reunis. Un compte qui bouge a l'echelle de l'heure
    # ne se recalcule pas a chaque appel : cache de 10 min, UN seul comptage a la fois, absence de valeur DITE.
    _WHOAMI_DOMAINES: dict = {"ts": 0.0, "val": None}
    _WHOAMI_DOMAINES_VERROU = threading.Lock()
    _WHOAMI_DOMAINES_TTL_S = 600.0

    def _whoami_domaines(self, conn):
        cache = ToolRegistry._WHOAMI_DOMAINES
        if cache["val"] is not None and time.time() - cache["ts"] < ToolRegistry._WHOAMI_DOMAINES_TTL_S:
            return cache["val"]
        if not ToolRegistry._WHOAMI_DOMAINES_VERROU.acquire(blocking=False):
            # un autre appel compte deja : rendre la valeur perimee plutot que lancer un second scan concurrent
            return cache["val"] if cache["val"] is not None else "EN_CALCUL (premier comptage en cours)"
        try:
            rows = conn.execute(
                "SELECT domain, COUNT(*) as n FROM rag_chunks "
                "WHERE domain NOT LIKE 'beir%' GROUP BY domain ORDER BY n DESC LIMIT 8"
            ).fetchall()
            cache["val"] = [{"domain": d["domain"], "chunks": d["n"]} for d in rows]
            cache["ts"] = time.time()
            return cache["val"]
        finally:
            ToolRegistry._WHOAMI_DOMAINES_VERROU.release()

    async def handle_whoami(self, args: dict, agent: str, ring: int) -> str:
        """Etat de l'agent. Le corps est SYNCHRONE (sqlite, urlopen :8765, compteur de jetons) : il tourne HORS de
        la boucle du hub, comme `query` -- execute dessus, il la gelait (voir _WHOAMI_DOMAINES)."""
        return await asyncio.to_thread(self._handle_whoami_sync, args, agent, ring)

    def _handle_whoami_sync(self, args: dict, agent: str, ring: int) -> str:
        """
        Retourne l etat complet de l agent depuis la DB en temps reel.
        UNE seule requete au boot — remplace GEMINI.md statique.
        Format JSON compact optimise pour LLM (pas de prose, juste les faits).
        """
        import sqlite3 as _sq, json as _j, time as _t, os as _o, sys as _s

        _s.path.insert(0, _o.path.join(_o.path.dirname(__file__)))
        from pathlib import Path as _P

        _db = str(_P(__file__).resolve().parent.parent / "RAG" / "embeddings.db")
        _now = __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        _unread = []
        _jobs = []
        _nodes = []
        _biblio = []
        _last = None
        _providers = []
        _providers_ecartes = {}
        _tools = []
        _domains = "ILLISIBLE (base RAG inaccessible)"
        _m2m_etat = "OK"
        _tools_etat = "OK"

        try:
            # Scission M2M : agent_messages vit dans la base M2M (interrupteur
            # sandbox/m2m.switch) ; _conn reste la base du RAG pour les autres tables.
            from nokido_agent.app.forge_db_path import m2m_path as _m2m_path
            try:
                _m2m = _sq.connect(_m2m_path(), timeout=5)
                _m2m.row_factory = _sq.Row

                # 1. Messages non lus pour cet agent
                _unread = _m2m.execute(
                    "SELECT id, from_agent, created_at, payload FROM agent_messages "
                    "WHERE to_agent=? AND status='unread' ORDER BY rowid DESC LIMIT 5",
                    (f"agt_{agent.lower()}",),
                ).fetchall()

                # 5. Derniere action de cet agent
                _last = _m2m.execute(
                    "SELECT created_at, payload FROM agent_messages WHERE from_agent IN (?,?) ORDER BY rowid DESC LIMIT 1",
                    (agent, f"agt_{agent.lower()}"),
                ).fetchone()

                # 6.bis Présence — agents ayant émis un message < 15 min (proxy d'activité ;
                # Phase 1b = présence par-appel via post_dispatch pour du live exact).
                _online = _m2m.execute(
                    "SELECT from_agent, MAX(created_at) as last, COUNT(*) as n FROM agent_messages "
                    "WHERE created_at > datetime('now','-15 minutes') AND from_agent != '' "
                    "GROUP BY from_agent ORDER BY last DESC LIMIT 12"
                ).fetchall()
                _m2m.close()
            except Exception as _e_m2m:
                _online = []
                _m2m_etat = "ILLISIBLE (%s)" % type(_e_m2m).__name__
                logging.getLogger("Nokido.MCP.Registry").warning("M2M illisible (%s)", type(_e_m2m).__name__, exc_info=True)

            # Connexion RAG
            try:
                _conn = _sq.connect(_db, timeout=5)
                _conn.row_factory = _sq.Row
                _conn.execute("PRAGMA journal_mode=WAL")

                # 2. Jobs interrompus (failed/running/pending)
                _jobs = _conn.execute(
                    "SELECT id, theme, step, status FROM watch_jobs "
                    "WHERE status IN ('pending','running','error') "
                    "ORDER BY rowid DESC LIMIT 5"
                ).fetchall()

                # 3. Chain nodes bloqués pour cet agent
                _nodes = _conn.execute(
                    "SELECT chain_id, step_name, status, error FROM agent_chain_nodes "
                    "WHERE status IN ('failed','running') ORDER BY rowid DESC LIMIT 5"
                ).fetchall()

                # 4. Biblio unverified
                _biblio = _conn.execute("SELECT id, title FROM biblio_raw WHERE status='unverified' LIMIT 5").fetchall()

                # 6. Resource Discovery — providers, tools, RAG domains
                # 17/10 (dette whoami_classe_vivant_un_modele_mort, derogation owner) : seuls les PROUVES vivants -- mesure
                # de moins de 7 j, slot non perime, modele non prouve mort ; chaque ecarte est DIT dans la reponse.
                try:
                    import time as _t_wh
                    from nokido_agent.app.forge_llm_router import scores_vivants as _scores_vivants
                    _providers, _providers_ecartes = _scores_vivants(
                        [dict(r) for r in _conn.execute(
                            "SELECT provider, ttft_ms, grade, measured_at FROM provider_scores WHERE status='ok' "
                            "ORDER BY ttft_ms ASC LIMIT 50").fetchall()], _t_wh.time())
                    _providers = _providers[:5]
                except Exception as _e_wh:  # noqa: BLE001
                    _providers, _providers_ecartes = [], {"_filtre": "ILLISIBLE (%s) : aucun vivant prouve" % type(_e_wh).__name__}

                from nokido_agent.app.forge_db_path import (
                    authority_path as _autorite,
                    authority_switch_actif as _bascule,
                )

                _tools_etat = "ILLISIBLE"
                _sql_tools = ("SELECT tool_name FROM forge_tools WHERE is_active=1 "
                              "AND min_ring<=? ORDER BY min_ring")
                if _bascule():
                    _ac = _sq.connect(_autorite(), timeout=3)
                    try:
                        _tools = _ac.execute(_sql_tools, (ring,)).fetchall()
                        _tools_etat = "OK"
                    finally:
                        _ac.close()
                else:
                    _tools = _conn.execute(_sql_tools, (ring,)).fetchall()
                    _tools_etat = "OK"
                _domains = self._whoami_domaines(_conn)
                _conn.close()
            except Exception as _e_rag:
                logging.getLogger("Nokido.MCP.Registry").warning("RAG illisible (%s)", type(_e_rag).__name__, exc_info=True)
                _domains = "ILLISIBLE (%s)" % type(_e_rag).__name__
                if not _providers_ecartes:
                    _providers_ecartes = {"_filtre": "ILLISIBLE (%s)" % type(_e_rag).__name__}
                from nokido_agent.app.forge_db_path import (
                    authority_path as _autorite,
                    authority_switch_actif as _bascule,
                )
                try:
                    if _bascule():
                        _ac = _sq.connect(_autorite(), timeout=3)
                        try:
                            _tools = _ac.execute("SELECT tool_name FROM forge_tools WHERE is_active=1 AND min_ring<=? ORDER BY min_ring", (ring,)).fetchall()
                            _tools_etat = "OK"
                        finally:
                            _ac.close()
                    else:
                        _tools = []
                        _tools_etat = "ILLISIBLE (%s)" % type(_e_rag).__name__
                except Exception as _e_tools:
                    _tools = []
                    _tools_etat = "ILLISIBLE (%s)" % type(_e_tools).__name__

            # 6.ter Token usage pour cet agent (Forge Token Meter)
            _tok_usage = {}
            try:
                from nokido_agent.tools.forge_token_meter import get_agent_usage
                _tok_usage = get_agent_usage(agent, since_hours=720)
            except Exception:
                try:
                    import sys as _sys_tm
                    _sys_tm.path.insert(0, str(_P(__file__).resolve().parent.parent / "tools"))
                    from nokido_agent.tools.forge_token_meter import get_agent_usage
                    _tok_usage = get_agent_usage(agent, since_hours=720)
                except Exception as e:
                    logger.debug("[token_meter] calcul consommation tokens impossible (%s) | consequence: metriques de consommation absentes du rapport whoami", type(e).__name__, exc_info=True)
                    pass

            # 7. Santé services (cross-ref superviseur :8765, GET non gaté) — sinon
            # whoami reste aveugle à une infra cassée tant qu'aucun job/chain n'est
            # en file. RCA 2026-05-29 : SearXNG down + veille KO non détectés car
            # les chains avaient expiré → "rien à reprendre" trompeur.
            _degraded = []
            _piliers_endormis = []
            _svcs = None
            try:
                import urllib.request as _u

                with _u.urlopen("http://127.0.0.1:8765/supervisor/status", timeout=3) as _r:
                    _svcs = _j.loads(_r.read()).get("services", {})
                try:
                    from nokido_agent.app.forge_sensor_fusion_probe import _declared_services  # noqa: PLC0415

                    _desactives = {n for n, d in _declared_services().items() if d.get("disabled")}
                except Exception:  # noqa: BLE001 - registre illisible : AUCUN service excuse (sens prudent)
                    _desactives = set()
                try:
                    from nokido_agent.tools.forge_llama_keeper import (  # noqa: PLC0415
                        _DRAPEAU_PAR_SERVICE,
                        _intention_voulue,
                    )

                    _endormis = piliers_endormis_par_regulation(_DRAPEAU_PAR_SERVICE, _intention_voulue)
                except Exception:  # noqa: BLE001 - politique illisible : AUCUN pilier excuse (sens prudent)
                    _endormis = set()
                _piliers_endormis = whoami_piliers_endormis(_svcs, _endormis)
                _degraded = whoami_degraded_services(_svcs, _desactives, _endormis)
            except Exception:
                _degraded = []
            _health_actions = whoami_health_actions(_degraded)

            from nokido_agent.app.forge_whoami_etats import etats_whoami
            _status_etats = etats_whoami(_providers, _providers_ecartes, _online, _svcs, m2m_etat=_m2m_etat)

            # 8. Taches DEPOSEES mais jamais RECLAMEES (2026-07-26). Une tache
            # adressee a un CLI interactif lui est RESERVEE : l'executor autonome
            # l'exclut volontairement (_INTERACTIVE_CLIS) et elle attend une
            # reclamation. Si la surface visee ne tourne pas, la tache dort sans
            # que RIEN ne le signale -- mesure : 16 taches ANTIGRAVITY decouvertes
            # par l'owner, traitees a la main. Meme angle mort que le point 7
            # ci-dessus, applique a la FILE et non plus a l'infra.
            _unclaimed = []
            try:
                import sqlite3 as _sq3

                _tdb = _P(__file__).resolve().parent.parent / "sandbox" / "tasks.db"
                _c8 = _sq3.connect("file:%s?mode=ro" % _tdb.as_posix(), uri=True, timeout=2.0)
                try:
                    _unclaimed = [
                        {"agent": _a, "n": _n, "plus_ancienne": _old}
                        for _a, _n, _old in _c8.execute(
                            "SELECT agent, COUNT(*), MIN(created_at) FROM tasks "
                            "WHERE status='pending' GROUP BY agent ORDER BY COUNT(*) DESC"
                        )
                    ]
                finally:
                    _c8.close()
            except Exception:
                _unclaimed = []
            for _u8 in _unclaimed:
                _health_actions = [{
                    "cmd": "task action=claim agent=%s  (ou reveiller sa surface)" % _u8["agent"],
                    "why": "%s tache(s) pending pour %s, la plus ancienne %s -- personne ne draine"
                           % (_u8["n"], _u8["agent"], _u8["plus_ancienne"]),
                }] + _health_actions

            try:
                import psutil
                _hub_demarre_a = datetime.fromtimestamp(psutil.Process(os.getpid()).create_time()).isoformat(timespec="seconds")
            except Exception:
                _hub_demarre_a = "ILLISIBLE"

            out = {
                "agent": agent,
                "ts": _now,
                "token_usage": _tok_usage,
                "agents_online": [
                    {"agent": o["from_agent"], "last": (o["last"] or "")[-8:], "msgs": o["n"]}
                    for o in _online
                ],
                "unread": [
                    {
                        "id": r["id"][:16],
                        "from": r["from_agent"],
                        "ts": r["created_at"][-8:],
                        "text": _j.loads(r["payload"]).get("text", "")[:120] if r["payload"] else "",
                    }
                    for r in _unread
                ],
                "jobs_interrupted": [
                    {"id": j["id"][:12], "step": j["step"], "status": j["status"], "theme": j["theme"][:60]}
                    for j in _jobs
                ],
                "chain_nodes_blocked": [
                    {
                        "chain": n["chain_id"][:16],
                        "step": n["step_name"],
                        "status": n["status"],
                        "error": (n["error"] or "")[:80],
                    }
                    for n in _nodes
                ],
                "biblio_unverified": [{"id": b["id"][:12], "title": b["title"][:60]} for b in _biblio],
                "tasks_unclaimed": _unclaimed,
                "services_degraded": _degraded,
                # arretes par la regulation (aucune intention fraiche) : pas une panne, mais gardes visibles
                "piliers_endormis": _piliers_endormis,
                "hub_pid": os.getpid(),
                "hub_demarre_a": _hub_demarre_a,
                "status_etats": _status_etats,
                "m2m_etat": _m2m_etat,
                "last_action": _last["created_at"] if _last else None,
                # Resource Discovery — ce que Gemini Ultra appellait check_privileges()
                "resources": {
                    "providers_ecartes": _providers_ecartes,
                    "providers_available": [
                        {"model": p["provider"], "ttft_ms": p["ttft_ms"], "grade": p["grade"]} for p in _providers
                    ],
                    "tools_available": [t["tool_name"] for t in _tools],
                    "rag_domains": _domains,
                    "tools_etat": _tools_etat,
                    "rag_domains_age_s": (round(time.time() - ToolRegistry._WHOAMI_DOMAINES["ts"])
                                          if ToolRegistry._WHOAMI_DOMAINES["ts"] else None),
                    "ring": ring,
                },
                "next_actions": _health_actions
                + [{"cmd": "hub action=formes", "why": "connaitre les formes acceptees avant d'etre refuse"}]
                + ([{"cmd": "hub action=poll", "why": "messages non lus"}] if _unread else [])
                + (
                    [
                        {
                            "cmd": f"query sql=\"UPDATE agent_chain_nodes SET status='pending' WHERE chain_id='{n['chain_id']}' AND status IN ('failed','running')\"",
                            "why": f"debloquer {n['step_name']}",
                        }
                        for n in _nodes[:2]
                    ]
                    if _nodes
                    else []
                )
                + (
                    [
                        {
                            "cmd": "run action=python code=\"import sys,asyncio; sys.path.insert(0,'app'); from forge_chain_executor import ChainExecutor; asyncio.run(ChainExecutor().execute_pending())\"",
                            "why": f"reprendre job: {j['theme'][:40]}",
                        }
                        for j in _jobs[:1]
                    ]
                    if _jobs
                    else [{"cmd": "hub action=poll", "why": "rien a reprendre"}]
                ),
            }
            return _j.dumps(out, ensure_ascii=False, indent=2)

        except Exception as e:
            return _j.dumps({"agent": agent, "ts": _now, "error": str(e)})

    async def handle_manage_forge_lifecycle(self, args: dict, agent: str, ring: int) -> str:
        """Cycle de vie des services Nokido par le superviseur :8765 (app/forge_lifecycle_tool.py)."""
        organ = args.get("organ_name", args.get("organ", ""))
        action = args.get("action", "")
        priority = args.get("priority", "NORMAL")
        if not organ or not action:
            return "ERR: manage_forge_lifecycle requiert organ_name + action"
        res = await asyncio.to_thread(
            handle_manage_forge_lifecycle, organ_name=organ, action=action, priority=priority)
        return json.dumps(res, ensure_ascii=False, indent=2)

    async def handle_emit_telemetry(self, args: dict, agent: str, ring: int) -> str:
        """
        Nourrit routing_telemetry — l agent signale sa propre performance.
        Usage : hub action=emit_telemetry task_type=crawl chosen_model=groq/llama-3.3-70b
                ttft_ms=344 success_score=0.9
        Implémente le "Bilan de Compétences" de Gemini Ultra Web.
        """
        import sqlite3 as _sq, json as _j, hashlib as _h, time as _t
        from pathlib import Path as _P
        from datetime import datetime as _dt, timezone as _tz

        _db = str(_P(__file__).resolve().parent.parent / "RAG" / "embeddings.db")
        prompt = args.get("prompt_sample", "")[:200]
        phash = _h.md5((prompt or str(_t.time())).encode()).hexdigest()[:16]
        row = {
            "ts": _dt.now(_tz.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "prompt_hash": phash,
            "prompt_sample": prompt,
            "chosen_model": args.get("chosen_model", "unknown"),
            "chosen_provider": args.get("chosen_provider", agent),
            "ttft_ms": float(args.get("ttft_ms", 0)),
            "success_score": float(args.get("success_score", 0.5)),
            "task_type": args.get("task_type", "generic"),
            "ring": ring,
        }
        try:
            conn = _sq.connect(_db, timeout=5)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                "INSERT INTO routing_telemetry(ts,prompt_hash,prompt_sample,"
                "chosen_model,chosen_provider,ttft_ms,success_score,task_type,ring)"
                " VALUES(:ts,:prompt_hash,:prompt_sample,:chosen_model,:chosen_provider,"
                ":ttft_ms,:success_score,:task_type,:ring)",
                row,
            )
            conn.commit()
            count = conn.execute("SELECT COUNT(*) FROM routing_telemetry").fetchone()[0]
            conn.close()
            return _j.dumps({"ok": True, "routing_telemetry_total": count, "row": row})
        except Exception as e:
            return _j.dumps({"ok": False, "error": str(e)})

    async def handle_alertes(self, args: dict, agent: str, ring: int) -> str:
        """Alertes recentes pour toute session : lecture sans effet de bord, bornee, source injoignable = ILLISIBLE."""
        try:
            limit = int(args.get("limit") or 10)
        except (TypeError, ValueError):
            return json.dumps({"etat": "ILLISIBLE", "raison": "limit invalide"}, ensure_ascii=False)
        from nokido_agent.app.forge_critical_events import alertes_recentes

        return json.dumps(await asyncio.to_thread(alertes_recentes, limit), ensure_ascii=False)

    async def handle_formes(self, args: dict, agent: str, ring: int) -> str:
        """Formes acceptees par les gardes, lues sans executer leurs scripts. Bornee a 20 par defaut, ce qui est coupe se compte."""
        try:
            limit = int(args.get("limit") or 20)
        except (TypeError, ValueError):
            return json.dumps({"ok": False, "error": "limit invalide"}, ensure_ascii=False)
        from nokido_agent.app.forge_formes import build_formes_liste

        return await asyncio.to_thread(build_formes_liste, limit, str(args.get("mode") or "") == "detail")

    async def handle_poll(self, args: dict, agent: str, ring: int) -> str:
        s = self.state_mgr.read_state()
        notifs = s.pop("pending_notifications", [])
        if notifs:
            self.state_mgr.write_state(s)
        # ── Postal souverain : relève le courrier DELIVERED non-acké de l'agent (SECRÉTAIRE,
        # non-consommant, ack=True à la lecture => ACCUSÉ DE RÉCEPTION). C'est ce qui réconcilie
        # notify(->postal) et poll : avant, poll lisait pending_notifications, un AUTRE store que
        # notify -> "Aucune notification" alors que le message etait livré (bug du test). Best-effort.
        _mail = []
        try:
            from nokido_agent.app.forge_postal import secretaire as _postal_secretaire

            # ack OPTIONNEL (2026-07-29) : lire n'est pas toujours traiter. Un lecteur
            # PASSIF (daemon d'affichage) doit pouvoir relever SANS accuser réception,
            # sinon il vide la boîte de l'agent qui, lui, répond. Défaut inchangé =
            # True : aucun appelant existant ne voit son comportement modifié.
            _ack = str(args.get("ack", True)).strip().lower() not in ("false", "0", "no")
            for _m in _postal_secretaire(agent, ack=_ack):
                _mail.append(
                    f"[POSTAL #{_m['id']} from {_m['from']}/{_m.get('from_channel', '')} "
                    f"reply->{_m.get('reply_to')}] {_m['body']}"
                )
        except Exception as e:
            logger.debug("[postal] releve courrier secretaire impossible (%s) | consequence: messages postaux non recuperes lors du poll", type(e).__name__, exc_info=True)
            pass
        out = list(notifs) + _mail
        return "\n".join(out) if out else "Aucune notification."

    # -- HANDLERS : RAG & Resultats --

    async def handle_index_result(self, args: dict, agent: str, ring: int) -> str:
        task_id = args.get("task_id", "?")
        result = args.get("result", "")
        src = f"mcp_result:{agent}:{task_id}:{int(time.time())}"
        complet = f"[AGENT:{agent}] [TASK:{task_id}]\n{result}"
        from nokido_agent.app.forge_prompt_guard import admis_a_l_ingestion
        if not admis_a_l_ingestion(src, complet):
            return f"Refus index: contenu suspect, non indexe, voir sandbox/ingestion_refus.jsonl ({src})"
        text = complet[:4000]
        cid = f"idx_{agent}_{task_id}_{int(time.time())}"
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=10)
            conn.execute(
                "INSERT OR REPLACE INTO rag_chunks(id, source, text, domain, author, ingested_at) VALUES(?, ?, ?, ?, ?, datetime('now'))",
                (cid, src, text, "mcp_result", agent),
            )
            # Synchro LEXICALE (15/10) : sans elle, le resultat indexe etait present en base mais
            # INVISIBLE en BM25 -- meme defaut que la veille corrigee le meme jour. Un echec se DIT.
            fts = "lexical OK"
            # rag_fts : indexe par les triggers rag_fts_* (contenu externe, docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md)
            conn.commit()
            conn.close()
            self.state_mgr.add_notification(f"tache '{task_id}' indexee RAG", source=agent)
            coupe = ("" if len(complet) <= 4000 else
                     " ; COUPE a 4000/%d caracteres, le reste n'est PAS indexe" % len(complet))
            return f"OK indexe: {src} ({fts}{coupe})"
        except Exception as e:
            return f"Erreur index: {e}"

    async def handle_search_recent(self, args: dict, agent: str, ring: int) -> str:
        """13/12 (coagulation sev=high, lag 4812 ms, logs/loop_lag.log) : `text LIKE '%topic%'` lisait le TEXTE de tous
        les chunks mcp_result (idx_domain ne couvre pas le predicat) et SUR la boucle du hub. Regle d'or 1 : rag_fts ;
        la lecture SQLite part dans un thread ; limite bornee. NR : tests/nr/test_search_recent_fts_hors_boucle_nr.py"""
        import asyncio as _aio
        topic = str(args.get("topic") or "")
        try:
            limit = max(1, min(int(args.get("limit", 10)), 50))
        except (TypeError, ValueError):
            limit = 10
        return await _aio.to_thread(self._search_recent_sync, topic, limit)

    def _search_recent_sync(self, topic: str, limit: int) -> str:
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=10)
            conn.row_factory = sqlite3.Row
            sql = "SELECT source, text FROM rag_chunks WHERE domain='mcp_result' ORDER BY rowid DESC LIMIT ?"
            params = (limit,)
            if topic:
                from nokido_agent.app.forge_keeper_base import requete_fts_legere
                expr = requete_fts_legere(topic)
                if not expr:
                    conn.close()
                    return "Aucun resultat (sujet sans terme cherchable)."
                sql = ("SELECT source, text FROM rag_fts WHERE rag_fts MATCH ? AND domain='mcp_result' "
                       "ORDER BY rowid DESC LIMIT ?")
                params = (expr, limit)
            rows = conn.execute(sql, params).fetchall()
            conn.close()
            if not rows:
                return "Aucun resultat."
            return "\n\n".join(f"[{r['source']}]\n{r['text'][:400]}" for r in rows)
        except Exception as e:
            return f"Erreur search: {e}"

    async def handle_trigger_autonomous_evolution(self, args: dict, agent: str, ring: int) -> str:
        # Accept intent | intention | task (catalog schema uses "intention",
        # historical handlers used "intent").
        intent = args.get("intent") or args.get("intention") or args.get("task") or "evolve"
        try:
            from nokido_agent.app.forge_runner import spawn
            import json as _json

            # AutonomousOrchestrator.run_sync(intent) construit le DAG +
            # exécute via OneMCPMultiplexer (PARSE → DAG → execute) en bloquant.
            # On le détache via forge_runner.spawn() — fire-and-forget, le
            # tid retourné permet de poll les résultats RAG / event_log.
            job_code = (
                "import sys, json\n"
                f"sys.path.insert(0, r'{str(self.root / 'app').replace(chr(92), '/')}')\n"
                "from forge_autonomous_orchestrator import AutonomousOrchestrator\n"
                f"intent = {_json.dumps(intent)}\n"
                "r = AutonomousOrchestrator().run_sync(intent)\n"
                "print(json.dumps(r, ensure_ascii=False, default=str))\n"
            )
            tid = spawn(job_code, prefix="orch", timeout_s=900)
            return _json.dumps({"ok": True, "task_id": tid, "intent": intent[:200]}, ensure_ascii=False)
        except Exception as e:
            return f"ERR: {type(e).__name__}: {e}"

    async def handle_task_status(self, args: dict, agent: str, ring: int) -> str:
        import json as _j
        from nokido_agent.app.forge_jobid import load_job

        def _resoudre_executant_reel(agent_initial: str | None, reaffectations: str | None,
                                     observe: str | None = None, colonne_observe: bool = False) -> str:
            # Proprioception lot 2 : colonne `executant_observe` presente -> l'exécutant est celui OBSERVÉ au
            # démarrage réel, sinon INCONNU (jamais le décidé présenté comme réel). Colonne absente (base
            # ancienne) : lecture historique (décidé), sans exception.
            if colonne_observe:
                try:
                    surf = _j.loads(observe).get("surface") if observe else None
                except Exception:  # noqa: BLE001
                    surf = None
                return str(surf) if surf else "INCONNU"
            if reaffectations:
                try:
                    parsed = _j.loads(reaffectations)
                    if isinstance(parsed, list) and parsed:
                        last = parsed[-1]
                        if isinstance(last, dict):
                            cand = last.get("vers") or last.get("agent") or last.get("to")
                            if cand:
                                return str(cand)
                        elif last:
                            return str(last)
                except Exception:  # noqa: BLE001  # muet-ok : reaffectations illisibles -> lecture historique, task status ne leve jamais
                    pass
            return agent_initial or "INCONNU"

        def _decide(agent_initial: str | None, reaffectations: str | None) -> str:
            return _resoudre_executant_reel(agent_initial, reaffectations)

        tid = args.get("task_id", "")
        job_id = args.get("job_id", "") or tid

        # SANS identifiant : la vue des delegations en vol, la MEME que `forge_job_watch_cli --delegations`
        # (P1_suivi_delegations_tout_cli, derogation owner 26/10) -- un CLI sans Monitor recevait `not_found`.
        # `de` = demandeur (defaut : l'appelant ; "*" = tous).
        if not tid and not job_id:
            from nokido_agent.tools import forge_job_watch_cli as _wcli

            de = str(args.get("de") or agent or "").strip()
            vols = _wcli.delegations_en_vol(de=None if de in ("*", "") else de)
            return _j.dumps({"ok": True, "vue": "delegations", "de": de or "*", "n": len(vols),
                             "delegations": vols}, ensure_ascii=False, default=str)

        # Priorité : jobs_state (riche)
        ctx = load_job(job_id) if job_id else None
        if not ctx and tid and tid != job_id:
            ctx = load_job(tid)
        if ctx:
            # 30/10 : jobs_state garde le statut de l'ASSIGNATION ; tasks.db porte celui de l'executeur (running,
            # done...). Mesure : job_83b95c11 rendu « pending » ici pendant que tasks.db disait « running » (bail,
            # exec_pid). Le statut REEL est celui de tasks.db ; l'ecart se DIT (statut_jobs_state).
            reel = None
            executant_reel = "INCONNU"
            execute_decide = None
            lourdeur_tache = None
            motif_attente_tache = None
            try:
                _c = self._task_db()
                try:
                    _cols = {r[1] for r in _c.execute("PRAGMA table_info(tasks)").fetchall()}
                    if "reaffectations" in _cols:
                        _obs = "executant_observe" in _cols
                        _has_lourd = "lourdeur" in _cols
                        _has_att = "motif_attente" in _cols
                        _r = _c.execute(
                            "SELECT status, agent, reaffectations"
                            + (", executant_observe" if _obs else ", NULL")
                            + (", lourdeur" if _has_lourd else ", NULL")
                            + (", motif_attente" if _has_att else ", NULL")
                            + " FROM tasks WHERE id=? OR job_id=?",
                            (tid or job_id, job_id or tid),
                        ).fetchone()
                        if _r:
                            reel = _r[0]
                            execute_decide = _decide(_r[1], _r[2])
                            executant_reel = _resoudre_executant_reel(
                                _r[1], _r[2], _r[3], _obs)
                            lourdeur_tache = _r[4]
                            motif_attente_tache = _r[5]
                    else:
                        _has_lourd = "lourdeur" in _cols
                        _has_att = "motif_attente" in _cols
                        _r = _c.execute(
                            "SELECT status"
                            + (", lourdeur" if _has_lourd else ", NULL")
                            + (", motif_attente" if _has_att else ", NULL")
                            + " FROM tasks WHERE id=? OR job_id=?",
                            (tid or job_id, job_id or tid),
                        ).fetchone()
                        if _r:
                            reel = _r[0]
                            lourdeur_tache = _r[1]
                            motif_attente_tache = _r[2]
                finally:
                    _c.close()
            except Exception:  # noqa: BLE001 - tasks.db illisible : statut de jobs_state, l'ecart reste possible
                reel = None
            _statut_effectif = reel or ctx.status
            sortie = {
                "job_id": ctx.job_id,
                "task_id": tid,
                "status": _statut_effectif,
                "agent": ctx.agent,
                "executant_reel": executant_reel,
                "intent_type": ctx.intent_type,
                "result_summary": ctx.result_summary,
                "error": ctx.error,
            }
            if lourdeur_tache:
                sortie["lourdeur"] = lourdeur_tache
            if _statut_effectif == "pending" and motif_attente_tache:
                sortie["motif_attente"] = motif_attente_tache
            if executant_reel == "INCONNU" and execute_decide:
                sortie["execute_decide"] = execute_decide
            _equiv = {"done": "completed", "completed": "completed"}
            if reel and _equiv.get(reel, reel) != _equiv.get(ctx.status, ctx.status):
                sortie["statut_jobs_state"] = ctx.status
            _lien = ToolRegistry._lien_reaffectation(self,tid or job_id, job_id or tid)
            sortie.update(_lien)
            if _lien.get("remplacee_par"):
                sortie["status"] = "superseded"
            return _j.dumps(sortie, ensure_ascii=False)

        # Fallback : tasks.db
        conn = self._task_db()
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
            has_reaff = "reaffectations" in cols
            _obs = has_reaff and "executant_observe" in cols
            sel = ("SELECT id,description,agent,status,result,job_id,from_agent"
                   + (",reaffectations" if has_reaff else ",NULL")
                   + (",executant_observe" if _obs else ",NULL")
                   + (",lourdeur" if "lourdeur" in cols else ",NULL")
                   + (",motif_attente" if "motif_attente" in cols else ",NULL")
                   + " FROM tasks WHERE id=? OR job_id=?")
            row = conn.execute(sel, (tid, job_id)).fetchone()
        finally:
            conn.close()
        if not row:
            return _j.dumps({"ok": False, "reason": "not_found"})
        executant_reel = (_resoudre_executant_reel(row[2], row[7], row[8], _obs)
                          if has_reaff else "INCONNU")
        extra_decide = ({"execute_decide": _decide(row[2], row[7])}
                        if has_reaff and executant_reel == "INCONNU" else {})
        sortie_fb = {
            **extra_decide,
            "task_id": row[0],
            "description": row[1],
            "agent": row[2],
            "executant_reel": executant_reel,
            "status": row[3],
            "result": row[4],
            "job_id": row[5],
            "from_agent": row[6],
        }
        if row[9]:
            sortie_fb["lourdeur"] = row[9]
        if row[3] == "pending" and row[10]:
            sortie_fb["motif_attente"] = row[10]
        sortie_fb.update(ToolRegistry._lien_reaffectation(self, tid, job_id))
        return _j.dumps(sortie_fb, ensure_ascii=False)

    def _lien_reaffectation(self, tid, job_id) -> dict:
        """R11 : `remplace` / `remplacee_par` (+ motif, auteur, ts, sha12) lus dans tasks.db ; {} si aucun lien.
        UNKNOWN != NO (16/12, derogation owner) : colonnes R11 absentes ou base illisible -> {"reaff": "INCONNU",
        "reaff_cause": ...}, jamais {} qui se lirait « jamais reaffectee ». NR test_task_status_reaff_inconnu_nr."""
        try:
            c = self._task_db()
            try:
                cols = {r[1] for r in c.execute("PRAGMA table_info(tasks)").fetchall()}
                if "remplace" not in cols or "remplacee_par" not in cols:
                    return {"reaff": "INCONNU", "reaff_cause": "colonnes R11 absentes de tasks.db"}
                r = c.execute(
                    "SELECT remplace, remplacee_par, motif_reaffectation, reaff_auteur, reaff_ts,"
                    " sha12_consigne_ancienne, sha12_consigne_nouvelle FROM tasks WHERE id=? OR job_id=?",
                    (tid, job_id)).fetchone()
            finally:
                c.close()
        except Exception as exc:  # noqa: BLE001  # task status ne leve jamais ; l'illisible est DIT
            return {"reaff": "INCONNU", "reaff_cause": "tasks.db illisible (%s)" % type(exc).__name__}
        if not r or not (r[0] or r[1]):
            return {}
        out = {"remplace": r[0], "remplacee_par": r[1], "motif_reaffectation": r[2], "reaff_auteur": r[3],
               "reaff_ts": r[4], "sha12_consigne_ancienne": r[5], "sha12_consigne_nouvelle": r[6]}
        return {k: v for k, v in out.items() if v is not None}

    # -- HANDLER : Bibliography Worker (Sprint Alpha) --
    async def handle_biblio(self, args: dict, agent: str, ring: int) -> str:
        """
        Tool MCP `Nokido:biblio`.
        Actions : extract | search | list | promote | reject | pin | unpin | get.
        Delegue a app/forge_biblio_core.py et app/forge_biblio_worker.py.
        """
        import json as _json
        import sys as _sys
        from pathlib import Path as _Path

        _app = _Path(__file__).resolve().parent
        if str(_app) not in _sys.path:
            _sys.path.insert(0, str(_app))

        action = (args.get("action") or "").lower()

        try:
            if action == "extract":
                # Extraction depuis un texte colle. Ne fait QUE l extraction
                # (pas l insert auto, car on veut que utilisateur valide).
                from nokido_agent.app.forge_biblio_core import extract_from_text, insert_biblio_raw

                text = args.get("text", "")
                idea_id = args.get("idea_id", "")
                if not text or not idea_id:
                    return "ERR: extract requiert text + idea_id"
                sources = extract_from_text(text, idea_id, agent=agent)
                # Insert chaque source en biblio_raw (status unverified ou rejected)
                results = []
                for s in sources:
                    r = insert_biblio_raw(s)
                    results.append(
                        {
                            "id": r.get("id"),
                            "status": r.get("status"),
                            "title": s.get("title"),
                            "rejection_reason": r.get("rejection_reason"),
                        }
                    )
                return _json.dumps(
                    {"ok": True, "extracted": len(sources), "entries": results}, ensure_ascii=False, indent=2
                )

            elif action == "list":
                from nokido_agent.app.forge_biblio_core import list_entries

                entries = list_entries(
                    status_filter=args.get("status_filter"),
                    limit=int(args.get("limit", 20)),
                )
                return _json.dumps({"ok": True, "n": len(entries), "entries": entries}, ensure_ascii=False, indent=2)

            elif action == "get":
                from nokido_agent.app.forge_biblio_core import get_entry

                entry_id = args.get("entry_id", "")
                if not entry_id:
                    return "ERR: get requiert entry_id"
                e = get_entry(entry_id)
                if not e:
                    return _json.dumps({"ok": False, "reason": "not_found"})
                return _json.dumps({"ok": True, "entry": e}, ensure_ascii=False, indent=2)

            elif action == "promote":
                if ring > 1:
                    return f"SECURITY: promote requiert ring<=1 (votre ring={ring})"
                from nokido_agent.app.forge_biblio_core import promote_entry

                entry_id = args.get("entry_id", "")
                if not entry_id:
                    return "ERR: promote requiert entry_id"
                r = promote_entry(entry_id, promoted_by=agent)
                return _json.dumps(r, ensure_ascii=False, indent=2)

            elif action == "reject":
                from nokido_agent.app.forge_biblio_core import reject_entry

                entry_id = args.get("entry_id", "")
                reason = args.get("reason", "manual_reject")
                if not entry_id:
                    return "ERR: reject requiert entry_id"
                r = reject_entry(entry_id, reason)
                return _json.dumps(r, ensure_ascii=False, indent=2)

            elif action in ("pin", "unpin"):
                # Pin pas encore en schema alpha. Reporte beta.
                return "NOTE: pin/unpin reporte en beta (pas de colonne pinned dans schema alpha)"

            elif action == "search":
                # Forcer search sur 1 entry queued (utile pour test). Cycle worker.
                from nokido_agent.app.forge_biblio_worker import process_one_entry
                from nokido_agent.app.forge_biblio_core import get_entry
                import sqlite3 as _sq
                from nokido_agent.app.forge_biblio_core import DEFAULT_DB_PATH

                entry_id = args.get("entry_id")
                if not entry_id:
                    return "ERR: search requiert entry_id"
                entry = get_entry(entry_id)
                if not entry:
                    return _json.dumps({"ok": False, "reason": "not_found"})
                # Mettre a jour status -> queued si pas deja
                conn = _sq.connect(DEFAULT_DB_PATH)
                try:
                    conn.execute("UPDATE biblio_raw SET status='queued' WHERE id=?", (entry_id,))
                    conn.commit()
                    entry["status"] = "queued"
                    res = process_one_entry(conn, entry)
                finally:
                    conn.close()
                return _json.dumps(res, ensure_ascii=False, indent=2)

            else:
                return f"ERR: action inconnue '{action}'. Valides: extract|list|get|promote|reject|search|pin|unpin"

        except Exception as e:
            return f"ERR: {type(e).__name__}: {e}"

    #: L'echelle DECLAREE des rings (forge_integrity). Une valeur hors de
    #: cette echelle n'est pas une autorite, c'est du bruit.
    _RINGS_LEGAUX = (-1, 0, 1, 2, 3, 4)
    _RING_LE_MOINS_PRIVILEGIE = 4

    @staticmethod
    def _ring_delegant(valeur) -> int:
        """Convertit l'autorite STOCKEE d'un delegant en ring exploitable.

        UNE SEULE regle, a un seul endroit : sans elle chaque lecteur inventera
        la sienne, et c'est la plus permissive qui gagnera.

        `from_ring` est NULL sur toute ligne anterieure au 2026-09-12, et le
        restera pour tout producteur qui ne le renseigne pas. Lire ce NULL
        comme `0` donnerait MASTER a ces lignes — la conversion la plus
        naturelle en Python (`int(x or 0)`) est justement celle-la. D'ou cette
        fonction, et non un `or 0` disperse.

        Absent, illisible, ou hors de l'echelle declaree => le ring le MOINS
        privilegie. « UNKNOWN n'est pas NO », applique dans le seul sens qui ne
        fabrique pas de privilege.
        Fige par tests/test_delegation_porte_l_autorite.py
        """
        # `int(valeur)` seul ne suffit PAS — mesure du 2026-09-12, sur cette
        # fonction meme, dix minutes apres son ecriture :
        #   int(3.7)  -> 3   : une valeur fractionnaire devient un ring legal
        #   int(-0.5) -> 0   : et celle-la devient SYSTEM
        #   int(inf)  -> OverflowError : la conversion n'est plus TOTALE, donc
        #                chaque lecteur ajoutera son propre except et son
        #                propre defaut, et le plus permissif gagnera.
        # La troncature INVENTE une autorite a partir de quelque chose qui n'en
        # est pas une. On n'accepte donc qu'un ENTIER EXACT, ou une chaine qui
        # en est un — jamais un flottant, jamais un booleen.
        if isinstance(valeur, bool):
            return ToolRegistry._RING_LE_MOINS_PRIVILEGIE
        if isinstance(valeur, int):
            r = valeur
        elif isinstance(valeur, str):
            try:
                r = int(valeur.strip())
            except ValueError:
                return ToolRegistry._RING_LE_MOINS_PRIVILEGIE
        else:
            return ToolRegistry._RING_LE_MOINS_PRIVILEGIE
        if r not in ToolRegistry._RINGS_LEGAUX:
            return ToolRegistry._RING_LE_MOINS_PRIVILEGIE
        return r

    def _task_db(self):
        import sqlite3 as _sq

        db_path = self.root / "sandbox" / "tasks.db"
        conn = _sq.connect(str(db_path))
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS tasks "
            "(id TEXT PRIMARY KEY, description TEXT, agent TEXT, "
            "status TEXT DEFAULT 'pending', result TEXT, "
            "created_at TEXT, updated_at TEXT)"
        )
        existing = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
        if "job_id" not in existing:
            conn.execute("ALTER TABLE tasks ADD COLUMN job_id TEXT")
        if "from_agent" not in existing:
            conn.execute("ALTER TABLE tasks ADD COLUMN from_agent TEXT")
        if "from_ring" not in existing:
            # `from_agent` porte le NOM du delegant ; un nom est une
            # DECLARATION, pas une autorite (c'est la raison du plancher
            # anti-spoof a ring 4 sur les identites d'en-tete). Sans cette
            # colonne, l'autorite du parent n'existe nulle part au moment ou
            # l'enfant agit : `C ⊆ P` n'est pas seulement non verifie, il est
            # INVERIFIABLE. Migration additive, au meme patron que les deux
            # precedentes. Lecture par `_ring_delegant` UNIQUEMENT.
            conn.execute("ALTER TABLE tasks ADD COLUMN from_ring INTEGER")
        # La regulation compte les taches en vol par service toutes les 60 s : sans index, chaque COUNT lisait toute la
        # table, ~100 Mo par cycle (mesure 4/11, 263 Mo en 130 s avant, 89 apres). NR test_tasks_index_status_nr.
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
        conn.commit()
        return conn

    def _avertissement_agent(self, ag_raw: str):
        """Owner 30/10 & 01/11 :
        1. Une tache adressee a OPENCODE (aucun executeur de ce nom) est restee 25 min orpheline.
        2. Une tache assignee a un agent hors quota (_opencode_hors_quota) ou dont le coupe-circuit dit OPEN
           doit avertir immediatement en proposant un executeur eligible.
        Avertissement NON bloquant (UNKNOWN != NO) ; rend None si l'agent est eligible ou etat illisible.
        """
        import re as _re_ag
        try:
            _toml = (self.root / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8",
                                                                                   errors="replace")
        except OSError:
            return None
        _servis = {a.upper() for a in _re_ag.findall(r'"--agent",\s*"([^"]+)"', _toml)}
        _proches = sorted(a for a in _servis if a.split("_")[0] == ag_raw.split("_")[0] and a != ag_raw)
        # Politique par agent : liste des `disabled` de chacun de ses services (7/11, job_23ad5b22 orpheline).
        _etat_pol: dict = {}
        _actifs = set(_servis)
        try:
            import tomllib as _tl
            for _svc in (_tl.loads(_toml).get("service") or []):
                _args = [str(x) for x in (_svc.get("args") or [])]
                if "--agent" in _args and _args.index("--agent") + 1 < len(_args):
                    _a = _args[_args.index("--agent") + 1].upper()
                    _etat_pol.setdefault(_a, []).append(bool(_svc.get("disabled", False)))
            _actifs = {a for a in _servis if not (_etat_pol.get(a) and all(_etat_pol[a]))}
        except Exception:  # noqa: BLE001 - muet-ok : TOML illisible = politique INCONNUE, jamais lue « desactive »
            _etat_pol = {}

        # 1. Agent non servi dans services.toml
        if _servis and ag_raw not in _servis:
            return ("aucun executeur ne porte --agent %s : la tache attendra qu'une surface la reclame (task claim)%s"
                    % (ag_raw, (" ; executeurs proches : %s" % ", ".join(_proches)) if _proches else ""))

        # 1bis. Tous ses services portent disabled = true : un CHOIX (DISABLED_BY_POLICY), pas une panne.
        if _etat_pol.get(ag_raw) and all(_etat_pol[ag_raw]):
            _prop = (sorted(a for a in _actifs if a.split("_")[0] == ag_raw.split("_")[0] and a != ag_raw)
                     or sorted(a for a in _actifs if a != ag_raw))
            return ("executeur %s DISABLED_BY_POLICY : ses services sont desactives (disabled = true dans "
                    "services.toml), un choix et non une panne ; la tache attendra sa reactivation%s"
                    % (ag_raw, (" ; executeurs actifs proches : %s" % ", ".join(_prop)) if _prop else ""))

        # 2. Agent servi mais hors quota ou en coupe-circuit OPEN
        try:
            try:
                from nokido_agent.tools import forge_task_executor as _fte
            except ImportError:
                import forge_task_executor as _fte
            # Verification coupe-circuit
            st_cc, motif_cc = _fte.statut_coupe_circuit(ag_raw)
            if st_cc == "OPEN":
                # Trouver un eligible parmi les proches ou servis
                eligibles = [a for a in _actifs if a != ag_raw and _fte.statut_coupe_circuit(a)[0] != "OPEN" and not _fte._opencode_hors_quota(a)]
                prop = (sorted([a for a in eligibles if a.split("_")[0] == ag_raw.split("_")[0]]) or sorted(eligibles))
                prop_str = f" ; executeurs proches eligibles : {', '.join(prop)}" if prop else ""
                return f"executeur {ag_raw} en coupe-circuit OPEN ({motif_cc}){prop_str}"

            # Verification hors quota
            motif_quota = _fte._opencode_hors_quota(ag_raw)
            if motif_quota:
                eligibles = [a for a in _actifs if a != ag_raw and not _fte._opencode_hors_quota(a) and _fte.statut_coupe_circuit(a)[0] != "OPEN"]
                prop = (sorted([a for a in eligibles if a.split("_")[0] == ag_raw.split("_")[0]]) or sorted(eligibles))
                prop_str = f" ; executeurs proches eligibles : {', '.join(prop)}" if prop else ""
                return f"executeur {ag_raw} hors quota ({motif_quota}){prop_str}"
        except Exception:  # noqa: BLE001 - muet-ok : avertissement NON bloquant, etat illisible = INCONNU, pas un refus
            pass

        return None

    def _services_executeurs_de(self, ag_raw: str) -> list:
        """Services de services.toml qui portent `--agent <ag_raw>` et ne sont pas coupes (`disabled = true`). Meme
        lecture que `_avertissement_agent` ; fichier illisible -> [] (le reveil est un confort, jamais une condition)."""
        import re as _re_sx
        try:
            _toml = (self.root / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8",
                                                                                   errors="replace")
        except OSError:
            return []
        noms = []
        for _bloc in _re_sx.split(r"(?m)^\[\[service\]\]", _toml)[1:]:
            _nom = _re_sx.search(r'(?m)^name\s*=\s*"([^"]+)"', _bloc)
            _ag = _re_sx.search(r'"--agent",\s*"([^"]+)"', _bloc)
            if (_nom and _ag and _ag.group(1).upper() == (ag_raw or "").upper()
                    and not _re_sx.search(r"(?m)^disabled\s*=\s*true", _bloc)):
                noms.append(_nom.group(1))
        return noms

    def _executeur_generique_pour(self, ag_raw: str) -> list:
        """Executeurs SANS --agent (forge_task_executor.py, non coupes) si `ag_raw` est servable par le generique
        (`_servables_par_le_generique` de l'executeur lui-meme : une seule definition). Illisible -> [] : le reveil
        est un confort, jamais une condition."""
        import re as _re_g
        try:
            from nokido_agent.tools import forge_task_executor as _fte_g
            if (ag_raw or "").upper() not in {s.upper() for s in _fte_g._servables_par_le_generique()}:
                return []
            _toml = (self.root / "proxy_deno" / "core" / "services.toml").read_text(encoding="utf-8",
                                                                                   errors="replace")
        except Exception:  # noqa: BLE001 - muet-ok : servables ou TOML illisibles = aucun reveil, comme avant
            return []
        noms = []
        for _bloc in _re_g.split(r"(?m)^\[\[service\]\]", _toml)[1:]:
            _nom = _re_g.search(r'(?m)^name\s*=\s*"([^"]+)"', _bloc)
            _args = _re_g.search(r"(?m)^args\s*=\s*\[([^\]]*)\]", _bloc)
            if (_nom and _args and "forge_task_executor.py" in _args.group(1) and '"--agent"' not in _args.group(1)
                    and not _re_g.search(r"(?m)^disabled\s*=\s*true", _bloc)):
                noms.append(_nom.group(1))
        return noms

    def _reveiller_executeur_de(self, ag_raw: str) -> None:
        """30/10 (docs/enquetes/reveil_apres_delestage_20261030.md) : le superviseur ne reveille un executeur deleste
        que sous 82 % RAM et 84 % de budget ; RAM tenue entre 82 et 88 % = tache deposee que personne ne reclame.
        L'assignation est une INTENTION : demander au superviseur de demarrer l'executeur (/supervisor/service/start,
        sans effet s'il tourne). L'admission RAM reste la sienne (gate should_spawn du hub) : jamais contournee.
        Thread daemon : appel HTTP hors de l'event loop du hub (meme patron que le reveil du drain postal).
        23/11 (budget de repos) : l'executeur GENERIQUE nait au repos ; sans dedie, un agent qu'il sait servir le
        reveille (sinon la tache attendait sans personne pour la reclamer)."""
        noms = self._services_executeurs_de(ag_raw) or self._executeur_generique_pour(ag_raw)
        if not noms:
            return

        def _reveil():
            import urllib.request as _ur_x

            _tok_x = ""
            try:
                from nokido_agent.app.forge_secrets import get_secret as _gs_x

                _tok_x = _gs_x("LAFORGE_SUPERVISOR_TOKEN") or ""
            except Exception as e:  # noqa: BLE001
                logger.warning("[reveil executeur] jeton superviseur illisible (%s) | consequence: appel NON "
                               "authentifie, refus possible en aval", type(e).__name__)
            for _nom_x in noms:
                _req_x = _ur_x.Request("http://127.0.0.1:8765/supervisor/service/start/" + _nom_x, data=b"",
                                       method="POST", headers={"Authorization": f"Bearer {_tok_x}"} if _tok_x else {})
                try:
                    with _ur_x.urlopen(_req_x, timeout=30) as _rp_x:
                        logger.info("[reveil executeur] %s demande au superviseur (HTTP %s)", _nom_x, _rp_x.status)
                except Exception as _e_x:  # noqa: BLE001
                    logger.warning("[reveil executeur] %s NON reveille (%s) : la tache attend qu'il soit relance",
                                   _nom_x, type(_e_x).__name__)

        import threading as _th_x

        _th_x.Thread(target=_reveil, daemon=True, name="reveil_executeur").start()

    async def handle_task_assign(self, args: dict, agent: str, ring: int) -> str:
        import json as _j, sqlite3 as _sq
        from datetime import datetime as _dt
        from nokido_agent.app.forge_jobid import generate_job_id, JobContext, persist_job
        from nokido_agent.app.forge_message_frame import make_task_frame, INBOX

        ag_raw = (args.get("agent") or "WORKER").upper()
        # Alias identite : AGY == ANTIGRAVITY (inbox canonique drainee agt_antigravity)
        if ag_raw in ("AGY", "ANTIGRAVITY"):
            ag_raw = "ANTIGRAVITY"
        # DLG-020/021 : l'alias herite est resolu AVANT toute decision ; le nom recu reste en `nom_demande`.
        _nom_demande = ag_raw
        try:
            from nokido_agent.app.forge_agent_proxy import canonique_agent as _canon
        except ImportError:
            from app.forge_agent_proxy import canonique_agent as _canon
        ag_raw = _canon(ag_raw)
        try:
            _avert_agent = self._avertissement_agent(ag_raw)
        except Exception:  # muet-ok : l'avertissement est un confort, jamais une cause d'echec d'assignation
            _avert_agent = None
        to_agt = f"agt_{ag_raw.lower()}"
        from_agt = f"agt_{agent.lower()}" if not agent.startswith("agt_") else agent
        # Le schema du tool expose `task` ; ce handler ne lisait QUE `description`.
        # Un appel CONFORME au schema creait donc une tache au corps VIDE, en
        # silence (mesure 24-07 : job_d168f5c8, description len=0 -> AGY repond
        # « le message est vide ou absent dans la transmission », et la tache
        # revient quand meme OK_DONE). On accepte les trois noms rencontres, en
        # commencant par celui que le schema annonce.
        desc = (args.get("task") or args.get("description") or args.get("message") or "").strip()
        # 9/11 (choix owner) : une consigne longue DEPOSEE (sandbox/consignes, pointeur epingle) est servie ICI, a
        # toutes les surfaces ; le client n'en recopie jamais le contenu. Inresolue -> l'assignation est refusee.
        if "consigne:" in desc:
            try:
                from nokido_agent.tools.forge_task_executor import servir_consignes_a_l_assignation as _servir
            except ImportError:
                from forge_task_executor import servir_consignes_a_l_assignation as _servir
            desc, _err_consigne = await asyncio.to_thread(_servir, desc)
            if _err_consigne:
                return _j.dumps({"ok": False, "error": _err_consigne})
        intent = args.get("intent", "task_assign")
        priority = int(args.get("priority", 5))
        # Contrat de livrable STRUCTURE, pose par l'appelant (hors bande) : le juge le lit en priorite.
        desc, _avert_contrat = _poser_contrat_livrable(desc, args, intent)
        # 09/12 (owner « Oui, appliquer ») : un document cite qui ne sera pas servi est refuse ICI, avant toute tache
        # creee ; AVANT l'injection de code ci-dessous (ses noms de fichiers feraient de faux refus). Controle en
        # panne -> None, la garde de livraison tient. NR tests/nr/test_refus_contexte_cable_assignation_nr.py
        try:
            from nokido_agent.tools.forge_task_executor import refus_contexte_a_l_assignation as _refus_ctx
        except ImportError:
            from forge_task_executor import refus_contexte_a_l_assignation as _refus_ctx
        _motif_ctx = _refus_ctx(desc, ag_raw)
        if _motif_ctx:
            return _j.dumps({"ok": False, "error": _motif_ctx})

        # Inject file context: detect py file paths in description, prepend content
        if intent == "code" and desc:
            import re as _re

            # Matches: LaForge/app/foo.py  LaForge/tools/foo.py  app/foo.py  tools/foo.py
            _file_pat = _re.compile(r'(?:LaForge/)?((?:app|tools)/[^\s,\'"]+\.py)')
            _seen, _injected = set(), []
            for m in _file_pat.finditer(desc):
                rel = m.group(1)  # e.g. "app/forge_graph_linker.py"
                if rel in _seen:
                    continue
                _seen.add(rel)
                fp = self.root / rel
                if fp.exists():
                    try:
                        content = fp.read_text(encoding="utf-8", errors="replace")[:3500]
                        _injected.append(f"# FILE: {rel}\n```python\n{content}\n```")
                    except Exception as e:
                        logger.debug("[task_assign] lecture fichier contexte impossible (%s) | consequence: contenu du fichier omis de la description de tache", type(e).__name__, exc_info=True)
                        pass
            if _injected:
                desc = "\n\n".join(_injected) + "\n\n---\n\n# TASK\n" + desc

        job_id = args.get("job_id") or generate_job_id(agent, intent)
        tid = args.get("task_id") or job_id
        # 02/12 (decision owner, couture FAIL-OPEN, NR test_couture_essai_rsi_dispatcher_nr) : une tache NEUVE passe par
        # le tirage pre-enregistre de l'essai RSI (tools/forge_rsi_adaptateur_routage) ; le PROTOCOLE decide seul de
        # l'eligibilite (moderee, non critique, non reservee, hors take-home, bras disponibles). Tirage -> agent et id
        # de la tache sont ceux du journal (la probabilite precede l'execution). Refus ou panne -> routage nominal.
        _essai_rsi = None
        _essai_rsi_refus = None
        # DLG-001/002/003 (16/12, owner) : destination demandee par le mandant = attribut STRUCTURE `mode`
        # (OWNER_DIRECTED ; `hors_essai` reste un alias). Jamais remplacee par le tirage ; cible INDISPONIBLE (previol)
        # -> refus + proposition rendus au mandant, jamais de changement muet. ILLISIBLE : poursuit, et le dit.
        _owner_dirige = (str(args.get("mode") or args.get("mode_delegation") or "").upper() == "OWNER_DIRECTED"
                         or bool(args.get("hors_essai")))
        _agent_demande = ag_raw
        _cause_ecart = None
        _previol_cible = None
        if _owner_dirige and ag_raw != "AUTO":
            _previol_cible = _previol_destination(ag_raw)
            if _previol_cible.get("etat") == "INDISPONIBLE" and not args.get("accepter_indisponible"):
                return _j.dumps({"ok": False, "error": "destination %s demandee par le mandant (OWNER_DIRECTED) "
                                 "INDISPONIBLE : %s" % (ag_raw, _previol_cible.get("motif")),
                                 "mode": "OWNER_DIRECTED", "agent_demande": ag_raw, "previol": _previol_cible,
                                 "proposition": "reaffectation a decider par le mandant (mode OPTIMIZE) ou rejouer "
                                                "avec accepter_indisponible=true pour garder la cible"},
                                ensure_ascii=False)
        if (not args.get("task_id") and not _owner_dirige and intent in ("task_assign", "code")):
            try:
                try:
                    from nokido_agent.tools import forge_rsi_adaptateur_routage as _rsi
                except ImportError:
                    import forge_rsi_adaptateur_routage as _rsi
                _ag_essai, _aff_essai, _motif_essai = _rsi.tirer_affectation_prospective(desc, args)
                if _ag_essai and _aff_essai:
                    _essai_rsi = {"essai": _aff_essai.get("essai"), "rang": _aff_essai.get("rang_essai"),
                                  "prob": _aff_essai.get("prob"), "agent_demande": ag_raw,
                                  "essai_version": _aff_essai.get("essai"), "probs": _aff_essai.get("probs"),
                                  "bras": _aff_essai.get("bras")}
                    _cause_ecart = "tirage essai RSI %s (prob %s)" % (_aff_essai.get("essai"), _aff_essai.get("prob"))
                    ag_raw, tid = str(_ag_essai).upper(), _aff_essai["task_id"]
                    to_agt = f"agt_{ag_raw.lower()}"
                elif _motif_essai:  # refus du protocole : DIT dans la reponse (tracabilite de l'essai)
                    _essai_rsi_refus = str(_motif_essai)[:300]
            except Exception:  # muet-ok : fail-open -- routage nominal, la panne est DITE au journal du hub
                logger.warning("[task_assign] essai RSI : tirage en panne, routage nominal", exc_info=True)
        now = _dt.now().isoformat()

        # 0. Entrees (31/10, owner : un travail 3 nourri par les travaux 1 et 2) -- validees AVANT toute ecriture
        _c_dep = self._task_db()
        try:
            _entrees, _err_dep = _normaliser_depend_de(
                args.get("depend_de"), tid,
                lambda i: _c_dep.execute("SELECT 1 FROM tasks WHERE id=?", (i,)).fetchone() is not None)
        finally:
            _c_dep.close()
        if _err_dep:
            return _j.dumps({"ok": False, "error": _err_dep}, ensure_ascii=False)

        # R11 (DELEG-REAFF-001) : refus dits AVANT toute ecriture
        _remplace = str(args.get("remplace") or "").strip() or None
        if args.get("remplace") is not None:
            _c_rem = self._task_db()
            try:
                _err_rem = ("remplace: identifiant vide" if not _remplace
                            else verifier_remplacement(_c_rem, _remplace, args.get("motif")))
                if not _err_rem and _remplace == tid:
                    _err_rem = "remplace: une tache ne se remplace pas elle-meme"
            finally:
                _c_rem.close()
            if _err_rem:
                return _j.dumps({"ok": False, "error": _err_rem}, ensure_ascii=False)

        # 1. Persist task
        conn = self._task_db()
        conn.execute(
            # `from_ring` : l'AUTORITE du delegant, a cote de son NOM. Ecrite
            # ici parce qu'un champ sans producteur ne se distingue pas d'un
            # champ absent — le consommateur est `handle_task_claim`, qui la
            # restitue a l'agent qui prend la tache.
            # Normalisee par `_ring_delegant` DES l'ecriture : stocker une
            # valeur hors echelle reviendrait a deporter la decision sur
            # chaque lecteur.
            "INSERT OR REPLACE INTO tasks"
            "(id,description,agent,status,result,created_at,updated_at,job_id,"
            "from_agent,from_ring)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (tid, desc, ag_raw, "pending", None, now, now, job_id, from_agt,
             self._ring_delegant(ring)),
        )
        _poser_derogation_critique(conn, tid, args, ring)
        if _owner_dirige:  # DLG-033 : le mode survit jusqu'a l'executeur (refile / reaffectation)
            try:
                conn.execute("ALTER TABLE tasks ADD COLUMN mode_delegation TEXT")
            except _sq.OperationalError:
                pass  # muet-ok : colonne deja presente
            conn.execute("UPDATE tasks SET mode_delegation='OWNER_DIRECTED' WHERE id=?", (tid,))
        if _entrees:
            try:
                conn.execute("ALTER TABLE tasks ADD COLUMN depend_de TEXT")
            except _sq.OperationalError:
                pass  # muet-ok : colonne deja presente
            conn.execute("UPDATE tasks SET depend_de=? WHERE id=?", (_j.dumps(_entrees), tid))
        try:
            from app.forge_lane_admission import estimer_lourdeur as _estimer_lourdeur
        except ImportError:
            from nokido_agent.app.forge_lane_admission import estimer_lourdeur as _estimer_lourdeur
        for _col_l in ("lourdeur TEXT", "motif_attente TEXT"):
            try:
                conn.execute(f"ALTER TABLE tasks ADD COLUMN {_col_l}")
            except _sq.OperationalError:
                pass  # muet-ok : colonne deja presente
        _logs_dir = (self.root / "logs") if getattr(self, "root", None) else None
        _est_lourdeur = _estimer_lourdeur(desc, ag_raw, conn=conn, logs_dir=_logs_dir)
        conn.execute("UPDATE tasks SET lourdeur=? WHERE id=?", (_est_lourdeur["lourdeur"], tid))
        if ag_raw == "AUTO":
            _pending_ids = [r[0] for r in conn.execute(
                "SELECT id FROM tasks WHERE status='pending' ORDER BY created_at ASC, rowid ASC"
            ).fetchall()]
        else:
            _pending_ids = [r[0] for r in conn.execute(
                "SELECT id FROM tasks WHERE status='pending' AND upper(agent)=? ORDER BY created_at ASC, rowid ASC",
                (ag_raw,),
            ).fetchall()]
        position_file = (_pending_ids.index(tid) + 1) if tid in _pending_ids else len(_pending_ids) + 1
        try:  # R11 : lien + evenement chaine (DELEG-REAFF-001/003) ; un journal en panne se DIT, n'annule pas l'assign
            if _remplace:
                superseder_tache(conn, self.root, _remplace, tid, str(args.get("motif")).strip(), agent, desc, ts=now)
            else:
                _ecrire_journal_taches(Path(self.root) / "sandbox" / JOURNAL_TACHES, {
                    "type": "assign", "task_new": tid, "agent": ag_raw, "nom_demande": _nom_demande, "author": agent, "ts": now,
                    "sha12_new": _sha12_consigne(desc),
                    # DLG-003 : identites, essai, version, probabilites, cause de l'ecart
                    "mode": "OWNER_DIRECTED" if _owner_dirige else "OPTIMIZE",
                    "agent_demande": _agent_demande, "agent_assigne": ag_raw,
                    "executant_reel": "INCONNU_A_L_ASSIGNATION",
                    "essai": (_essai_rsi or {}).get("essai"), "essai_version": (_essai_rsi or {}).get("essai_version"),
                    "probs": (_essai_rsi or {}).get("probs"), "refus_essai": _essai_rsi_refus,
                    "previol_cible": _previol_cible,
                    "cause_ecart": _cause_ecart if _agent_demande != ag_raw else None})
        except Exception:
            if _remplace:
                raise  # le lien est l'acte : sans lui, pas d'assignation silencieuse
            logger.warning("[task_assign] journal chaine des taches en panne | consequence: assign non journalise", exc_info=True)
        conn.commit()
        conn.close()

        # 2. Persist JobContext (jobs_state — riche, queryable)
        ctx = JobContext(
            job_id=job_id,
            agent=ag_raw,
            intent_type=intent,
            payload={"task_id": tid, "description": desc, "from": from_agt},
            status="pending",
        )
        persist_job(ctx)

        # 3. Build MessageFrame (JWT-signé auto via __post_init__)
        frame = make_task_frame(
            to_agent=to_agt,
            action="task",
            parameters={"task_id": tid, "description": desc, "intent": intent},
            from_agent=from_agt,
            job_id=job_id,
            text=desc[:120],
            priority=priority,
            ring=ring,
        )

        # 4. Archive dans agent_messages (CQRS — immuable) — base M2M (interrupteur
        # sandbox/m2m.switch), plus la base du RAG.
        from nokido_agent.app.forge_db_path import open_m2m as _open_m2m
        from nokido_agent.app import forge_m2m_protocol as _m2mp   # point d'ecriture unique IDN-M2M-009
        conn2 = _open_m2m()
        _m2mp.ecrire_message(conn2, id=frame.frame_id, from_agent=from_agt, to_agent=to_agt, correlation_id=job_id,
                             method="task.assign", payload=frame.to_json(), status="unread", created_at=now,
                             doublon="ignorer")
        conn2.close()

        # 5. Push queue volatile (SSE wake-up immédiat)
        INBOX.push(frame)

        try:  # 6. Intention : un executeur endormi (deleste par pression RAM) est demande au superviseur
            self._reveiller_executeur_de(ag_raw)
        except Exception:  # muet-ok : le reveil est un confort, jamais une cause d'echec d'assignation
            logger.debug("reveil executeur non tente", exc_info=True)

        return _j.dumps(
            {
                "ok": True,
                "task_id": tid,
                "job_id": job_id,
                "agent": ag_raw,
                "frame_id": frame.frame_id,
                "lourdeur": _est_lourdeur["lourdeur"],
                "lourdeur_raisons": _est_lourdeur["raisons"],
                "position_file": position_file,
                "mode": "OWNER_DIRECTED" if _owner_dirige else "OPTIMIZE", "agent_demande": _agent_demande,
                **({"previol_cible": _previol_cible} if _previol_cible else {}),
                **({"depend_de": _entrees,
                    "note": "servie quand ses entrees sont done (BLOQUE_PAR_DEPENDANCE d'ici la)"} if _entrees else {}),
                **({"avertissement": _avert_agent} if _avert_agent else {}),
                **({"avertissement_contrat": _avert_contrat} if _avert_contrat else {}),
                **({"essai_rsi": _essai_rsi} if _essai_rsi else {}), **({"essai_rsi_refus": _essai_rsi_refus} if _essai_rsi_refus else {}),
                # DLG-013 : la fiche de decision (nokido://body/delegation-context) rendue au mandant
                "fiche_decision": _fiche_decision(_agent_demande, "OWNER_DIRECTED" if _owner_dirige else "OPTIMIZE"),
            },
            ensure_ascii=False,
        )

    async def handle_task_claim(self, args: dict, agent: str, ring: int) -> str:
        import json as _j, sqlite3 as _sq
        from datetime import datetime as _dt
        from nokido_agent.app.forge_jobid import load_job, persist_job

        try:
            from app.forge_lane_admission import (
                admettre_tache_lourde as _admettre_lourde,
                compter_taches_lourdes_en_vol as _compter_lourdes,
                estimer_lourdeur as _estimer_lourdeur,
            )
        except ImportError:
            from nokido_agent.app.forge_lane_admission import (
                admettre_tache_lourde as _admettre_lourde,
                compter_taches_lourdes_en_vol as _compter_lourdes,
                estimer_lourdeur as _estimer_lourdeur,
            )

        ag_filter = (args.get("agent") or agent or "").upper().replace("AGT_", "")
        conn = self._task_db()
        for _col_l in ("lourdeur TEXT", "motif_attente TEXT"):
            try:
                conn.execute(f"ALTER TABLE tasks ADD COLUMN {_col_l}")
            except _sq.OperationalError:
                pass  # muet-ok : colonne deja presente
        if ag_filter:
            rows = conn.execute(
                "SELECT id,description,agent,job_id,from_agent,from_ring FROM tasks"
                " WHERE status='pending' AND upper(agent)=?"
                " ORDER BY created_at LIMIT 20",
                (ag_filter,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id,description,agent,job_id,from_agent,from_ring FROM tasks"
                " WHERE status='pending' ORDER BY created_at LIMIT 20"
            ).fetchall()

        if not rows:
            conn.close()
            return _j.dumps({"ok": False, "reason": "no_pending_task", "agent": ag_filter})

        chosen = None
        chosen_est = None
        last_motif = None
        en_vol = None
        en_vol_err = None
        try:
            en_vol = _compter_lourdes(conn)
        except Exception as _e_vol:  # noqa: BLE001 - fail-closed si comptage indisponible
            en_vol_err = _e_vol
        _logs_dir = (self.root / "logs") if getattr(self, "root", None) else None
        for cand in rows:
            c_tid, c_desc, c_ag = cand[0], cand[1], cand[2]
            try:
                c_est = _estimer_lourdeur(c_desc or "", c_ag, conn=conn, logs_dir=_logs_dir)
            except Exception as _e_est:  # noqa: BLE001 - fail-closed si estimation indisponible
                last_motif = f"attente de capacité : mesure lourdeur indisponible (fail-closed: {type(_e_est).__name__})"
                conn.execute(
                    "UPDATE tasks SET lourdeur='lourde', motif_attente=? WHERE id=? AND status='pending'",
                    (last_motif, c_tid),
                )
                conn.commit()
                continue
            if c_est["est_lourde"]:
                if en_vol is None:
                    adm = {
                        "admit": False,
                        "motif": (
                            f"attente de capacité : comptage en vol indisponible "
                            f"(fail-closed: {type(en_vol_err).__name__})"
                        ),
                    }
                else:
                    try:
                        adm = _admettre_lourde(est_lourde=True, en_vol_lourdes=en_vol)
                    except Exception as _e_adm:  # noqa: BLE001
                        adm = {
                            "admit": False,
                            "motif": (
                                f"attente de capacité : mesure système indisponible "
                                f"(fail-closed: {type(_e_adm).__name__})"
                            ),
                        }
                if not isinstance(adm, dict) or not adm.get("admit"):
                    last_motif = (
                        (adm.get("motif") if isinstance(adm, dict) else None)
                        or "attente de capacité : mesure système indisponible (fail-closed)"
                    )
                    conn.execute(
                        "UPDATE tasks SET lourdeur=?, motif_attente=? WHERE id=? AND status='pending'",
                        (c_est["lourdeur"], last_motif, c_tid),
                    )
                    conn.commit()
                    continue
            chosen = cand
            chosen_est = c_est
            break

        if not chosen:
            conn.close()
            return _j.dumps(
                {"ok": False, "reason": "attente_capacite", "motif_attente": last_motif, "agent": ag_filter},
                ensure_ascii=False,
            )

        tid, desc, ag, job_id, from_ag, from_rg = chosen
        # Toute ligne anterieure au 2026-09-12 a `from_ring` NULL. La lire par
        # `_ring_delegant` la ramene au ring le MOINS privilegie — jamais 0,
        # qui serait MASTER.
        from_rg = self._ring_delegant(from_rg)
        now = _dt.now().isoformat()
        conn.execute(
            "UPDATE tasks SET status='claimed', updated_at=?, lourdeur=?, motif_attente=NULL WHERE id=?",
            (now, chosen_est["lourdeur"], tid),
        )
        conn.commit()
        conn.close()

        if job_id:
            ctx = load_job(job_id)
            if ctx:
                ctx.mark_running()
                persist_job(ctx)

        return _j.dumps(
            {
                "ok": True,
                "task_id": tid,
                "job_id": job_id or tid,
                "description": desc,
                "agent": ag,
                "from_agent": from_ag,
                # L'autorite du delegant est RESTITUEE au preneur. Elle ne le
                # CONTRAINT pas : l'enfant agit toujours avec son propre ring.
                # Transporter n'est pas attenuer, et le nom du champ le dit.
                "from_ring": from_rg,
                "attenuation": ("NON_APPLIQUEE — l'autorite du delegant est "
                                "transportee, pas imposee ; le preneur agit "
                                "avec son propre ring"),
            },
            ensure_ascii=False,
        )

    async def handle_task_result(self, args: dict, agent: str, ring: int) -> str:
        import json as _j, sqlite3 as _sq, hashlib as _hl
        from datetime import datetime as _dt
        from nokido_agent.app.forge_jobid import load_job, persist_job

        tid = args.get("task_id", "")
        result_text = (args.get("result", "") or "")[:2000]
        now = _dt.now().isoformat()

        # task_id vide : refus explicite (avant, UPDATE sur 0 ligne puis ok:true sans effet).
        if not isinstance(tid, str) or not tid.strip():
            return _j.dumps({"ok": False, "error": "TASK_ID_REQUIS",
                             "detail": "task result: task_id vide ou absent, rien enregistre"},
                            ensure_ascii=False)

        # Sprint 3 M2M : validation du result (warn par defaut ; error = refus).
        try:
            from nokido_agent.app.forge_m2m_protocol import check as _m2m_check
            _m2m_ok, _m2m_v = _m2m_check("task_result", result_text)
            if not _m2m_ok:
                return _j.dumps({"ok": False, "error": "M2M_REFUSED", "code": _m2m_v.get("code"),
                                 "violations": _m2m_v.get("violations")}, ensure_ascii=False)
        except Exception as e:
            logger.debug("[m2m_protocol] validation protocole M2M impossible (%s) | consequence: resultat de tache accepte sans validation de format M2M", type(e).__name__, exc_info=True)
            pass

        # Separation of Powers: check that the validator/creator is not the task worker
        try:
            from nokido_agent.app.forge_separation import enforce_separation
            ok, reason = enforce_separation(agent, "task.result", tid)
            if not ok:
                return f"SECURITY: Separation of powers violation: {reason}"
        except Exception as e:
            return f"SECURITY: Separation of powers check error: {e}"

        # task_id inconnu : refus explicite AVANT tout effet de bord (scorecard, RAG, notif).
        _conn_chk = self._task_db()
        try:
            _existe = _conn_chk.execute("SELECT 1 FROM tasks WHERE id=?", (tid,)).fetchone()
        finally:
            _conn_chk.close()
        if not _existe:
            return _j.dumps({"ok": False, "error": "TASK_ID_INCONNU",
                             "detail": f"task result: task_id {tid!r} inconnu, rien enregistre"},
                            ensure_ascii=False)

        # Quality gate on Python code blocks in result (non-blocking, warn only)
        _qg_errs: list = []
        try:
            from nokido_agent.app.forge_quality_gate import gate_check_result as _gqr

            _qg_errs = _gqr(tid, result_text) or []
            if _qg_errs:
                import logging as _lg

                _lg.getLogger("Nokido.Registry").warning("[quality_gate] task=%s errors=%s", tid, _qg_errs[:3])
        except Exception as e:
            logger.debug("[quality_gate] verification qualite du resultat impossible (%s) | consequence: erreurs potentielles de qualite non detectees", type(e).__name__, exc_info=True)
            pass

        # Scorecard : enrobe le quality_gate dans le contrat unifie
        # (forge_scorecard.Scorecard). Persiste dans tasks.scorecard_json via
        # ALTER TABLE soft. Le LLM-judge n'est PAS lance ici (couteux) - le
        # grade reflete UNIQUEMENT la passe deterministe ; l'agent suivant
        # ou un job batch peut le re-evaluer plus tard avec contexte complet.
        try:
            from nokido_agent.app.forge_scorecard import scorecard_de_resultat, store_for_task

            # 2026-09-24 (veille lot_B_33) : le scorecard etait FABRIQUE ici en dur,
            # toujours COMPLETED, et OPTIMAL 1.0 des que le gate ne rendait rien — or le
            # gate n'inspecte que les blocs de code : une tache ECHOUEE (ERR_INTERNAL,
            # refus de verrou) sortait OPTIMAL. Le verdict vient desormais du module
            # juge (patch pose par l'owner, separation des pouvoirs) : le registre
            # n'invente plus de note.
            _sc = scorecard_de_resultat(result_text, _qg_errs)
            # store_for_task gere ALTER TABLE + UPDATE scorecard_json
            # Path explicite : tasks.db sous sandbox/, pas RAG/embeddings.db.
            store_for_task(_sc, tid, db_path=str(self.root / "sandbox" / "tasks.db"))
        except Exception as _e:
            import logging as _lg

            _lg.getLogger("Nokido.Registry").debug("[scorecard] task=%s skipped: %s", tid, _e)

        # Dep manager: extract Python blocks, check + install missing imports
        try:
            import re as _re, tempfile as _tf, os as _os
            from nokido_agent.app.forge_dep_manager import manage as _dep_manage

            _py_blocks = _re.findall(r"```python\n(.*?)```", result_text, _re.DOTALL)
            if _py_blocks:
                with _tf.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as _tmp:
                    _tmp.write("\n".join(_py_blocks))
                    _tmp_path = _tmp.name
                try:
                    _dep_result = _dep_manage(_tmp_path, dry_run=False)
                    if _dep_result.get("installed"):
                        import logging as _lg

                        _lg.getLogger("Nokido.Registry").info(
                            "[dep_manager] task=%s installed=%s", tid, _dep_result["installed"]
                        )
                finally:
                    _os.unlink(_tmp_path)
        except Exception as e:
            logger.debug("[dep_manager] verification des dependances impossible (%s) | consequence: paquets python manquants potentiellement non installes", type(e).__name__, exc_info=True)
            pass

        conn = self._task_db()
        row = conn.execute(
            "SELECT job_id,from_agent,description,result,status FROM tasks WHERE id=?", (tid,)
        ).fetchone()
        # NE PAS ECRASER UN RESULTAT PLUS RICHE PAR L'ENVELOPPE M2M.
        # Mesure 2026-07-26 : l'executor ecrit d'abord la reponse complete de
        # l'agent (jusqu'a 8000 chars), PUIS emet son accuse M2M -- dont le champ
        # `detail` est volontairement court (180 chars). Cet UPDATE ecrasait la
        # reponse par l'accuse : 1555 caracteres d'avis reduits a 313, coupes en
        # pleine phrase, recuperables seulement dans le postal.
        # L'enveloppe est un ACCUSE DE RECEPTION, pas le livrable : elle part de
        # toute facon a l'emetteur (notification plus bas) et dans agent_messages.
        _prev = (row[3] if row and len(row) > 3 else "") or ""
        _keep = _resultat_a_garder(result_text, _prev, tid)   # 21/11 : un accuse pur n'ecrase jamais un livrable
        # Statut deja ecrit en base (lu avant toute reecriture) : un `failed`
        # preexistant n'est jamais ecrase par un `done` de transport.
        _status_en_base = (row[4] if (row is not None and len(row) > 4) else None)
        # UN REFUS DU MODELE N'EST PAS UN TRAVAIL FAIT.
        # Mesure 2026-09-18 : une revue de code deleguee est revenue en « Sorry, I
        # cannot fulfill your request » (377 caracteres) et a ete enregistree
        # `done`. Le garde-fou du MODELE servi comme LIVRABLE, et un faux vert au
        # bout de la chaine de delegation — celui qui lit `done` croit la tache
        # faite. On reutilise `failed`, un statut que les lecteurs traitent deja,
        # plutot que d'en inventer un qu'aucun d'eux ne connait.
        _statut = "done"
        try:
            from nokido_agent.tools.forge_task_executor import est_refus_du_modele as _erm

            _motif_refus = _erm(_keep)
        except Exception as _e_refus:  # noqa: BLE001
            _motif_refus = None
            logger.debug("[task] detection de refus indisponible: %s", type(_e_refus).__name__)
        if _motif_refus:
            _statut = "failed"
            _keep = (f"[REFUS DU MODELE — formule reconnue : {_motif_refus!r}. La tache n'a "
                     f"PAS ete faite ; c'est la formulation qu'il faut reprendre, pas un bug "
                     f"a chercher.] {_keep}")
            logger.warning("[task] %s REFUSEE par le modele (%r) — statut failed, pas done",
                           str(tid)[:24], _motif_refus)

        # UN ACCUSE DE RECEPTION N'EST PAS UN LIVRABLE.
        # Mesure 2026-09-19 : un audit delegue est revenu en "I am running the
        # AST scanner in the background... I will write the requested report once
        # the scan is complete" et a ete enregistre `done` / SUCCESS. Le
        # detecteur `_est_accuse_reception` EXISTE et reconnait correctement
        # cette formulation -- il n'avait qu'UN consommateur,
        # `forge_task_executor`, dont le chemin ecrit `completed` et que ces
        # taches-ci n'empruntent pas. Le garde tenait une porte, pas l'autre :
        # quatrieme occurrence du meme motif dans la journee.
        #
        # `failed` plutot qu'un statut neuf, pour la meme raison qu'au-dessus :
        # les lecteurs le traitent deja. Et c'est AUTO-CORRIGEANT -- si l'agent
        # livre vraiment ensuite, la mise a jour suivante repassera a `done`.
        if _statut == "done":
            try:
                from nokido_agent.tools.forge_task_executor import (
                    _est_accuse_reception as _eac,
                )

                _est_accuse = bool(_eac(_keep))
            except Exception as _e_acc:  # noqa: BLE001
                _est_accuse = False
                logger.debug("[task] detection d'accuse indisponible: %s", type(_e_acc).__name__)
            if _est_accuse:
                _statut = "failed"
                _keep = ("[ACCUSE DE RECEPTION, PAS UN LIVRABLE -- l'agent annonce "
                         "qu'il va faire le travail. La tache n'est PAS faite : "
                         "attendre le rapport, ou la relancer.] " + str(_keep))
                logger.warning("[task] %s a rendu un ACCUSE et non un livrable "
                               "-- statut failed, pas done", str(tid)[:24])

        # Un resultat prouve en echec (enveloppe M2M ERR_*/FAILURE) ne doit jamais
        # etre reecrit `done` : le statut applicatif fait foi, pas le transport.
        _sc_code_local = ""
        try:
            import json as _j_sc
            _txt_sc = (result_text or "").strip()
            # 23/11 : certains appelants passent le resultat sous forme de dict ou
            # utilisent `status`/`code` au lieu de `status_code` ; on accepte les
            # deux pour ne jamais laisser passer un CANCELLED/FAILED/ERR_* en `done`.
            if not _txt_sc.startswith("{") and isinstance(args.get("result"), dict):
                _txt_sc = _j_sc.dumps(args.get("result"))
            if _txt_sc.startswith("{"):
                _charge_sc = _j_sc.loads(_txt_sc)
                if isinstance(_charge_sc, dict):
                    _sc_code_local = str(
                        _charge_sc.get("status_code")
                        or _charge_sc.get("status")
                        or _charge_sc.get("code")
                        or ""
                    ).strip().upper()
            # Repli sur `_keep` (resultat deja en base) puis sur les args de l'appel.
            if not _sc_code_local and isinstance(_keep, str) and _keep.strip().startswith("{"):
                _charge_keep = _j_sc.loads(_keep.strip())
                if isinstance(_charge_keep, dict):
                    _sc_code_local = str(
                        _charge_keep.get("status_code")
                        or _charge_keep.get("status")
                        or _charge_keep.get("code")
                        or ""
                    ).strip().upper()
            if not _sc_code_local:
                _sc_code_local = str(
                    args.get("status_code") or args.get("status") or args.get("code") or ""
                ).strip().upper()
        except Exception:  # noqa: BLE001
            _sc_code_local = ""
        if _statut == "done" and (_sc_code_local in ("CANCELLED", "CANCELED", "CANCEL")
                                  or _sc_code_local.startswith("CANCEL")):
            _statut = "cancelled"
        if _statut == "done" and (_sc_code_local in ("FAILED", "FAILURE", "FAIL", "KO", "ERROR", "TIMEOUT")
                                  or _sc_code_local.startswith(("ERR", "FAIL", "KO", "TIMEOUT"))):
            _statut = "failed"
        if _statut == "done":
            try:
                from nokido_agent.app.forge_m2m_protocol import (
                    statut_depuis_resultat as _sdr,
                )

                _verdict = _sdr(result_text)
            except Exception as _e_sdr:  # noqa: BLE001
                _verdict = "inconnu"
                logger.debug("[task] statut_depuis_resultat indisponible: %s",
                             type(_e_sdr).__name__)
            if _verdict == "echec":
                _statut = "failed"
            # Si la base porte deja `failed` et que le nouveau resultat n'est pas
            # PROUVE `succes`, on garde `failed` (pas de regression silencieuse).
            if _status_en_base == "failed" and _verdict != "succes":
                _statut = "failed"
            # Si la base porte deja `cancelled` et que le nouveau resultat n'est pas
            # PROUVE `succes`, on garde `cancelled`.
            if _status_en_base == "cancelled" and _verdict != "succes" and _sc_code_local not in ("SUCCESS", "OK"):
                _statut = "cancelled"

        _cols_res = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
        _extra_res = ", motif_attente=NULL" if "motif_attente" in _cols_res else ""
        conn.execute(f"UPDATE tasks SET status=?,result=?,updated_at=?{_extra_res} WHERE id=?",
                     (_statut, _keep, now, tid))
        conn.commit()
        conn.close()

        job_id = row[0] if row else tid
        from_ag = row[1] if row else ""
        desc = row[2] if row else ""

        # Update JobContext
        ctx = load_job(job_id) if job_id else None
        if ctx:
            if _statut in ("failed", "cancelled"):
                ctx.mark_failed(_keep[:200])
            else:
                ctx.mark_completed(result_text[:200])
            persist_job(ctx)

        # Notifier l'émetteur
        if from_ag:
            from nokido_agent.app.forge_db_path import open_m2m as _open_m2m   # scission M2M : la reponse part dans la base M2M
            reply_id = "frm_" + _hl.md5(f"reply_{tid}{now}".encode()).hexdigest()[:12]
            from_self = f"agt_{agent.lower()}" if not agent.startswith("agt_") else agent
            from nokido_agent.app import forge_m2m_protocol as _m2mp   # point d'ecriture unique IDN-M2M-009
            conn2 = _open_m2m()
            _m2mp.ecrire_message(
                conn2, id=reply_id, from_agent=from_self, to_agent=from_ag, correlation_id=job_id,
                method="task.result",
                payload=_j.dumps({"task_id": tid, "job_id": job_id, "result": result_text, "description": desc},
                                 ensure_ascii=False),
                status="unread", created_at=now, doublon="ignorer")
            conn2.close()

        # Index vectoriel dans rag_chunks (cherchable sémantiquement)
        try:
            rag_db = self.root / "RAG" / "embeddings.db"
            conn3 = _sq.connect(str(rag_db))
            chunk_id = f"task_result_{tid}"
            chunk_text = f"[TASK RESULT] job={job_id} task={tid}\ndesc: {desc}\nresult: {result_text}"
            conn3.execute(
                "INSERT OR REPLACE INTO rag_chunks(id,text,source,domain,role_hint,ingested_at) VALUES(?,?,?,?,?,?)",
                (chunk_id, chunk_text, f"tasks/{tid}", "collab", "task_result", now),
            )
            # rag_fts : indexe par les triggers rag_fts_* (contenu externe, docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md)
            conn3.commit()
            conn3.close()
        except Exception as e:
            logger.debug("[rag] indexation du resultat de tache dans rag_chunks impossible (%s) | consequence: resultat non indexe pour la recherche RAG", type(e).__name__, exc_info=True)
            pass

        return _j.dumps(
            {
                "ok": True,
                "task_id": tid,
                "job_id": job_id or tid,
                "status": _statut,          # 21/11 : le statut ECRIT en base (failed compris), jamais « done » en dur
            },
            ensure_ascii=False,
        )

    # -- HANDLERS : EventBus (docs/EVENT_SPEC.md) --

    async def handle_event_publish(self, args: dict, agent: str, ring: int) -> str:
        if args.get("channel") is not None:  # BUS-C01 : bus central (admission) ; sans channel, EventBus inchange
            from nokido_agent.app import forge_critical_events as _fce

            return _fce.admettre_depuis_hub(args, agent, ring)
        if not hasattr(self, "_event_bus"):
            from nokido_agent.app.forge_state_manager import EventBus

            self._event_bus = EventBus(self.state_mgr)
        res = self._event_bus.publish(
            topic=args.get("topic", ""),
            kind=args.get("kind", "msg"),
            data=args.get("data", {}),
            agent=agent,
            trusted=True,
        )
        return f"OK published {res}"

    async def handle_event_history(self, args: dict, agent: str, ring: int) -> str:
        if not hasattr(self, "_event_bus"):
            from nokido_agent.app.forge_state_manager import EventBus

            self._event_bus = EventBus(self.state_mgr)
        events = self._event_bus.history(topics=args.get("topics", ["*"]), limit=int(args.get("limit", 50)))
        return json.dumps(events, indent=2, ensure_ascii=False)

    async def handle_memory(self, args: dict, agent: str, ring: int) -> str:
        """
        Accès lecture à la mémoire et l intelligence de Nokido.

        Point d entrée unique pour onboarder un agent collaborateur.
        Droits :
          Ring 0 : toutes les actions
          Ring 1 : context, rules, adr, search, tasks, providers
          Ring 2 : context, search uniquement

        Actions :
          context      : briefing projet (ADR + rules + sprint + agents actifs)
          rules        : system_rules (filtre par tag optionnel)
          adr          : adr_records (filtre par status optionnel)
          instructions : system prompts agents dans instruction_library
          providers    : état des providers LLM + scores qualité
          tasks        : tâches agents récentes
          search       : recherche sémantique dans rag_chunks (FTS)
          status       : état système (inspector + network_log récent)
        """
        import sqlite3, json as _json

        action = args.get("action", "context")

        # Contrôle d accès par action
        ring1_allowed = {"context", "rules", "adr", "search", "tasks", "providers"}
        ring2_allowed = {"context", "search"}

        if ring >= 2 and action not in ring2_allowed:
            return _json.dumps({"error": f"Ring {ring} : action '{action}' réservée Ring <= 1"})
        if ring >= 1 and action not in ring1_allowed:
            return _json.dumps({"error": f"Ring {ring} : action '{action}' réservée Ring 0"})

        conn = sqlite3.connect(str(self.db_path), timeout=5)
        conn.row_factory = sqlite3.Row

        try:
            # ACTION : context (briefing agent - 1 appel pour tout comprendre)
            if action == "context":
                # Sprint actif depuis system_rules tag=sprint
                sprint_rows = conn.execute(
                    "SELECT content FROM system_rules WHERE tag LIKE '%sprint%' OR tag LIKE '%biblio%' LIMIT 3"
                ).fetchall()
                sprint = sprint_rows[0]["content"][:200] if sprint_rows else "Aucun sprint actif trouvé"

                # ADR récents
                adr_rows = conn.execute(
                    "SELECT adr_id, title, status FROM adr_records ORDER BY id DESC LIMIT 5"
                ).fetchall()

                # Providers UP -- colonnes REELLES (schema lu le 2026-10-15 : provider, agent_id,
                # ttft_ms, grade, status, measured_at, priority). L'ancienne requete visait des
                # colonnes disparues : `memory context` rendait OperationalError (constat Codex).
                prov_rows = conn.execute(
                    "SELECT provider, grade, status FROM provider_scores WHERE status='ok' ORDER BY measured_at DESC"
                ).fetchall()

                # Noeuds actifs (heartbeats recents) -- fleet_heartbeats porte node_id / last_ping_at.
                fleet = conn.execute(
                    "SELECT node_id, status FROM fleet_heartbeats ORDER BY last_ping_at DESC LIMIT 5"
                ).fetchall()

                # Stats mémoire
                n_rag = conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]
                n_adr = conn.execute("SELECT COUNT(*) FROM adr_records").fetchone()[0]
                n_rules = conn.execute("SELECT COUNT(*) FROM system_rules").fetchone()[0]
                n_tasks = conn.execute("SELECT COUNT(*) FROM agent_tasks").fetchone()[0]

                # Rules critiques (top 3)
                rules = conn.execute("SELECT content FROM system_rules ORDER BY id DESC LIMIT 3").fetchall()

                context = {
                    "project": "Nokido Sovereign Hub v18.5",
                    "owner": "user",
                    "hub_url": "http://127.0.0.1:8766/mcp",
                    "active_sprint": sprint[:200],
                    "recent_adr": [{"id": r["adr_id"], "title": r["title"], "status": r["status"]} for r in adr_rows],
                    "key_rules": [r["content"][:150] for r in rules],
                    "providers_up": [r["provider"] for r in prov_rows],
                    "active_agents": [{"id": r["node_id"], "status": r["status"]} for r in fleet],
                    "memory_stats": {
                        "rag_chunks": n_rag,
                        "adr_records": n_adr,
                        "system_rules": n_rules,
                        "agent_tasks": n_tasks,
                    },
                    "tools_available": [
                        "memory(context|rules|adr|search|tasks|providers)",
                        "rag(search|index)",
                        "query(sql)",
                        "read(file|tail_logs)",
                        "hub(notify|poll|get_mode)",
                        "task(assign|claim|result|status)",
                        "event(publish|history)",
                    ],
                }
                return _json.dumps(context, ensure_ascii=False, indent=2)

            # ACTION : rules
            elif action == "rules":
                tag = args.get("tag")
                limit = min(int(args.get("limit", 20)), 50)
                if tag:
                    rows = conn.execute(
                        "SELECT id, tag, content FROM system_rules WHERE tag=? LIMIT ?", (tag, limit)
                    ).fetchall()
                else:
                    rows = conn.execute("SELECT id, tag, content FROM system_rules LIMIT ?", (limit,)).fetchall()
                return _json.dumps(
                    [{"id": r["id"], "tag": r["tag"], "content": r["content"]} for r in rows],
                    ensure_ascii=False,
                    indent=2,
                )

            # ACTION : adr
            elif action == "adr":
                status_filter = args.get("status")
                limit = min(int(args.get("limit", 20)), 50)
                if status_filter:
                    rows = conn.execute(
                        "SELECT adr_id, title, status, decision, consequences_pos, consequences_neg, tags "
                        "FROM adr_records WHERE status=? ORDER BY id DESC LIMIT ?",
                        (status_filter, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT adr_id, title, status, decision, consequences_pos, tags "
                        "FROM adr_records ORDER BY id DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                return _json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=2)

            # ACTION : instructions (system prompts agents)
            elif action == "instructions":
                agent_id = args.get("agent_id")
                if agent_id:
                    row = conn.execute("SELECT * FROM instruction_library WHERE id=?", (agent_id,)).fetchone()
                    return _json.dumps(dict(row) if row else {}, ensure_ascii=False, indent=2)
                else:
                    rows = conn.execute("SELECT id, name, version FROM instruction_library").fetchall()
                    return _json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=2)

            # ACTION : providers
            elif action == "providers":
                prov = conn.execute(
                    "SELECT provider, agent_id, ttft_ms, grade, status, measured_at "
                    "FROM provider_scores ORDER BY measured_at DESC"
                ).fetchall()
                fleet = conn.execute(
                    "SELECT node_id, node_type, status, last_ping_at FROM fleet_heartbeats"
                ).fetchall()
                return _json.dumps(
                    {
                        "providers": [dict(r) for r in prov],
                        "fleet": [dict(r) for r in fleet],
                    },
                    ensure_ascii=False,
                    indent=2,
                )

            # ACTION : tasks
            elif action == "tasks":
                limit = min(int(args.get("limit", 10)), 30)
                status = args.get("status")
                if status:
                    rows = conn.execute(
                        "SELECT id AS task_id, executor AS agent_id, description, status, created_at "
                        "FROM agent_tasks WHERE status=? ORDER BY created_at DESC LIMIT ?",
                        (status, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT id AS task_id, executor AS agent_id, description, status, created_at "
                        "FROM agent_tasks ORDER BY created_at DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                return _json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=2)

            # ACTION : search (FTS dans rag_chunks)
            elif action == "search":
                query = args.get("query", "")
                limit = min(int(args.get("limit", 10)), 30)
                domain = args.get("domain")
                if not query:
                    return _json.dumps({"error": "query obligatoire"})
                # Requete du moteur (RAGEngine._scores_lexicaux) : sous-requete BORNEE sur
                # rag_chunks_fts, jointure sur ROWID (rc.id est un sha texte : `rc.id = fts.rowid`
                # ne matchait jamais). Pas de repli LIKE : sur rag_chunks (plus de 20 Go) il
                # gelerait la boucle du hub ; une recherche qui echoue le DIT (15/10, constat Codex).
                import re as _re

                _tokens = [w for w in _re.split(r"\W+", query) if len(w) > 3][:15]
                _q_fts = " OR ".join(_tokens) or query
                try:
                    rows = conn.execute(
                        "SELECT rc.id, rc.source, rc.domain, rc.text FROM "
                        "(SELECT rowid AS rid, rank FROM rag_chunks_fts "
                        " WHERE rag_chunks_fts MATCH ? ORDER BY rank LIMIT ?) s "
                        "JOIN rag_chunks rc ON rc.rowid = s.rid",
                        (_q_fts, limit * 5 if domain else limit),
                    ).fetchall()
                except Exception as e:
                    return _json.dumps({"query": query, "results": [], "count": 0,
                                        "error": "recherche FTS impossible : %s" % e},
                                       ensure_ascii=False, indent=2)
                if domain:
                    rows = [r for r in rows if r["domain"] == domain][:limit]
                results = [
                    {"id": r["id"], "source": r["source"], "domain": r["domain"],
                     "content": (r["text"] or "")[:500]}
                    for r in rows
                ]
                return _json.dumps(
                    {"query": query, "results": results, "count": len(results)}, ensure_ascii=False, indent=2
                )

            # ACTION : status (Ring 0 only)
            elif action == "status":
                # `inspector_log` suit `sandbox/journaux.switch` ; `network_log`
                # ci-dessous reste dans la base du RAG. Sans ce helper, la meme
                # connexion servirait aux deux et cette route rendrait, apres
                # bascule, un journal FIGE presente comme l'etat courant.
                # Ecriture MINIMALE : ce fichier est un CRITICAL_FILE de 9 241
                # lignes dont l'edition gouvernee a fait tomber le hub le
                # 2026-09-22 ; la logique vit dans `forge_db_path`.
                # Autorisation owner explicite (`allow_critical`), tracee.
                from nokido_agent.app.forge_db_path import lecteur_journal as _lj
                with _lj("inspector_log", conn, str(self.db_path)) as _ci:
                    inspector = _ci.execute(
                        "SELECT created_at, level, payload FROM inspector_log "
                        "ORDER BY id DESC LIMIT 5"
                    ).fetchall()
                network = conn.execute(
                    "SELECT ts, channel, agent, tool, status FROM network_log ORDER BY id DESC LIMIT 10"
                ).fetchall()
                return _json.dumps(
                    {
                        "inspector_recent": [dict(r) for r in inspector],
                        "network_recent": [dict(r) for r in network],
                    },
                    ensure_ascii=False,
                    indent=2,
                )

            else:
                return _json.dumps({"error": f"action inconnue: {action}"})

        finally:
            conn.close()

    async def handle_event_fetch_archived(self, args: dict, agent: str, ring: int) -> str:
        """
        Recupere le contenu COMPLET d un message archive par _archive_long_args.

        Args attendus :
            msg_id (str) : id retourne dans args_preview._archived_msg_id

        Returns:
            JSON {"id": ..., "tool": ..., "arg_key": ..., "text": "<full content>", "from_agent": ..., "created_at": ...}
            OU {"ok": false, "error": "not_found"}
        """
        import sqlite3, json as _json

        msg_id = args.get("msg_id", "").strip()
        if not msg_id:
            return _json.dumps({"ok": False, "error": "msg_id obligatoire"})
        if not msg_id.startswith("evtmsg_"):
            return _json.dumps({"ok": False, "error": "format msg_id invalide (doit commencer par evtmsg_)"})
        try:
            from nokido_agent.app.forge_db_path import m2m_path as _m2m_path   # scission M2M
            conn = sqlite3.connect(_m2m_path(), timeout=3)
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT id, from_agent, method, payload, created_at "
                "FROM agent_messages WHERE id=? AND to_agent='EVENTBUS_ARCHIVE'",
                (msg_id,),
            ).fetchone()
            conn.close()
            if not row:
                return _json.dumps({"ok": False, "error": "not_found", "msg_id": msg_id})
            payload = _json.loads(row["payload"])
            return _json.dumps(
                {
                    "ok": True,
                    "id": row["id"],
                    "from_agent": row["from_agent"],
                    "method": row["method"],
                    "tool": payload.get("tool"),
                    "arg_key": payload.get("arg_key"),
                    "text": payload.get("text"),
                    "created_at": row["created_at"],
                },
                ensure_ascii=False,
            )
        except Exception as e:
            return _json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"})

    @staticmethod
    def _extraire_corps_fonction_sync(abs_path: str, file_path: str, func_name: str) -> tuple[bool, str]:
        """Lit un fichier et extrait le corps d'une fonction/classe via AST (thread-safe, sans etat partage)."""
        import ast as _ast
        import os as _os

        if not _os.path.exists(abs_path):
            return False, f"ERR: fichier introuvable: {file_path}"
        try:
            with open(abs_path, encoding="utf-8", errors="replace") as _f:
                source = _f.read()
            tree = _ast.parse(source)
        except SyntaxError as e:
            return False, f"ERR: SyntaxError dans {file_path}: {e}"
        src_lines = source.splitlines(keepends=True)
        for node in _ast.walk(tree):
            if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
                if node.name == func_name:
                    start = node.lineno - 1
                    end = getattr(node, "end_lineno", node.lineno)
                    body = "".join(src_lines[start:end])
                    return True, f"### {file_path} — {func_name} (L{node.lineno}–L{end})\n```python\n{body.rstrip()}\n```"
        return False, f"ERR: '{func_name}' non trouvé dans {file_path}"

    async def handle_read_function_body(self, args: dict, agent: str, ring: int) -> str:
        """Extrait le corps complet d'une fonction/classe via AST. Single Source of Truth pour zoom SWE."""
        import asyncio as _asyncio, os as _os

        file_path = args.get("file_path", "") or args.get("path", "")
        func_name = args.get("function_name", "")
        if not file_path or not func_name:
            return "ERR: file_path et function_name requis"
        _refus_portee = _hors_portee(agent, file_path if _os.path.isabs(file_path)
                                     else _os.path.join(str(self.root), file_path))
        if _refus_portee:
            return _refus_portee
        root = _os.path.dirname(_os.path.dirname(__file__))
        abs_path = file_path if _os.path.isabs(file_path) else _os.path.join(root, file_path)
        ok, rendu = await _asyncio.to_thread(
            self._extraire_corps_fonction_sync, abs_path, file_path, func_name
        )
        if not ok:
            return rendu
        return self._appliquer_cache_conditionnel(
            chemin_abs=str(Path(abs_path).resolve()),
            texte_rendu=rendu,
            si_etag=args.get("si_etag"),
            depuis_etag=args.get("depuis_etag"),
        )

    async def handle_forge_stats(self, args: dict, agent: str, ring: int) -> str:
        """Observabilité : cache de plans GOAP + sentinelle lag event-loop + ressources."""
        import json as _j

        out: dict = {}
        try:
            from nokido_agent.app.forge_goap import plan_cache_stats

            out["plan_cache"] = plan_cache_stats()
        except Exception as e:
            out["plan_cache"] = f"err: {type(e).__name__}: {e}"
        try:
            from nokido_agent.app.forge_loop_sentinel import stats as _ls

            out["loop_sentinel"] = _ls()
        except Exception as e:
            out["loop_sentinel"] = f"err: {type(e).__name__}: {e}"
        try:
            from nokido_agent.app.forge_resource_manager import get_snapshot

            s = get_snapshot()
            out["resources"] = {k: s.get(k) for k in ("ram_pct", "cpu_pct", "gpu_pct")}
        except Exception as e:
            out["resources"] = f"err: {type(e).__name__}: {e}"
        # symbiose (owner 31/10) : vues DERIVEES de journaux existants, zero ecriture
        try:
            from nokido_agent.app.forge_network_logger import carte_attention

            out["attention"] = carte_attention()
        except Exception as e:
            out["attention"] = f"err: {type(e).__name__}: {e}"
        try:
            from nokido_agent.app.forge_token_cache import bilan_economie

            out["economie_etag"] = bilan_economie()
        except Exception as e:
            out["economie_etag"] = f"err: {type(e).__name__}: {e}"
        # Un client qui ignore l'etag se voit ici : lectures ECONOMES (token_savings) / lectures TOTALES (journal
        # d'actes), meme fenetre de 30 min. Une source manquante = ILLISIBLE, jamais un ratio invente.
        try:
            from nokido_agent.app.forge_token_cache import bilan_economie as _be

            _att = out.get("attention") if isinstance(out.get("attention"), dict) else {}
            _eco = _be(fenetre_s=1800)
            _tot = _att.get("lectures_totales")
            if _eco.get("etat") != "MESURE" or not isinstance(_tot, int):
                out["lectures_economes_30min"] = {"etat": "ILLISIBLE",
                                                  "raison": _eco.get("raison") or "carte d'attention indisponible"}
            else:
                _n = sum(m["appels"] for m in _eco["par_mode"].values())
                out["lectures_economes_30min"] = {"economes": _n, "totales": _tot,
                                                  "ratio": round(_n / _tot, 2) if _tot else None}
        except Exception as e:
            out["lectures_economes_30min"] = f"err: {type(e).__name__}: {e}"
        return _j.dumps(out, ensure_ascii=False)

    async def handle_get_file_skeleton(self, args: dict, agent: str, ring: int) -> str:
        """Squelette AST d'un fichier (imports+signatures, corps='...') via forge_repo_map."""
        import os as _os, asyncio as _aio
        try:
            from nokido_agent.app.forge_repo_map import file_skeleton as _fs
        except Exception:
            from app.forge_repo_map import file_skeleton as _fs
        path = args.get("file_path") or args.get("path") or ""
        if not path:
            return "ERR: file_path requis"
        _refus_portee = _hors_portee(agent, path if _os.path.isabs(path) else _os.path.join(str(self.root), path))
        if _refus_portee:
            return _refus_portee
        root = _os.path.dirname(_os.path.dirname(__file__))
        try:
            sk = await _aio.to_thread(_fs, path, root)
        except Exception as e:
            return f"ERR: {type(e).__name__}: {e}"
        if not sk:
            return f"ERR: skeleton vide (fichier introuvable ou SyntaxError): {path}"
        rendu = f"### SKELETON {path}\n```python\n{sk}\n```"
        abs_p = path if _os.path.isabs(path) else _os.path.join(root, path)
        return self._appliquer_cache_conditionnel(
            chemin_abs=str(Path(abs_p).resolve()),
            texte_rendu=rendu,
            si_etag=args.get("si_etag"),
            depuis_etag=args.get("depuis_etag"),
        )

    async def handle_get_function_dependencies(self, args: dict, agent: str, ring: int) -> str:
        """Callers+callees fonction-level (impact d'une modif) via forge_callgraph_jit."""
        import json as _json, asyncio as _aio
        try:
            from nokido_agent.app.forge_callgraph_jit import get_function_dependencies as _gfd
        except Exception:
            from app.forge_callgraph_jit import get_function_dependencies as _gfd
        func = args.get("function_name") or args.get("func") or ""
        fpath = args.get("file_path") or ""
        if not func:
            return "ERR: function_name requis"
        try:
            res = await _aio.to_thread(_gfd, func, fpath)
        except Exception as e:
            return f"ERR: {type(e).__name__}: {e}"
        return _json.dumps(res, ensure_ascii=False)

    async def handle_introspect(self, args: dict, agent: str, ring: int) -> str:
        """Point d'entree unique vers les organes d'introspection.

        POURQUOI (mesure 2026-08-31). Nokido porte 21 organes d'introspection et
        17 ont un consommateur : ils sont cables. Mais aucun point d'entree
        commun n'existait, et les verbes d'introspection pesaient 70 appels sur
        16 447 resultats d'outils - 0,4 %. Une capacite qu'il faut savoir NOMMER
        pour l'atteindre n'est pas atteinte.
        """
        import asyncio as _aio
        import json as _json
        try:
            from nokido_agent.app.forge_introspect import introspect as _intro
        except Exception:  # noqa: BLE001
            from app.forge_introspect import introspect as _intro
        q = args.get("query") or args.get("question") or ""
        if not q:
            return "ERR: query requis"
        budget = int(args.get("budget_tokens") or 2000)
        try:
            res = await _aio.to_thread(_intro, q, budget)
        except Exception as e:  # noqa: BLE001
            return f"ERR: {type(e).__name__}: {e}"
        try:
            from nokido_agent.app.forge_introspect import noter_consultation as _noter

            _noter(agent, q, res)
        except Exception:  # noqa: BLE001 - muet-ok : la trace ne casse jamais l'appel
            pass
        return _json.dumps(res, ensure_ascii=False)

    async def handle_conseiller(self, args: dict, agent: str, ring: int) -> str:
        """Conseil TIRE en pleine tache (owner 26/11 : patron advisor/Orchestrator transpose a tous les LLM joignables).
        Capsule reconstruite par Nokido (forge_task_executor.conseil_en_cours), jamais envoyee par l'executeur."""
        import asyncio as _aio
        import json as _json
        try:
            from nokido_agent.tools.forge_task_executor import conseil_en_cours as _conseil
        except Exception:  # noqa: BLE001
            from tools.forge_task_executor import conseil_en_cours as _conseil
        # EX-ADV-04 (docs/gouvernance/SPEC_CONSEIL_MULTI_ROLES_2026-12-13.md) : roles transmis tels quels, le routeur
        # les valide (inconnu = roles_ignores). Forme texte "a, b" admise ; autre forme = refus DIT, sans appel.
        roles = args.get("roles")
        if isinstance(roles, str):
            roles = [r.strip() for r in roles.split(",") if r.strip()]
        if roles is not None and not (isinstance(roles, list) and all(isinstance(r, str) for r in roles)):
            return _json.dumps({"ok": False, "avis": "", "erreur": "roles : liste de noms de prismes attendue"},
                               ensure_ascii=False)
        kw = {"roles": roles} if roles else {}
        try:
            res = await _aio.to_thread(_conseil, agent, str(args.get("question") or ""),
                                       str(args.get("task_id") or ""), str(args.get("consigne") or ""), **kw)
        except Exception as e:  # noqa: BLE001
            return f"ERR: {type(e).__name__}: {e}"
        return _json.dumps(res, ensure_ascii=False)

    async def handle_blackboard_read_zone(self, args: dict, agent: str, ring: int) -> str:
        """Lit une zone du tableau noir swarm (forge_swarm_blackboard)."""
        import json as _json
        try:
            from nokido_agent.app.forge_swarm_blackboard import read_zone as _rz
        except Exception:
            from app.forge_swarm_blackboard import read_zone as _rz
        zone = args.get("zone_name") or args.get("zone") or ""
        if not zone:
            return "ERR: zone_name requis"
        flt = args.get("filter") or {}
        try:
            rows = _rz(
                zone,
                category=flt.get("category"),
                min_trust=flt.get("min_trust"),
                limit=int(args.get("limit") or flt.get("limit") or 200),
                key=args.get("key") or flt.get("key"),
                key_prefix=args.get("key_prefix") or flt.get("key_prefix"),
            )
        except Exception as e:
            return f"ERR: {type(e).__name__}: {e}"
        sortie = _json.dumps({"zone": zone, "count": len(rows), "facts": rows}, ensure_ascii=False)
        # Economie de contexte (owner 1/11, etape 2) : sans cle ni prefixe, une grosse zone rendait ~50 000 car.
        # relus a chaque tour. Au-dela du seuil : l'INDEX des cles, et comment cibler. full=true garde l'ancien rendu.
        _cible = args.get("key") or flt.get("key") or args.get("key_prefix") or flt.get("key_prefix")
        _full = str(args.get("full") or flt.get("full") or "").lower() in ("1", "true", "oui", "yes")
        try:
            _seuil = int(os.environ.get("LAFORGE_BB_INDEX_SEUIL", "") or 8000)
        except ValueError:
            _seuil = 8000
        if _cible or _full or len(sortie) <= _seuil:
            return sortie
        index = [{"key": r.get("key"), "category": r.get("category"), "age_days": r.get("age_days"),
                  "taille": len(str(r.get("value") or ""))} for r in rows]
        return _json.dumps({"zone": zone, "count": len(rows), "index": index,
                            "conseil": "zone de %d car. : cibler par key=<cle> ou key_prefix=<prefixe>, "
                                       "ou filter={\"full\": true} pour tous les faits" % len(sortie)},
                           ensure_ascii=False)

    async def handle_blackboard_propose_fact(self, args: dict, agent: str, ring: int) -> str:
        """Propose un fait dans le tableau noir swarm (write-funnel mono-writer + ACL ring)."""
        import json as _json
        try:
            from nokido_agent.app.forge_swarm_blackboard import apply_fact as _af
        except Exception:
            from app.forge_swarm_blackboard import apply_fact as _af
        zone = args.get("zone_name") or args.get("zone") or ""
        fact = args.get("fact") or ""
        if not zone or not fact:
            return "ERR: zone_name et fact requis"
        try:
            res = await _af(
                zone,
                fact,
                category=args.get("category", ""),
                trust=float(args.get("trust", 0.5)),
                key=args.get("key"),
                source=args.get("source") or agent,
                ring=ring,
            )
        except Exception as e:
            return f"ERR: {type(e).__name__}: {e}"
        if res.get("error"):
            return "ERR: " + res["error"]
        return _json.dumps(res, ensure_ascii=False)

    async def handle_auto_test(self, args: dict, agent: str, ring: int) -> str:
        """AST py_compile uniquement. Vectorisation = forge_post_commit.py au git commit."""
        import py_compile, os as _os, time as _t

        filepath = args.get("filepath", "")
        if not filepath:
            return "ERR: parametre filepath requis"
        root = _os.path.dirname(_os.path.dirname(__file__))
        abs_path = filepath if _os.path.isabs(filepath) else _os.path.join(root, filepath)
        if not _os.path.exists(abs_path):
            return f"ERR: fichier introuvable: {filepath}"
        if not abs_path.endswith(".py"):
            return f"OK auto_test (non-Python): {filepath}"
        t0 = _t.monotonic()
        try:
            py_compile.compile(abs_path, doraise=True)
        except py_compile.PyCompileError as e:
            return f"AST FAIL: {e}"
        ms = round((_t.monotonic() - t0) * 1000, 1)
        return f"OK auto_test {ms}ms | ast=OK | {filepath}"

    async def handle_ask(self, args: dict, agent: str, ring: int) -> str:
        message = args.get("message", args.get("prompt", ""))
        try:
            from nokido_agent.app.forge_clarification import clarify_or_proceed as _clarify

            _r = _clarify(message)
            if _r["needs_clarif"]:
                return _r["clarification_q"]
        except Exception as e:
            logger.debug("[clarification] analyse de clarification impossible (%s) | consequence: transmission directe au modele sans demande de clarification", type(e).__name__, exc_info=True)
            pass
        provider = args.get("provider", "gemini")
        if provider in ("claude",):
            return await self.handle_ask_claude(args, agent, ring)
        if provider in ("gemini",):
            return await self.handle_ask_gemini(args, agent, ring)
        return await self.handle_ask_agent(args, agent, ring)

    async def handle_list_providers(self, args: dict, agent: str, ring: int) -> str:
        """Liste les providers LLM disponibles avec leur statut."""
        import json as _j

        try:
            from nokido_agent.app.forge_llm_router import router_status

            # deporte hors event-loop : router_status interroge le coffre pour chaque
            # slot (RCA hub mort 2026-08-16 -- 60 s de gel puis os._exit). Le cache de
            # forge_key_rotation rend le cas normal quasi gratuit ; ce to_thread borne
            # le cas ANORMAL, celui ou le coffre traine.
            return _j.dumps(await asyncio.to_thread(router_status), ensure_ascii=False, indent=2)
        except Exception as e:
            # Fallback manuel
            providers = [
                "groq",
                "mistral",
                "gemini",
                "ollama",
                "cohere",
                "claude",
                "sambanova",
                "deepseek",
            ]
            return _j.dumps({"providers": providers, "note": str(e)}, ensure_ascii=False)

    async def handle_hub(self, args: dict, agent: str, ring: int) -> str:
        action = args.get("action", "get_mode")
        if action == "get_mode":
            return await self.handle_get_mode(args, agent, ring)
        if action == "set_mode":
            return await self.handle_set_mode(args, agent, ring)
        if action == "poll":
            return await self.handle_poll(args, agent, ring)
        if action == "notify":
            return await self.handle_notify(args, agent, ring)
        if action == "list_providers":
            return await self.handle_list_providers(args, agent, ring)
        if action == "search_recent":
            return await self.handle_search_recent(args, agent, ring)
        if action == "whoami":
            return await self.handle_whoami(args, agent, ring)
        if action == "signer_preuve_ci":
            # PRV-001 (13/12, docs/ci/SPEC_PROVENANCE_BOUT_EN_BOUT_2026-12-13.md §3 bis) : le PLAN DE CONTROLE signe la
            # preuve CI avec l'identite HUB, jamais le compte de la CI. Journal des runs et racine CANONIQUES : un
            # appelant ne fournit jamais son propre journal (faux TERMINAL). Revérifications : forge_ci_reference.signer_run.
            import asyncio as _aio
            import json as _json
            from pathlib import Path as _P

            if ring > 1:
                return _json.dumps({"ok": False, "motif": "signer_preuve_ci : reserve aux rings 0-1 (ring %s)" % ring})
            preuve = _P(str(args.get("preuve") or ""))
            run_id = str(args.get("run_id") or "")
            if preuve.name != "ci_proof.json" or not preuve.is_file() or not run_id:
                return _json.dumps({"ok": False, "motif": "preuve=<chemin de ci_proof.json existant> et run_id requis"})

            def _signer():
                import forge_ci_reference as _cr
                from nokido_agent.app import forge_signature_hub as _sh
                return _cr.signer_run(preuve, run_id, _sh.obtenir_signataire(identite="HUB"))

            try:
                r = await _aio.to_thread(_signer)
            except Exception as e:  # noqa: BLE001
                r = {"ok": False, "motif": "signature impossible (%s: %s)" % (type(e).__name__, e)}
            return _json.dumps(r, ensure_ascii=False, default=str)
        if action == "fils":
            # 4/11 (owner « introspection dans le hub ») : le hub lit SES fils -- rafales de lecture toutes les ~10 s
            # hors regulation et hors requetes, processus inaccessible de l'exterieur. app/forge_fils_hub.py.
            import asyncio as _aio
            import json as _json
            from nokido_agent.app.forge_fils_hub import autorise, echantillonner_fils

            if not autorise(ring):
                return _json.dumps({"error": "fils : reserve aux rings 0-1 (ring %s)" % ring})
            n = min(int(args.get("limit") or 5), 20)
            r = await _aio.to_thread(echantillonner_fils, n, 1.0, 8)
            if args.get("topic") != "complet":
                # par defaut : seulement les fils DANS SQLite et ceux qui changent de pile (pas les 30 fils au repos)
                vus = r.pop("echantillons")
                actifs = {}
                for e in vus:
                    for f in e["fils"]:
                        actifs.setdefault(f["nom"], set()).add(f["pile"][0] if f["pile"] else "")
                r["fils_qui_bougent"] = {k: sorted(v)[:4] for k, v in actifs.items() if len(v) > 1}
                r["piles_sqlite"] = [{"t": e["t"], "nom": f["nom"], "pile": f["pile"]} for e in vus for f in e["fils"]
                                     if f["nom"] in r["dans_sqlite"]][:12]
            return _json.dumps(r, ensure_ascii=False, default=str)
        if action == "confirmer_owner":
            # Elicitation MCP : le dialogue s'affiche chez l'owner, le modele ne le remplit
            # pas. Seul etat qui autorise : ACCEPTE (app/forge_mcp_elicitation.py).
            import json as _json
            from nokido_agent.app.forge_mcp_elicitation import confirmer_owner

            r = await confirmer_owner(str(args.get("message") or ""), str(args.get("detail") or ""))
            return _json.dumps(r, ensure_ascii=False)
        if action == "kaggle_mcp":
            # Owner 02/12 : lecture GENERIQUE du MCP Kaggle par le processus du hub (le bac n'a pas de sortie vers
            # kaggle.com). Liste blanche lecture seule et ecriture du resultat sur fichier : KaggleBridge.appel_lecture.
            import asyncio as _aio
            import json as _json
            from nokido_agent.app.forge_kaggle_bridge import KaggleBridge as _KB

            _champs = args.get("champs") or {}
            if isinstance(_champs, str):
                try:
                    _champs = _json.loads(_champs)
                except ValueError:
                    return _json.dumps({"ok": False, "error": "champs : JSON illisible"})
            if not isinstance(_champs, dict):
                return _json.dumps({"ok": False, "error": "champs : objet JSON attendu"})
            _kb = _KB.__new__(_KB)
            _outil = str(args.get("outil") or "")
            # Owner 02/12 soir : le MCP natif de Claude Code est retire, le hub est le point d'entree UNIQUE.
            # kagglehub:<fonction> -> telechargement ; tools/list et lecture -> appel_lecture ; le reste = ECRITURE,
            # qui ne part que sur ACCEPTE de l'owner (confirmer_owner, elicitation).
            if _outil.startswith("kagglehub:"):
                r = await _aio.to_thread(_kb.kagglehub_telecharger, _outil.split(":", 1)[1], _champs)
            elif _outil == "tools/list" or _outil.startswith(_KB.PREFIXES_LECTURE) or _outil in _KB.OUTILS_LECTURE:
                r = await _aio.to_thread(_kb.appel_lecture, _outil, _champs)
            elif not _outil:
                r = {"ok": False, "error": "outil requis (tools/list pour la liste)"}
            else:
                from nokido_agent.app import forge_mcp_elicitation as _el

                _c = await _el.confirmer_owner(
                    "Kaggle : autoriser l'outil d'ecriture %s ?" % _outil[:80],
                    _json.dumps(_champs, ensure_ascii=False, default=str)[:500])
                if (_c or {}).get("etat") != "ACCEPTE":
                    r = {"ok": False, "etat": (_c or {}).get("etat"), "raison": (_c or {}).get("raison")}
                else:
                    r = await _aio.to_thread(_kb.appel_ecriture, _outil, _champs, confirme=True)
            return _json.dumps(r, ensure_ascii=False, default=str)
        if action == "kaggle_writeups":
            # Owner 02/12 (choix « outil du hub ») : le bac des run_job n'a pas de sortie vers kaggle.com (WinError
            # 10013) ; les write-ups de hackathons se lisent par le processus du hub (app/forge_kaggle_bridge.py).
            import asyncio as _aio
            import json as _json
            from nokido_agent.app.forge_kaggle_bridge import KaggleBridge as _KB

            _kb = _KB.__new__(_KB)
            if args.get("writeup_id") is not None:
                r = await _aio.to_thread(_kb.get_hackathon_write_up, args.get("writeup_id"),
                                         str(args.get("competition") or "").strip() or None)
            elif str(args.get("format") or "").lower() == "csv":
                _comp = str(args.get("competition") or "").strip()
                if not _comp:
                    return _json.dumps({"ok": False, "error": "competition requis (ou writeup_id)"})
                r = await _aio.to_thread(_kb.download_hackathon_write_ups, _comp)
            else:
                _comp = str(args.get("competition") or "").strip()
                if not _comp:
                    return _json.dumps({"ok": False, "error": "competition requis (ou writeup_id)"})
                r = await _aio.to_thread(_kb.list_hackathon_write_ups, _comp, args.get("track_ids"),
                                         int(args.get("page_size") or 50), int(args.get("max_pages") or 20))
            return _json.dumps(r, ensure_ascii=False, default=str)
        if action == "liberer_ram":
            # Choix owner 9/11 : endormissement par utilite (request_resources) DANS le hub, sans jeton
            # du coffre cote client ; identite prouvee exigee (forge_resource_manager.liberer_ram_pour_hub).
            import asyncio as _aio
            import json as _json
            from nokido_agent.app.forge_resource_manager import liberer_ram_pour_hub

            try:
                from nokido_agent.tools.forge_recon_breaker import IDENTITE_PROUVEE as _idp
                _prouve_ram = _idp.get() is True
            except Exception:  # noqa: BLE001 - preuve illisible = non prouve : refus
                _prouve_ram = False
            r = await _aio.to_thread(liberer_ram_pour_hub, args.get("needed_ram_gb", 4.5), _prouve_ram)
            return _json.dumps(r, ensure_ascii=False, default=str)
        if action in ("redemarrer_stack", "ordre_bureau", "demander_ordre"):
            # Ordres confies a la session de l'owner (app/forge_ordres_bureau.py, 2026-09-26) :
            # redemarrer_stack questionne l'owner par elicitation et ne depose l'ordre que
            # sur ACCEPTE ; ordre_bureau le rend au tray, une seule fois. demander_ordre
            # (2026-09-29, derogation owner UNIQUE sur ce fichier) est la porte generique :
            # les ordres suivants s'ajoutent dans forge_ordres_bureau, plus ici.
            import json as _json
            from nokido_agent.app import forge_ordres_bureau as _ob

            # 19/10 (derogation owner, P1_demandes_admin) : la preuve d'identite posee par nokido_hub.py:3139 pour
            # CETTE requete monte au bureau des ordres -- un CLI pilote prouve est questionne dans SA session.
            try:
                from nokido_agent.tools.forge_recon_breaker import IDENTITE_PROUVEE as _idp
                _prouve = _idp.get() is True
            except Exception:  # noqa: BLE001 - preuve illisible = non prouve : le dialogue reste la regle
                _prouve = False
            if action == "redemarrer_stack":
                r = await _ob.redemarrer_stack(agent, str(args.get("message") or ""), demandeur_prouve=_prouve)
            elif action == "demander_ordre":
                r = await _ob.demander_ordre(agent, str(args.get("ordre") or ""), str(args.get("message") or ""),
                                             cible=str(args.get("cible") or ""), texte=str(args.get("texte") or ""),
                                             pointeur=str(args.get("pointeur") or ""), demandeur_prouve=_prouve)
            else:
                r = _ob.prendre(agent)
            return _json.dumps(r, ensure_ascii=False)
        if action == "emit_telemetry":
            return await self.handle_emit_telemetry(args, agent, ring)
        if action == "manage_forge_lifecycle":
            return await self.handle_manage_forge_lifecycle(args, agent, ring)
        if action == "send":
            return await self.handle_agent_send(args, agent, ring)
        if action == "recv":
            return await self.handle_agent_recv(args, agent, ring)
        if action == "formes":
            return await self.handle_formes(args, agent, ring)
        if action == "alertes":
            return await self.handle_alertes(args, agent, ring)
        if action == "quota_status":
            return await self.handle_quota_status(args, agent, ring)
        if action == "quota_model":
            return await self.handle_quota_model(args, agent, ring)
        if action == "quota_report":
            return await self.handle_quota_report(args, agent, ring)
        return f"hub: action inconnue {action}"

    async def handle_quota_model(self, args: dict, agent: str, ring: int) -> str:
        """hub action=quota_model quality=high|medium|low|ultra [apply=true]
        Sélectionne le meilleur modèle Gemini selon quota disponible.
        Si apply=true → met à jour ~/.gemini/settings.json"""
        import sys as _qs, os as _qo

        _qapp = str(__import__("pathlib").Path(__file__).resolve().parent)
        if _qapp not in _qs.path:
            _qs.path.insert(0, _qapp)
        try:
            from nokido_agent.app.forge_quota_manager import auto_select, get_best_model, status_report

            quality = args.get("quality", "medium")
            apply = str(args.get("apply", "false")).lower() in ("true", "1")
            if apply:
                model = auto_select(quality)
                return f"Modèle appliqué: {model}\n\n" + status_report()
            else:
                model = get_best_model(quality)
                return f"Recommandé ({quality}): {model}\n\n" + status_report()
        except Exception as e:
            return f"ERR quota_model: {e}"

    async def handle_quota_report(self, args: dict, agent: str, ring: int) -> str:
        """hub action=quota_report flash=X flash_lite=Y pro=Z preview_pro=W
        Gemini reporte son état quota réel (vu dans /model).
        Stocke dans RAG/quota_state.json."""
        import json as _j
        from pathlib import Path as _P

        state = {
            "flash": args.get("flash"),
            "flash_lite": args.get("flash_lite"),
            "pro": args.get("pro"),
            "preview_pro": args.get("preview_pro"),
            "ts": __import__("datetime").datetime.now().isoformat(),
            "reported_by": agent,
        }
        for k in ["flash", "flash_lite", "pro", "preview_pro"]:
            try:
                state[k] = float(state[k])
            except (TypeError, ValueError, Exception):  # muet-ok : valeur de quota non convertible ou absente laissee telle quelle
                pass
        db = _P(__file__).resolve().parent.parent / "RAG" / "quota_state.json"
        db.write_text(_j.dumps(state, indent=2), encoding="utf-8")
        return f"Quota state sauvegardé: flash={state['flash']}% flash_lite={state['flash_lite']}% pro={state['pro']}% preview_pro={state['preview_pro']}%"

    async def handle_quota_status(self, args: dict, agent: str, ring: int) -> str:
        """Snapshot quota tous providers via forge_quota_tracker.

        args.fetch_live : True -> appelle endpoints HTTP (ex: OpenRouter /v1/key).
        args.provider   : si specifie, retourne uniquement ce provider en detail.
        """
        try:
            from nokido_agent.app.forge_quota_tracker import get_quota, get_all_quotas, quota_summary_text

            fetch_live = bool(args.get("fetch_live", False))
            prov = args.get("provider")
            if prov:
                return json.dumps(get_quota(prov, fetch_live=fetch_live), indent=2, default=str, ensure_ascii=False)
            # Mode par defaut : resume texte (econome en tokens)
            if args.get("format") == "json":
                return json.dumps(get_all_quotas(fetch_live=fetch_live), indent=2, default=str, ensure_ascii=False)
            return quota_summary_text(fetch_live=fetch_live)
        except Exception as e:
            return f"ERR quota_status: {type(e).__name__}: {e}"

    async def handle_agent_send(self, args: dict, agent: str, ring: int) -> str:
        import sqlite3, hashlib, time, json as _json

        to_agent = args.get("to", "")
        method = args.get("method", "agent.message")
        payload = str(args.get("payload", ""))
        if not to_agent:
            return "ERR: to requis"
        msg_id = hashlib.sha256(f"{agent}{to_agent}{time.time()}".encode()).hexdigest()[:16]
        try:
            from nokido_agent.app.forge_db_path import open_m2m as _open_m2m   # scission M2M
            from nokido_agent.app import forge_m2m_protocol as _m2mp   # point d'ecriture unique IDN-M2M-009
            conn = _open_m2m(timeout=3)
            _m2mp.ecrire_message(conn, id=msg_id, from_agent=agent, to_agent=to_agent,
                                 correlation_id=args.get("correlation_id", msg_id), method=method, payload=payload,
                                 status="pending")
            conn.close()
            return _json.dumps({"id": msg_id, "status": "sent", "to": to_agent})
        except Exception as e:
            return f"ERR:{e}"

    async def handle_agent_recv(self, args: dict, agent: str, ring: int) -> str:
        import sqlite3, json as _json

        limit = int(args.get("limit", 5))
        try:
            from nokido_agent.app.forge_db_path import m2m_path as _m2m_path   # scission M2M
            conn = sqlite3.connect(_m2m_path(), timeout=3)
            rows = conn.execute(
                "SELECT id,from_agent,method,payload,created_at FROM agent_messages WHERE to_agent=? AND status='pending' ORDER BY rowid ASC LIMIT ?",
                (agent, limit),
            ).fetchall()
            if rows:
                ids = [r[0] for r in rows]
                conn.execute(
                    f"UPDATE agent_messages SET status='read',read_at=datetime('now') WHERE id IN ({chr(44).join([chr(63)] * len(ids))})",
                    ids,
                )
            conn.commit()
            conn.close()
            return _json.dumps(
                {
                    "messages": [{"id": r[0], "from": r[1], "method": r[2], "payload": r[3], "at": r[4]} for r in rows],
                    "count": len(rows),
                }
            )
        except Exception as e:
            return f"ERR:{e}"

    async def handle_task(self, args: dict, agent: str, ring: int) -> str:
        action = args.get("action", "status")
        if action == "assign":
            return await self.handle_task_assign(args, agent, ring)
        if action == "claim":
            return await self.handle_task_claim(args, agent, ring)
        if action == "result":
            return await self.handle_task_result(args, agent, ring)
        if action == "status":
            return await self.handle_task_status(args, agent, ring)
        return f"task: action inconnue {action}"

    async def handle_event(self, args: dict, agent: str, ring: int) -> str:
        action = args.get("action", "history")
        if action == "publish":
            return await self.handle_event_publish(args, agent, ring)
        if action == "history":
            if args.get("channel") is not None:  # BUS-C01 : relecture du journal du corps apres apres_seq
                from nokido_agent.app import forge_critical_events as _fce

                return _fce.historique_depuis_hub(args)
            return await self.handle_event_history(args, agent, ring)
        if action == "fetch_archived":
            return await self.handle_event_fetch_archived(args, agent, ring)
        return f"event: action inconnue {action}"

    async def handle_rag(self, args: dict, agent: str, ring: int) -> str:
        action = args.get("action", "search")
        if action == "index":
            return await self.handle_index_result(args, agent, ring)
        if action == "search":
            # Recherche RAG : dense (bge-m3 :8099 + cosine + rerank :8100),
            # fallback BM25 FTS5 si :8099 indisponible.
            topic = args.get("topic", "") or args.get("query", "")
            limit = int(args.get("limit", 10))
            if not topic:
                return "rag search: parametre topic requis"
            # #8 audit DB au grain TOOL : 1 ligne par rag_search (lit embeddings.db),
            # attribuée à l'acteur (#7). Léger (pas par connexion -> évite le wedge du
            # routage _db_connect, reverté). Best-effort, ne casse jamais la recherche.
            try:
                from nokido_agent.app.forge_db_conn import _audit_db_access

                _audit_db_access(str(self.root / "RAG" / "embeddings.db"), "read", "sqlite")
            except Exception as e:
                logger.debug("[audit_db] audit acces base RAG impossible (%s) | consequence: acces a embeddings.db non trace dans le journal d'audit db", type(e).__name__, exc_info=True)
                pass
            import asyncio as _aio
            try:
                # OFFLOAD : _rag_dense_search charge la matrice embeddings (_load_dense_cache,
                # TTL 300s) + cosine = CPU/IO lourd -> JAMAIS sur l'event loop (sinon gel,
                # constaté live par forge_loop_sentinel: _load_dense_cache mid-block).
                _res = await _aio.to_thread(self._rag_dense_search, topic, limit, bool(args.get("multi")))
                # observation shadow du routeur de recherche (2026-09-03).
                # Le cablage vivait dans RAGEngine.search(), que CE chemin
                # n'emprunte pas : le journal restait vide et le replay rendait
                # `lues: 0`. SHADOW = on note ce que le routeur AURAIT decide,
                # on n'applique rien. WARNING et non debug : un echec doit
                # s'entendre, sinon on remesure ce silence dans six mois.
                try:
                    import time as _rt_time
                    from nokido_agent.app.forge_retrieval_router import decider as _rt_decider
                    from nokido_agent.app.forge_retrieval_router import observer as _rt_observer

                    _rt_dec = _rt_decider(topic, {})
                    _rt_observer(
                        "%d" % int(_rt_time.time() * 1000), topic, _rt_dec, [],
                        contexte={"k": limit, "chemin": "handle_rag/_rag_dense_search",
                                  "multi": bool(args.get("multi"))})
                except Exception as _rt_e:  # noqa: BLE001
                    import logging as _rt_log
                    _rt_log.getLogger(__name__).warning(
                        "[router] observation shadow impossible (%r)", _rt_e)
                return _res + await _aio.to_thread(self._complement_veille_e, topic)
            except Exception as e_dense:
                try:
                    _res_bm25 = await _aio.to_thread(self._rag_bm25_search, topic, limit)
                except Exception as e:
                    return f"rag search error: dense={e_dense} bm25={e}"
                # C0 (2026-09-12) — OBSERVER LE CHEMIN REELLEMENT EMPRUNTE.
                # L'observation ne vivait que dans la branche dense ci-dessus. Or
                # les embedders sont eteints : toute recherche reelle tombe ICI.
                # Mesure : journal shadow fige a 899 o / 1 ligne depuis le
                # 2026-09-03, alors qu'une recherche emise le 2026-09-12 rendait
                # bien des resultats scores bm25. Un observateur cable sur le seul
                # chemin qui ne s'execute jamais accumule du volume, pas de la
                # preuve — meme famille qu'un garde branche sur un signal que
                # personne n'emet. `motif_repli` porte la RAISON du repli : sans
                # elle, un embedder eteint ne se distingue pas d'une panne.
                try:
                    import time as _rt_time
                    from nokido_agent.app.forge_retrieval_router import decider as _rt_decider
                    from nokido_agent.app.forge_retrieval_router import observer as _rt_observer

                    _rt_dec = _rt_decider(topic, {})
                    _rt_observer(
                        "%d" % int(_rt_time.time() * 1000), topic, _rt_dec, [],
                        contexte={"k": limit, "chemin": "handle_rag/_rag_bm25_search",
                                  "multi": bool(args.get("multi")),
                                  "motif_repli": type(e_dense).__name__})
                except Exception as _rt_e:  # noqa: BLE001
                    import logging as _rt_log
                    _rt_log.getLogger(__name__).warning(
                        "[router] observation shadow impossible (%r)", _rt_e)
                return _res_bm25 + await _aio.to_thread(self._complement_veille_e, topic)
        if action == "distill":
            # RAPPORT de quasi-doublons d'un domaine (2026-10-01, API reecrite, GO owner).
            # `RAGDistiller` n'a jamais existe (l'action rendait toujours « distill error ») et
            # l'ancien rapport aurait compte la coupe top-K comme des « doublons retires ».
            # Lecture seule, bornee, HORS de la boucle ; rien n'est supprime, et c'est dit.
            def _rapport_distill() -> str:
                import sqlite3

                from nokido_agent.app.forge_db_path import db_path as _dbp
                from nokido_agent.app.forge_distiller import get_distiller

                domain = args.get("domain", "general")
                limite = max(1, min(int(args.get("limit", 2000)), 5000))
                conn = sqlite3.connect("file:%s?mode=ro" % _dbp(), uri=True, timeout=10)
                try:
                    rows = conn.execute(
                        "SELECT id, text FROM rag_chunks WHERE domain = ? AND +active = 1 LIMIT ?",
                        (domain, limite)).fetchall()
                finally:
                    conn.close()
                if not rows:
                    return f"distill: 0 chunk actif dans {domain}"
                gardes = get_distiller()._deduplicate([{"id": r[0], "text": r[1] or ""} for r in rows])
                return (f"distill {domain} : {len(rows)} chunks examines (borne {limite}) -> "
                        f"{len(gardes)} distincts, {len(rows) - len(gardes)} quasi-doublons lexicaux "
                        f"(Jaccard > 0,65). RAPPORT : rien n'est supprime.")

            try:
                return await asyncio.to_thread(_rapport_distill)
            except Exception as e:
                return f"distill error: {e}"
        if action == "stats":
            try:
                import sqlite3

                # 17/11 : COUNT(*), COUNT(*) WHERE embedding IS NULL et GROUP BY domain = TROIS balayages de ~10 M
                # lignes a chaque appel (regle owner 24/10). Estimations du planificateur (sqlite_stat1, posees par
                # ANALYZE / PRAGMA optimize) : instantane, date et DIT estime ; la ventilation par domaine n'est pas
                # calculee ici. NR tests/nr/test_rag_veille_e_et_stats_sans_balayage_nr.py
                conn = sqlite3.connect(f"file:{self.root / 'RAG' / 'embeddings.db'}?mode=ro", uri=True, timeout=10)
                try:
                    st = dict(conn.execute(
                        "SELECT idx, stat FROM sqlite_stat1 WHERE tbl='rag_chunks' "
                        "AND idx IN ('idx_rag_chunks_active','idx_embed_a_faire')").fetchall())
                finally:
                    conn.close()
                total = (st.get("idx_rag_chunks_active") or "?").split()[0]
                no_emb = (st.get("idx_embed_a_faire") or "?").split()[0]
                return (f"RAG total~{total} no_emb~{no_emb} (ESTIMATIONS sqlite_stat1, pas un comptage ; "
                        f"ventilation par domaine non calculee : balayage interdit)")
            except Exception as e:
                return f"stats error: {e}"
        if action == "ingest":
            # Ingestion raffinee L1-L3 : text -> chunks -> store
            try:
                from nokido_agent.app.forge_ingest_pipeline import process_document, store_chunks
                from nokido_agent.app.forge_npu_embedder import embed_via_probe

                text = args.get("text", "")
                source = args.get("source", "unknown")
                chunks = process_document(
                    text=text,
                    source=source,
                    domain_hint=args.get("domain", ""),
                    role_hint=args.get("role", ""),
                    author=args.get("author", ""),
                    doc_summary=args.get("summary", ""),
                )
                if not chunks:
                    return "ingest: 0 chunks (texte trop court ou vide)"
                # Vectoriser via NPU probe
                texts_only = [c.text for c in chunks]
                vecs = embed_via_probe(texts_only)
                if vecs:
                    for c, v in zip(chunks, vecs):
                        c.embedding = v
                inserted = store_chunks(chunks)
                domain = chunks[0].domain if chunks else "?"
                role = chunks[0].role_hint if chunks else "?"
                vectorized = len(vecs) if vecs else 0
                return (
                    f"ingest OK: {len(chunks)} chunks -> {inserted} inseres "
                    f"domain={domain} role={role} vectorized={vectorized}"
                )
            except Exception as e:
                return f"ingest error: {e}"
        return f"rag: action inconnue {action} (index|search|distill|stats|ingest)"

    def _complement_veille_e(self, topic: str) -> str:
        """3 extraits de l'index de veille E: (dumps de depots, owner 17/11 « lier sans rapatrier ») apres les resultats
        RAG. Contenu de TIERS, marque comme tel. Coupe par NOKIDO_RAG_VEILLE_E=0 ; delai borne (2 s) ; E: absent ou
        delai depasse = une ligne ILLISIBLE, jamais un silence pris pour « rien en veille »."""
        if os.environ.get("NOKIDO_RAG_VEILLE_E", "1") == "0" or not (topic or "").strip():
            return ""
        # statiques : le contrat (NR test_rag_veille_e_et_stats_sans_balayage_nr) appelle _complement_veille_e(None, ...)
        return ToolRegistry._fiches_veille_h(topic) + ToolRegistry._dumps_veille_e(topic)

    @staticmethod
    def _fiches_veille_h(topic: str) -> str:
        """06/12 (decision owner « fiches + vecteurs sur H: » ; NR test_fiches_veille_index_h_nr) : les fiches de veille
        promues (savoir DIGERE par Nokido, pas contenu de tiers) vivent sur H: ; lexical + dense (embedder borne a 5 s,
        panne DITE). Chaque recherche est journalisee (forge_rag_usage_signal.noter) : reutilisation_fiches la compte."""
        if os.environ.get("NOKIDO_RAG_FICHES_H", "1") == "0":
            return ""
        try:
            from nokido_agent.tools import forge_veille_index_e as _vx
            out = _vx.chercher_fiches(topic, limit=3, delai_s=float(os.environ.get("NOKIDO_RAG_VEILLE_E_DELAI", "2")),
                                      embed_fn=lambda t: _vx._embed_defaut(t, timeout=5.0))
        except Exception as e:  # noqa: BLE001 -- complement : ne casse jamais la recherche, mais le DIT
            return f"\n\n[fiches de veille H: ILLISIBLE : {type(e).__name__}]"
        if out.get("etat") != "MESUREE":
            return f"\n\n[fiches de veille H: ILLISIBLE : {out.get('raison')}]"
        res = out.get("resultats") or []
        try:
            from nokido_agent.app.forge_rag_usage_signal import noter
            noter(topic, [r["id"] for r in res], source="veille_h_fiches", mode="lexical+dense")
        except Exception:  # noqa: BLE001 -- muet-ok : le journal d'usage dit lui-meme ses pertes (PERTES)
            pass
        if not res:
            return f"\n\n[fiches de veille H: aucune (dense {out.get('dense')})]"
        return f"\n\n[fiches de veille (H:, savoir digere ; dense {out.get('dense')})]\n" + "\n\n".join(
            f"[{r['fiche']} p{r['part']}] ({'+'.join(r['canaux'])}) [chunk:{r['id']}]\n{r['extrait'][:300]}"
            for r in res)

    @staticmethod
    def _dumps_veille_e(topic: str) -> str:
        try:
            from nokido_agent.tools.forge_veille_index_e import chercher
            from nokido_agent.app.forge_prompt_guard import MARQUE_TIERS
            res = chercher(topic, limit=3, delai_s=float(os.environ.get("NOKIDO_RAG_VEILLE_E_DELAI", "2")))
        except Exception as e:  # noqa: BLE001 -- complement : ne casse jamais la recherche, mais le DIT
            return f"\n\n[veille hors base ILLISIBLE : {type(e).__name__}]"
        if isinstance(res, dict):
            return f"\n\n[veille hors base ILLISIBLE : {res.get('raison')}]"
        if not res:
            return ""
        return "\n\n[veille hors base (H:, 25/11) -- depots hors base, tools/forge_veille_index_e.py --cherche]\n" + "\n\n".join(
            f"[{r['depot']}] ({r['chemin']}) {r.get('url') or ''}\n{MARQUE_TIERS}\n{(r['extrait'] or '')[:300]}"
            for r in res)

    def _rag_bm25_search(self, topic: str, limit: int) -> str:
        """Recherche BM25 FTS5 sur rag_chunks_fts, scope tier chaud. Fallback."""
        import re as _re
        import sqlite3
        import time as _t_bm25

        _t0_bm25 = _t_bm25.time()

        _stop = {
            "quelle",
            "quel",
            "quels",
            "quelles",
            "est",
            "les",
            "des",
            "une",
            "uns",
            "dans",
            "pour",
            "par",
            "sur",
            "avec",
            "que",
            "qui",
            "quoi",
            "comment",
            "elle",
            "ils",
            "son",
            "sas",
            "ses",
            "aux",
            "leur",
            "etre",
            "fait",
            "the",
            "and",
            "what",
            "how",
            "are",
            "this",
            "that",
            "from",
            "with",
            "ont",
            "cette",
        }
        terms = [w for w in _re.findall(r"\w+", topic.lower()) if len(w) > 2 and w not in _stop]
        if not terms:
            return "Aucun resultat (requete sans terme significatif)."
        match = " OR ".join(f'"{w}"' for w in terms[:24])
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        # 03/12 nuit : le repli sans rang de 55d8eaac7 (posting orphelin rowid 12824319, rebuild au STOP) n'atteignait pas
        # l'outil `rag` du hub, reste en exception nommee -> « rag search error ... bm25=database disk image is malformed »
        # sur « request ». Owner 04/12 « corrige ». NR : tests/nr/test_rag_fts_repli_sans_rang_nr.py (cliquet).
        try:
            from nokido_agent.app.forge_rag_truth import executer_fts_classe as _fts_classe
        except ImportError:
            from forge_rag_truth import executer_fts_classe as _fts_classe
        rows = _fts_classe(
            conn,
            # DEUX index lexicaux coexistaient, et le corps n'en remplissait QU'UN.
            # Mesure 2026-08-23 : `rag_fts MATCH 'Nengo'` = 55 (dont 48 chunks d'un
            # article ingere le jour meme), `rag_chunks_fts MATCH 'Nengo'` = 2.
            # `rag_chunks_fts` est un index external-content (content='rag_chunks')
            # que rien ne synchronise ; les 26 modules qui ecrivent du lexical
            # alimentent tous `rag_fts`. La lecture interrogeait donc l'index que
            # PERSONNE ne nourrit : toute ingestion recente etait introuvable en
            # recherche syntaxique alors qu'elle etait correctement indexee, et le
            # symptome se lisait comme "le RAG ne contient rien sur ce sujet".
            # LE LEXICAL SERT D'ABORD CE QUE LE DENSE NE PEUT PAS VOIR (2026-08-23).
            # L'ancienne clause `AND c.embedding IS NOT NULL` excluait du lexical
            # exactement les chunks INVISIBLES a la recherche vectorielle — soit
            # 176 431 chunks, dont la tete de file est la plus fraiche : sur les
            # 4 000 non vectorises les plus recents, 3 970 sont du domaine `conv`,
            # le reste `knowledge_papers` / `episodic_memory` / `autonomous`.
            # La vectorisation a un cout, donc elle aura TOUJOURS du retard : le
            # corps se retrouvait aveugle a ce qui venait de lui arriver, par les
            # deux voies a la fois. Deux voies, comme une fibre rapide qui porte le
            # reflexe pendant que la voie lente interprete : le lexical DOIT couvrir
            # la fenetre que le dense n'a pas encore atteinte.
            # Le bonus compense une absence structurelle, pas une qualite : un chunk
            # non vectorise ne peut RIEN marquer par le canal dense, il partirait
            # donc perdant a fusion egale. Reglable, et neutralisable a 0.
            # UN RETRAIT DOIT S'APPLIQUER, PAS SEULEMENT SE DECLARER (2026-09-23).
            # Le raffinage a passe 655 216 chunks a `active=0` (retires, jamais
            # supprimes) ; ce repli, qui sert la majorite des recherches reelles, les
            # rendait quand meme. `COALESCE(...,1)` : un chunk ancien SANS valeur n'a
            # jamais ete retire (UNKNOWN != NO) — seul `active=0` explicite l'exclut.
            # NR : tests/nr/test_rag_lexical_exclut_inactifs_nr.py
            # LA FTS CLASSE SEULE, ON NE JOINT QUE LES N MEILLEURS (owner 5/11). La jointure lisait `rag_chunks` et son texte pour
            # CHAQUE ligne du MATCH avant de trier : avec des mots frequents, 75 Mo/s sur le NVMe sans fin, et l'expiration cote
            # client n'arrete rien. Limite assumee : le bonus et le filtre `active` ne jouent que dans cette fenetre.
            # `rowid` et non `chunk_id` dans le tri : lire chunk_id irait chercher la table de contenu pour chaque ligne du MATCH.
            # Mesure sur base factice de 60 000 lignes, mots frequents : 240,8 Mo lus avant, 9,2 Mo par chunk_id, 4,8 Mo par rowid.
            "SELECT c.id AS id, c.source AS source, c.domain AS domain, c.text AS text, "
            "t.score - (CASE WHEN c.embedding IS NULL THEN ? ELSE 0 END) AS rank "
            "FROM (SELECT rowid AS rid, bm25(rag_fts) AS score FROM rag_fts WHERE rag_fts MATCH ? "
            "ORDER BY score LIMIT ?) t JOIN rag_fts f ON f.rowid = t.rid JOIN rag_chunks c "
            "ON c.id = f.chunk_id "
            "WHERE COALESCE(c.active, 1) = 1 "
            "ORDER BY rank LIMIT ?",
            # x5 : marge pour fondre les textes identiques (19/11 : une page de docset rangee sous 69 a 95 symboles)
            # sans rendre moins de `limit` resultats distincts ; reste borne a la fenetre deja classee par la FTS.
            (float(os.environ.get("LAFORGE_LEXICAL_BONUS_NON_VECTORISE", "2.0")),
             match, max(200, int(limit) * 20), int(limit) * 5),
        )
        # 04/12 (revue du pair) : le repli sans rang est DIT au consommateur, pas seulement au journal.
        _classe_bm25 = getattr(rows, "classe", True)
        # TEXTES IDENTIQUES = UN resultat (owner 2026-11-19) : ce repli sert la majorite des recherches de l'outil `rag`,
        # le regroupement de RAGEngine.search ne l'atteignait pas. Le premier porteur reste, ses copies sont nommees.
        _copies: dict = {}
        try:
            from nokido_agent.app.forge_rag_qualify import regrouper_textes_identiques as _regrouper

            _gardes, _fondus = _regrouper([(i, r["rank"]) for i, r in enumerate(rows)],
                                          [{"text": r["text"], "source": r["source"]} for r in rows])
            _copies = {k: [rows[j]["source"] for j in js] for k, js in _fondus.items()}
            _copies = {n: _copies[i] for n, (i, _) in enumerate(_gardes) if i in _copies}
            rows = [rows[i] for i, _ in _gardes]
        except Exception as e:  # noqa: BLE001 - regrouper ne doit jamais casser une recherche
            logger.debug("[rag_bm25] regroupement ignore (%s)", type(e).__name__, exc_info=True)
        rows = rows[: int(limit)]
        try:
            _ids = [r["id"] for r in rows if r["id"]]
            if _ids:
                conn.execute(
                    "UPDATE rag_chunks SET access_count=COALESCE(access_count,0)+1 "
                    "WHERE id IN (%s)" % ",".join("?" * len(_ids)), _ids)
                conn.commit()
        except Exception as e:
            logger.debug("[rag_bm25] incrementation access_count impossible (%s) | consequence: statistiques d'acces des chunks non mises a jour", type(e).__name__, exc_info=True)
            pass  # signal d'usage best-effort : jamais casser la lecture
        conn.close()
        if not rows:
            return "Aucun resultat."
        # LA SOIF EPISTEMIQUE MOURAIT DE FAIM ICI (mesure 2026-08-20).
        # `_log_query` n'etait appele QUE depuis `_rag_dense_search`. Or ce chemin
        # BM25 est le FALLBACK, et il sert des que le dense echoue — c'est-a-dire
        # la majorite des recherches reelles. Consequence : `query_log` fige au
        # 2026-08-14 (118 lignes), et `forge_epistemic_daemon`, qui ne lit QUE
        # `query_log`, tournait avec `examinees: 0` — vivant mais sans matiere.
        # Un organe qui se nourrit d'une trace doit etre nourri par TOUS les
        # chemins qui produisent cette trace, pas seulement par le chemin noble.
        self._log_query(topic, {"mode": "bm25"}, [r["id"] for r in rows if r["id"]],
                        int((_t_bm25.time() - _t0_bm25) * 1000))
        # LoRA palier 2 (derogation owner 19/10) : le repli -- majorite des recherches reelles -- note aussi, et chaque
        # extrait porte [chunk:<id>] pour qu'un CLI externe puisse citer ; pied [rag_recherche:<rid>] si note.
        # import LOCAL : cette fonction s'execute aussi hors des globales du module (NR test_rag_lexical_exclut_inactifs)
        from nokido_agent.app.forge_mcp_registry import ToolRegistry as _TR
        _pied = _TR._noter_rag_citable(topic, [r["id"] for r in rows if r["id"]], None, "bm25")
        from nokido_agent.app.forge_prompt_guard import MARQUE_TIERS, est_source_fiable
        def _mention_copies(n: int) -> str:
            srcs = _copies.get(n) or []
            if not srcs:
                return ""
            return " (+%d copies : %s%s)" % (len(srcs), ", ".join(srcs[:5]), ", ..." if len(srcs) > 5 else "")

        _entete = "" if _classe_bm25 else (
            "[lexical NON CLASSE : classement bm25 illisible (index FTS5 a reconstruire au STOP) -- "
            "ordre arbitraire, aucun score de pertinence]\n\n")
        return _entete + "\n\n".join(
            f"[{r['source']}] ({r['domain']}, bm25={format(r['rank'], '.1f') if _classe_bm25 else 'NON_CLASSE'}) "
            f"[chunk:{r['id']}]{_mention_copies(n)}\n"
            f"{'' if est_source_fiable(r['source']) else MARQUE_TIERS + chr(10)}{(r['text'] or '')[:400]}"
            for n, r in enumerate(rows)
        ) + _pied

    @staticmethod
    def _noter_rag_citable(topic, ids, scores, mode) -> str:
        """Note la recherche (journal d'usage HORS base RAG) et rend le pied `[rag_recherche:<rid>]`, ou "" si coupe
        (NOKIDO_RAG_SIGNAL=0) ou non note. Ne leve jamais : noter() journalise lui-meme ses pertes."""
        if os.environ.get("NOKIDO_RAG_SIGNAL", "1") == "0" or not ids:
            return ""
        try:  # UN seul appel au journal d'usage, garde (invariant NR test_journal_usage_rag, accord owner 02/10)
            from nokido_agent.app.forge_rag_usage_signal import noter as _noter_usage

            rid = (_noter_usage(topic, list(ids), scores, source="handle_rag", mode=mode) or {}).get("id")
        except Exception:  # noqa: BLE001  # muet-ok : noter() journalise lui-meme ses pertes
            rid = None
        return "\n\n[rag_recherche:%s]" % rid if rid else ""

    @staticmethod
    def _rag_query_filter(topic: str) -> dict:
        """Self-Query leger (sans LLM) : detecte un langage mentionne dans la
        requete -> filtre ext. Tue l'homonymie cross-langage (validate() Deno
        vs PowerShell)."""
        t = " " + (topic or "").lower() + " "
        for kw, ext in (
            ("python", "py"),
            (".py", "py"),
            ("typescript", "ts"),
            (".ts", "ts"),
            ("deno", "ts"),
            ("javascript", "js"),
            (".js", "js"),
            ("rust", "rs"),
            ("powershell", "ps1"),
        ):
            if kw in t:
                return {"ext": ext}
        return {}

    @staticmethod
    def _strip_output_noise(text: str) -> str:
        """Compaction rtk-style AVANT cap : strip séquences ANSI + collapse
        lignes vides (3+ → 1) + dédup lignes consécutives identiques. N'enlève
        QUE du bruit répétitif (logs, progress bars) — zéro perte de signal,
        gros gain tokens sur stdout verbeux. JSON jamais passé ici (cf. appelant)."""
        import re as _re

        text = _re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", text)  # séquences ANSI
        text = _re.sub(r"[ \t]+(\r?\n)", r"\1", text)            # trailing whitespace
        out: list = []
        prev = None
        dup = 0
        blanks = 0
        for line in text.split("\n"):
            if line.strip() == "":
                blanks += 1
                if blanks <= 1:
                    out.append(line)
                continue
            blanks = 0
            if line == prev:
                dup += 1
                continue
            if dup:
                out.append(f"    … [{dup + 1}× la ligne ci-dessus]")
                dup = 0
            out.append(line)
            prev = line
        if dup:
            out.append(f"    … [{dup + 1}× la ligne ci-dessus]")
        return "\n".join(out)

    @staticmethod
    def _reorder_mid(items: list) -> list:
        """Lost-in-the-middle : meilleurs aux extremites du prompt, moins bons
        au centre (le LLM final attend moins le milieu d'un long contexte)."""
        head, tail = [], []
        for k, it in enumerate(items):
            (head if k % 2 == 0 else tail).append(it)
        return head + tail[::-1]

    def _sidecar_dense_actif(self) -> tuple:
        """Le sidecar vectoriel est-il configure ET vivant ? (2026-08-25)

        TROIS ETATS, JAMAIS DEUX : delegue / non configure / configure mais MUET.
        Confondre les deux derniers ferait passer une PANNE pour un CHOIX — et c'est
        exactement ainsi qu'on batit 4,7 Go de matrice en croyant l'avoir deleguee.

        Rend (bool, raison) : la raison est journalisee, parce qu'un mode de
        fonctionnement qu'on ne peut pas lire dans les logs se diagnostique a l'aveugle.
        """
        import json as _js
        import os as _os
        import urllib.request as _ur

        port = _os.environ.get("LAFORGE_VEC_SIDECAR_PORT")
        if not port:
            return False, "matrice locale (LAFORGE_VEC_SIDECAR_PORT absent)"
        try:
            with _ur.urlopen("http://127.0.0.1:%s/health" % port, timeout=2.0) as r:
                _d = _js.loads(r.read().decode("utf-8", "replace"))
        except Exception as _e:  # noqa: BLE001
            return False, ("sidecar :%s CONFIGURE MAIS INJOIGNABLE (%s) -> repli sur la "
                           "matrice locale, ce n'est pas le mode voulu"
                           % (port, type(_e).__name__))
        # `forge_faiss_sidecar.sidecar_alive` teste `.get("ok")`, or le sidecar Qdrant
        # rend `{"status": "ok"}` : ce client-la le declarerait mort a tort. On accepte
        # les deux formes plutot que de propager l'incompatibilite.
        if _d.get("ok") or _d.get("status") == "ok":
            return True, "delegue au sidecar :%s (collection %s)" % (
                port, _d.get("collection") or "?")
        return False, "sidecar :%s repond sans ok -> matrice locale" % port

    def _load_dense_cache(self) -> dict:
        """Charge les embeddings du tier chaud en RAM (cache, TTL 300s).

        DELEGATION (2026-08-25). Mesure tracemalloc : la ligne `np.empty` plus bas
        allouait 4 720 Mo — 1 152 197 vecteurs x 1024 float32 — dans le process du hub,
        alors que Qdrant en detenait deja 1 150 543 sur disque et que le hub portait
        `LAFORGE_VEC_SIDECAR_PORT=8098`. Le cutover etait DECLARE et pas EFFECTIF : le
        drapeau n'etait lu que par `forge_rag_engine`, qui n'est meme pas importe ici.
        Quand le sidecar repond, on ne demande donc plus la colonne `embedding` et on
        n'alloue plus de matrice. On garde `ids`, `exts`, `folders` : le rerank et
        l'affichage en dependent. La meta du cache est VIDE en delegation : ses 264 Mo
        portaient surtout le texte des 1,15 M chunks, relu a chaque recharge pour un
        rerank qui n'en consulte que 80 — `_meta_par_ids` le lit a la demande.
        """
        import sqlite3
        import struct as _st
        import json as _j
        import time as _t
        import numpy as _np

        _delegue, _pourquoi = self._sidecar_dense_actif()
        if (not _delegue and "INJOIGNABLE" in _pourquoi
                and not getattr(self, "_sidecar_attente_faite", False)):
            # ORDRE DES VAGUES (mesure 2026-08-25). Le hub est en vague 1, le sidecar
            # en vague 4 : il demarre +23 s APRES lui. Le prewarm dense tombait donc
            # systematiquement sur un sidecar muet et batissait les 4,7 Go, alors que
            # le drapeau demandait exactement l'inverse — la delegation ne pouvait
            # JAMAIS s'engager au boot, et le repli, pourtant correct, la rendait
            # invisible. Un drapeau pose par l'operateur exprime une INTENTION : une
            # indisponibilite de quelques secondes au demarrage ne doit pas la
            # retourner pour toute la session. On attend donc, borne, UNE SEULE FOIS
            # par process — les rafraichissements suivants ne repaient pas l'attente.
            # Pendant ce temps les recherches tombent en BM25, ce qui est deja le
            # comportement normal d'un cache en cours de warm.
            _budget = float(os.environ.get("LAFORGE_VEC_SIDECAR_WAIT_S", "90"))
            _fin = _t.time() + _budget
            logging.getLogger(__name__).info(
                "[rag:index] sidecar configure mais pas encore la — attente bornee "
                "%.0f s avant de batir la matrice locale", _budget)
            while _t.time() < _fin and not _delegue:
                _t.sleep(5.0)
                _delegue, _pourquoi = self._sidecar_dense_actif()
            self._sidecar_attente_faite = True
        # INCIDENT 04/12 : sidecar mort apres un RESTART du superviseur -> ce repli a BATI la matrice locale :
        # count(*) + SELECT complet de rag_chunks (balayage massif interdit) et 3,49 M x 4 Ko ~ 14 Go dans le hub
        # (RSS 16,9 Go, RAM machine 97 %). Un sidecar CONFIGURE exprime l'intention : son absence DEGRADE le dense
        # (repli BM25, dit ici), elle ne retourne jamais l'intention. Cache court : la delegation est retentee au
        # prochain rafraichissement. Derogation explicite : LAFORGE_VEC_MATRICE_LOCALE=1.
        # NR tests/nr/test_dense_jamais_de_matrice_locale_nr.py.
        if (not _delegue and os.environ.get("LAFORGE_VEC_SIDECAR_PORT")
                and os.environ.get("LAFORGE_VEC_MATRICE_LOCALE") != "1"):
            logging.getLogger(__name__).error(
                "[rag:index] sidecar dense configure (port %s) mais MUET (%s) : dense DEGRADE, repli BM25 ; "
                "AUCUNE matrice locale (balayage + ~14 Go), delegation retentee au prochain rafraichissement",
                os.environ.get("LAFORGE_VEC_SIDECAR_PORT"), _pourquoi)
            return {
                "ids": [],
                "mat": _np.zeros((0, 1024), dtype=_np.float32),
                "meta": {},
                "exts": None,
                "folders": _np.array([]),
                "ts": _t.time() - 240,  # TTL 300 s : relecture ~60 s plus tard
            }
        logging.getLogger(__name__).info("[rag:index] mode dense = %s", _pourquoi)
        if _delegue:
            _conn = sqlite3.connect(str(self.db_path), timeout=20)
            _ids, _meta, _exts, _folders = [], {}, [], []
            # Meme filtre `embedding IS NOT NULL` que le mode local : le jeu d'ids doit
            # rester celui que Qdrant indexe, sinon `idpos` ne remappe plus rien.
            # NI source, NI domain, NI text (owner 19/10 : disque 100 %, RAM > 80 %) :
            # ce SELECT relisait 1,15 M lignes de texte (46,5 Go) a CHAQUE recharge du
            # cache alors que la recherche n'en consulte que 80 — le texte n'est lu que
            # pour les candidats, par `_meta_par_ids`. `_meta` reste donc VIDE ici.
            # 24/10 : index COUVRANTS seulement (ext/folder virtuels = balayage 45 Go). Cf. forge_rag_sql.
            try:
                from nokido_agent.app.forge_rag_sql import ids_avec_embedding as _ids_emb
            except ImportError:
                from forge_rag_sql import ids_avec_embedding as _ids_emb
            _ids = _ids_emb(_conn)
            _exts = None  # lu a la demande pour les candidats (ext_par_ids)
            _conn.close()
            logging.getLogger(__name__).info(
                "[rag:index] %d chunks indexables, AUCUNE matrice en RAM (dense servi "
                "par le sidecar)", len(_ids))
            return {
                "ids": _ids,
                # Matrice VIDE = sentinelle deja comprise par `_rag_dense_search`, qui
                # bascule alors sur le sidecar. On ne cree pas un second drapeau la ou
                # la forme porte deja l'information.
                "mat": _np.zeros((0, 1024), dtype=_np.float32),
                "meta": _meta,
                "exts": None,
                "folders": _np.array(_folders),
                "ts": _t.time(),
            }

        conn = sqlite3.connect(str(self.db_path), timeout=20)
        # PIC MESURE 2026-08-20 : 15,50 Go de pic pour 5,91 Go de plateau, sur une
        # machine de 23,67 Go — soit 65 % prise par un seul process, ce qui declenche
        # une `evict_detresse` a CHAQUE redemarrage. Cause : `np.vstack(vecs)` alloue
        # la matrice ENTIERE pendant que la liste `vecs` existe encore -> la memoire
        # est DOUBLEE a l'instant du pic. Le commentaire ci-dessous se felicite
        # d'avoir tue les tuples Python (14 Go -> 4 Go), mais le doublement du vstack
        # avait survecu. On pre-alloue donc la matrice et on la remplit EN PLACE :
        # le pic retombe au niveau du plateau. `count` d'abord (index partiel, rapide).
        try:
            _n_att = conn.execute(
                "SELECT count(*) FROM rag_chunks WHERE embedding IS NOT NULL"
            ).fetchone()[0]
        except Exception:  # noqa: BLE001 - si le compte echoue on repart en mode liste
            _n_att = 0
        _mat_pre = None
        if _n_att:
            try:
                _mat_pre = _np.empty((_n_att, 1024), dtype=_np.float32)
            except Exception as _e_ram:  # noqa: BLE001
                # REPLI BORNE, PLUS JAMAIS `vstack` (2026-08-20). L'ancien repli
                # reconstruisait la liste complete puis la concatenait : il
                # REPRODUISAIT exactement le pic de 15,5 Go qu'on venait de
                # supprimer, et precisement dans le seul cas ou il se declenche --
                # celui ou la RAM manque deja. Un repli qui ramene le defaut n'est
                # pas un repli. On bascule sur un memmap DISQUE : le pic devient
                # nul, au prix d'I/O.
                import os as _os_mm

                _chemin_mm = str(self.db_path) + ".dense.%d.mmap" % _os_mm.getpid()
                try:
                    _mat_pre = _np.memmap(_chemin_mm, dtype=_np.float32,
                                          mode="w+", shape=(_n_att, 1024))
                    logger.warning(
                        "[rag:index] pre-allocation RAM %d x 1024 impossible (%s) : "
                        "bascule sur memmap disque %s", _n_att,
                        type(_e_ram).__name__, _chemin_mm)
                except Exception as _e_mm:  # noqa: BLE001
                    # Ni RAM ni disque. Refabriquer le pic tuerait le process ;
                    # rendre un index vide EN SILENCE serait un faux-vert. Le log
                    # est le contrat : la recherche dense est degradee, on le dit.
                    logger.error(
                        "[rag:index] ni RAM (%s) ni memmap (%s) pour %d x 1024 : "
                        "index dense VIDE ce cycle -- recherche dense DEGRADEE, "
                        "le lexical reste seul", type(_e_ram).__name__,
                        type(_e_mm).__name__, _n_att)
                    _mat_pre = None
        _k_pre = 0
        _ignores = 0
        ids, meta, exts, folders = [], {}, [], []
        for cid, src, dom, txt, ext, folder, emb in conn.execute(
            "SELECT id, source, domain, text, ext, folder, embedding FROM rag_chunks WHERE embedding IS NOT NULL"
        ):
            # RAM (2026-07-07, hub a 13.9GB) : ex-unpack en TUPLES de floats
            # Python = pic ~14GB sur 544k vecteurs (28B/float, heap jamais
            # rendu a l'OS). np.frombuffer = zero-copy 4KB/vecteur -> ~4GB.
            v = None
            if isinstance(emb, bytes) and len(emb) == 4096:
                v = _np.frombuffer(emb, dtype=_np.float32)
            elif isinstance(emb, (bytes, str)):
                try:
                    jv = _j.loads(emb)
                    if isinstance(jv, list) and len(jv) == 1024:
                        v = _np.asarray(jv, dtype=_np.float32)
                except Exception as e:
                    logger.debug("[rag_cache] decodage vecteur json impossible (%s) | consequence: chunk omis du cache matriciel dense", type(e).__name__, exc_info=True)
                    pass
            if v is None or not cid:
                continue
            # Remplissage EN PLACE : la copie va directement dans la matrice
            # finale, `v` est relachee au tour suivant. Plus de place (table
            # agrandie pendant la lecture) ou aucune matrice : on COMPTE et on
            # passe -- on ne bascule pas sur une liste qui rejouerait le pic.
            # Le test precede `ids.append` pour que `ids` et les lignes de la
            # matrice restent alignes : un decalage ici rendrait des voisins
            # attribues au mauvais chunk, ce qui est pire qu'un vecteur manquant.
            if _mat_pre is None or _k_pre >= _n_att:
                _ignores += 1
                continue
            _mat_pre[_k_pre] = v
            _k_pre += 1
            ids.append(cid)
            # RAM (2026-07-07, 93% post-prewarm) : les consommateurs ne lisent
            # que text[:512] (rerank) / [:400] (sortie) -> stocker 512 chars
            # au lieu du texte complet = plusieurs GB rendus, zero perte.
            meta[cid] = {"source": src, "domain": dom, "text": (txt or "")[:512]}
            exts.append(ext or "")
            folders.append(folder or "")
        conn.close()
        if _ignores:
            logger.warning(
                "[rag:index] %d vecteur(s) hors index ce cycle (matrice "
                "indisponible, ou table agrandie pendant la lecture) -- compte "
                "DIT, jamais taise", _ignores)
        # Tronque si la table a maigri entre le compte et la lecture (concurrence).
        mat = (_mat_pre[:_k_pre] if _mat_pre is not None
               else _np.zeros((0, 1024), dtype=_np.float32))
        nrm = _np.linalg.norm(mat, axis=1, keepdims=True)
        nrm[nrm == 0] = 1.0
        mat /= nrm
        return {
            "ids": ids,
            "mat": mat,
            "meta": meta,
            "exts": _np.array(exts),
            "folders": _np.array(folders),
            "ts": _t.time(),
        }

    def _meta_par_ids(self, ids) -> dict:
        """{id: {source, domain, text[:512]}} des SEULS ids demandes, lus par cle (dense delegue, 19/10).

        Remplace la meta du corpus entier que `_load_dense_cache` relisait a chaque recharge (1,15 M
        lignes, 46,5 Go, 7 fois le 19/10). Id absent de la base = absent du resultat ; base illisible
        = {} et warning, jamais d'exception vers la recherche (qui ecarte alors ses candidats)."""
        import sqlite3

        voulus = [i for i in dict.fromkeys(ids or []) if i]
        out: dict = {}
        if not voulus:
            return out
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=20)
            try:
                for k in range(0, len(voulus), 500):
                    lot = voulus[k:k + 500]
                    for cid, src, dom, txt in conn.execute(
                            "SELECT id, source, domain, text FROM rag_chunks WHERE id IN (%s)"
                            % ",".join("?" * len(lot)), lot):
                        out[cid] = {"source": src, "domain": dom, "text": (txt or "")[:512]}
            finally:
                conn.close()
        except sqlite3.Error as e:
            logging.getLogger(__name__).warning(
                "[rag] meta a la demande ILLISIBLE (%s) : %d id(s) sans meta", type(e).__name__, len(voulus))
            return {}
        return out

    def _dense_refresh_bg(self) -> None:
        """Pre-warm/refresh du cache dense en thread daemon, race-garde.

        Cold-wedge RCA 2026-07-07 : _load_dense_cache decode ~691k
        embeddings (GIL-bound) -> jamais inline. Lock non-bloquant = un
        seul loader ; les searches pendant le warm servent le stale ou
        tombent en BM25. Ne touche PAS _save_embeddings (piege wipe).
        """
        import threading as _th

        lk = getattr(self, "_dense_lock", None)
        if lk is None:
            lk = self._dense_lock = _th.Lock()
        if not lk.acquire(blocking=False):
            return  # warm deja en cours

        def _work():
            try:
                # SATIETE (avis AGY 2026-07-30) : ne pas batir ~2,2 Go de matrice
                # dense quand le corps manque de place. Le seuil vient du corps
                # lui-meme (_SUPERVISOR_SLEEP_RAM_THRESHOLD : le point ou il endort
                # des services), pas d'un chiffre choisi ici. Fail-open : mesure
                # indisponible -> on construit, car un cache absent degrade en BM25
                # alors qu'un frein aveugle bloquerait le RAG sans raison.
                try:
                    import psutil as _ps

                    from nokido_agent.app.forge_resource_manager import (
                        _SUPERVISOR_SLEEP_RAM_THRESHOLD as _SEUIL,
                    )

                    _vm = _ps.virtual_memory()
                    _libre = _vm.available / (1024 ** 3)
                    if _vm.percent >= _SEUIL or _libre < 3.5:
                        # EXCEPTION MESUREE (2026-08-25). Ce frein suppose qu'un warm
                        # COUTE de la memoire — vrai pour la matrice de 4,7 Go, FAUX en
                        # mode delegue ou le warm ne charge que ~0,3 Go de metadonnees
                        # et FAIT TOMBER la matrice existante. Sans cette exception, le
                        # garde interdisait precisement la bascule qui rend la RAM :
                        # sous pression le corps restait sur le mode cher, et plus il
                        # manquait de place, moins il pouvait s'en sortir. Un frein qui
                        # empeche la guerison protege le symptome.
                        _peut_deleguer, _r = self._sidecar_dense_actif()
                        if not _peut_deleguer:
                            logging.getLogger(__name__).warning(
                                "[rag] warm dense REFUSE (satiete) : RAM %.1f%% >= "
                                "%.1f%% ou libre %.2f Go < 3.5 — recherche en BM25, "
                                "reconstruction au prochain cycle",
                                _vm.percent, _SEUIL, _libre,
                            )
                            return
                        logging.getLogger(__name__).warning(
                            "[rag] satiete atteinte (RAM %.1f%%, libre %.2f Go) mais "
                            "warm AUTORISE : %s — ce cycle LIBERE la matrice au lieu "
                            "de la batir", _vm.percent, _libre, _r)
                except Exception as _e:
                    logging.getLogger(__name__).debug(
                        "[rag] satiete non mesurable (%s) — on construit",
                        type(_e).__name__,
                    )
                c = self._load_dense_cache()
                # Jamais ecraser un cache sain par un load vide (DB en vrac).
                if c.get("ids") or getattr(self, "_dense_cache", None) is None:
                    self._dense_cache = c
                    self._declarer_cache_reclamable()
                logging.getLogger(__name__).info(
                    "[rag] dense cache warm OK: %d vecteurs", len(c.get("ids") or [])
                )
            except Exception as e:
                logging.getLogger(__name__).warning("[rag] dense warm failed: %s", e)
            finally:
                lk.release()

        _th.Thread(target=_work, name="rag-dense-prewarm", daemon=True).start()

    def _declarer_cache_reclamable(self) -> None:
        """Declare la matrice dense comme RAM RECLAMABLE (mesure 2026-07-30).

        ~2.3 Go de float32 dont Qdrant detient la copie sur disque : le plus gros
        bloc reclamable du corps, et il n'existait aucun levier pour le rendre. A
        86-90 % de RAM l'echelle rendait `noop` en manquant 1.07 Go, tous les gros
        porteurs etant legitimement proteges (piliers du RAG, porteurs d'etat).

        Un cache se rend, un organe ne s'ampute pas : la perte est un cout de
        RECONSTRUCTION, pas de capacite. `_rag_dense_search` leve alors
        « dense cache warming » et `handle_rag` bascule sur BM25 le temps du warm.
        """
        try:
            from nokido_agent.app.forge_resource_manager import register_reclaimer
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning(
                "[rag] cache dense NON declare reclamable (%s) — le corps reste "
                "sans levier RAM", type(e).__name__)
            return

        def _rendre_cache_dense() -> float:
            cache = getattr(self, "_dense_cache", None)
            if not cache:
                return 0.0
            try:
                go = float(getattr(cache.get("mat"), "nbytes", 0)) / (1024 ** 3)
            except Exception:  # noqa: BLE001
                go = 0.0
            # Un search en cours garde SA reference locale : le GC ne libere
            # qu'apres son retour, aucune requete n'est cassee en vol.
            self._dense_cache = None
            if go <= 0.0:
                # MODE DELEGUE (2026-08-25) : il n'y a plus de matrice a rendre, Qdrant
                # la tient. Ce recuperateur n'est donc plus le gros levier du corps — et
                # il vaut mieux qu'il le DISE en rendant 0,00 que d'annoncer un gain
                # imaginaire : un regulateur qui croit disposer de 4,7 Go recuperables
                # attend un soulagement qui ne viendra pas, et n'essaie rien d'autre.
                logging.getLogger(__name__).warning(
                    "[rag] cache dense rendu, mais AUCUNE matrice en RAM (dense "
                    "delegue au sidecar) : seules les metadonnees sont liberees, non "
                    "mesurees ici. Ce levier ne rend plus de RAM significative.")
                return 0.0
            logging.getLogger(__name__).warning(
                "[rag] cache dense RENDU sous pression RAM (~%.2f Go) — recherche "
                "en BM25 jusqu'au prochain warm", go)
            return go

        register_reclaimer("rag_dense_cache", _rendre_cache_dense)

    def _rag_dense_search(self, topic: str, limit: int, multi: bool = False) -> str:
        """Recherche hybride : dense (bge-m3 :8099, cosine) + BM25 FTS5 code-tune
        (k1=1.2 b=0.5), union des candidats, rerank cross-encoder (:8100),
        Self-Query pre-filtre langage, context-reorder. Cache embeddings TTL 300s.
        """
        import json as _j
        import re as _re
        import sqlite3 as _sq
        import time as _t
        import urllib.request as _u
        import numpy as _np

        _t0 = _t.time()
        _stop = {
            "quelle",
            "quel",
            "quels",
            "est",
            "les",
            "des",
            "une",
            "dans",
            "pour",
            "par",
            "sur",
            "avec",
            "que",
            "qui",
            "quoi",
            "comment",
            "the",
            "and",
            "what",
            "how",
            "are",
            "this",
            "from",
            "with",
        }
        # Cold-wedge RCA 2026-07-07 : le load ~691k embeddings (GIL-bound,
        # minutes) ne tourne plus JAMAIS inline sur un search. Pas de cache
        # -> refresh background + raise (handle_rag bascule BM25). Cache
        # stale -> stale-while-revalidate (sert le stale, refresh en fond).
        cache = getattr(self, "_dense_cache", None)
        _ttl = float(os.environ.get("LAFORGE_DENSE_CACHE_TTL", "1800"))
        if not cache:
            self._dense_refresh_bg()
            raise RuntimeError("dense cache warming -> fallback BM25")
        if _t.time() - cache["ts"] > _ttl:
            self._dense_refresh_bg()
        ids, mat, meta = cache["ids"], cache["mat"], cache["meta"]
        if not ids:
            raise RuntimeError("cache dense vide")
        idpos = cache.get("idpos")
        if idpos is None:
            idpos = {c: i for i, c in enumerate(ids)}
            cache["idpos"] = idpos
        # Multi-Query : si demande, reformule la requete en variantes (LLM).
        queries = self._rag_multi_query(topic) if multi else [topic]
        # 19/10 (voie longue, derogation owner) : requetes BORNEES par le routeur, meme embedder :8099 (espace Qdrant).
        from nokido_agent.app.forge_embed_router import _llama8099_call
        _vecs = _llama8099_call(list(queries), timeout=20)
        if not _vecs:
            raise RuntimeError("embedder :8099 indisponible ou requete refusee")
        qm = _np.asarray(_vecs, dtype=_np.float32)
        qm /= _np.linalg.norm(qm, axis=1, keepdims=True) + 1e-9
        flt = self._rag_query_filter(topic)
        mode = "hybride"
        _exts = cache.get("exts")
        if getattr(mat, "shape", (0,))[0] == 0:
            # DENSE DELEGUE (2026-08-25). Aucune matrice en RAM : Qdrant tient les
            # 1,15 M vecteurs et rend directement les voisins. On remappe par `idpos`
            # pour rester sur les indices positionnels que tout l'aval attend — un
            # decalage ici attribuerait des voisins au mauvais chunk.
            import os as _os

            _port = int(_os.environ.get("LAFORGE_VEC_SIDECAR_PORT") or 8098)
            try:
                from nokido_agent.tools.forge_faiss_sidecar import (
                    classer_echec_dense as _sc_cause, search_remote as _sc_search)
            except Exception as _e:  # noqa: BLE001
                self._dense_refresh_bg()
                raise RuntimeError(
                    "dense delegue mais client sidecar introuvable (%s) -> BM25"
                    % type(_e).__name__)
            _scores, _erreurs, _causes = {}, 0, {}
            for _qv in qm:
                try:
                    # `.tolist()` OBLIGATOIRE : le client serialise en JSON et
                    # `np.float32` n'est pas serialisable — l'oubli se manifesterait
                    # comme une panne du sidecar, pas comme un bug de type.
                    # timeout 6 s et non 1,5 : le banc du 06/07 mesurait p50 61 ms sur
                    # cette collection, mais la queue est plus longue, et un timeout
                    # se lirait ici comme « aucun voisin » alors que le moteur va bien.
                    for _cid, _sc in _sc_search(_qv.tolist(), 50, port=_port, timeout=6.0):
                        _i = idpos.get(_cid)
                        if _i is not None:
                            _scores[_i] = max(_scores.get(_i, -2.0), float(_sc))
                except Exception as _e_sc:  # noqa: BLE001
                    _erreurs += 1
                    _c = _sc_cause(_e_sc)
                    _causes[_c] = _causes.get(_c, 0) + 1
            if _erreurs and not _scores:
                # Erreurs ET aucun resultat : rendre un dense vide le ferait passer
                # pour « rien de pertinent ». On le DIT et on tombe en BM25.
                self._dense_refresh_bg()
                # 04/12 : la CAUSE est dite (un timeout amont se lisait « injoignable »). NR :
                # tests/nr/test_dense_timeout_et_cause_nr.py.
                raise RuntimeError(
                    "sidecar dense en echec sur %d requete(s) (%s) -> repli BM25"
                    % (_erreurs, ", ".join("%s x%d" % kv for kv in sorted(_causes.items()))))
            if _erreurs:
                logging.getLogger(__name__).warning(
                    "[rag] dense delegue : %d reformulation(s) sur %d en echec cote "
                    "sidecar — resultats PARTIELS, dits plutot que tus",
                    _erreurs, len(qm))
            _ordre = sorted(_scores, key=lambda i: -_scores[i])
            if flt.get("ext"):
                if _exts is not None:
                    _filtres = [i for i in _ordre if _exts[i] == flt["ext"]]
                else:
                    try:
                        from nokido_agent.app.forge_rag_sql import ext_par_ids as _ext_ids
                    except ImportError:
                        from forge_rag_sql import ext_par_ids as _ext_ids
                    _cx_e = _sq.connect(str(self.db_path), timeout=8)
                    try:
                        _em = _ext_ids(_cx_e, [ids[i] for i in _ordre])
                    finally:
                        _cx_e.close()
                    _filtres = [i for i in _ordre if _em.get(ids[i]) == flt["ext"]]
                if len(_filtres) >= max(limit, 12):
                    _ordre = _filtres
                    mode = f"hybride.ext={flt['ext']}"
            dense_cand = _ordre[:50]
            mode += ".qdrant"
        else:
            sims = (mat @ qm.T).max(axis=1)  # score = meilleure reformulation
            if flt.get("ext"):
                fmask = _exts == flt["ext"]
                if int(fmask.sum()) >= max(limit, 12):
                    sims = _np.where(fmask, sims, -2.0)
                    mode = f"hybride.ext={flt['ext']}"
            dense_cand = [int(i) for i in _np.argsort(-sims)[:50]]
        # BM25 FTS5 code-tune -> candidats lexicaux
        bm_cand = []
        try:
            terms = [w for w in _re.findall(r"\w+", topic.lower()) if len(w) > 2 and w not in _stop]
            if terms:
                mq = " OR ".join(f'"{w}"' for w in terms[:24])
                cx = _sq.connect(str(self.db_path), timeout=8)
                # 4/11 (owner, saturation E/S de C) : l'ancienne jointure + `c.embedding IS NOT NULL` lisait le vecteur
                # de CHAQUE correspondance (~35 Mo par recherche) ; filtre redondant avec `in idpos` ci-dessous.
                from nokido_agent.app.forge_rag_sql import candidats_bm25 as _cand_bm25
                try:
                    rows = _cand_bm25(cx, mq, 50)
                finally:
                    cx.close()
                bm_cand = [idpos[r] for r in rows if r in idpos]
        except Exception as e:
            logger.debug("[rag_dense] recuperation candidats bm25 impossible (%s) | consequence: recherche hybride degradee en recherche purement dense", type(e).__name__, exc_info=True)
            pass
        # union dense + BM25 (le reranker tranche), plafonne a 80
        seen, cand = set(), []
        for i in dense_cand + bm_cand:
            if i not in seen:
                seen.add(i)
                cand.append(i)
        # DENSE DELEGUE (19/10) : la meta du cache est vide -- source, domaine et texte des SEULS
        # candidats (<= 100) lus par cle. Un candidat sans meta (chunk disparu entre deux lectures)
        # est ECARTE et compte au journal, jamais affiche vide.
        _manquants = [ids[i] for i in cand if ids[i] not in meta]
        if _manquants:
            meta = dict(meta)
            meta.update(self._meta_par_ids(_manquants))
            _avant = len(cand)
            cand = [i for i in cand if ids[i] in meta]
            if len(cand) < _avant:
                logging.getLogger(__name__).warning(
                    "[rag] %d candidat(s) sans meta ecarte(s) sur %d", _avant - len(cand), _avant)
        # TRACE BRUTE hors du canal de connaissance. `session:auto_*` indexe les
        # tool_calls VERBATIM, requete comprise : la recherche retrouvait en tete
        # l'appel d'outil ou la question figurait mot pour mot — le RAG rendait son
        # propre echo. Sa pertinence lexicale est maximale par construction, donc
        # aucun prior d'autorite ne la renverse ; il faut l'ecarter des candidats.
        # Filtre AVANT le rerank : autant ne pas payer le cross-encoder pour ca.
        cand = [i for i in cand if not str(meta[ids[i]].get("source") or "").startswith("session:auto_")]
        cand = cand[:80]
        try:
            docs = [(meta[ids[i]]["text"] or "")[:512] for i in cand]
            # DECLARANT MANQUANT DE `rerank.wanted` (mesure 2026-08-25).
            # `forge_signal_coupling` rendait ce signal DECOY_LECTEUR_PASSIF avec ZERO
            # emetteur : la regulation lisait une intention que personne ne posait, donc
            # la lire ne changeait RIEN. Un emetteur existait pourtant — dans
            # `forge_rag_engine`, qui n'est PAS importe dans le hub. Bon code, mauvais
            # module : le meme defaut que le cutover Qdrant du matin.
            # Et on le pose A L'USAGE, pas a la panne. L'emetteur d'origine ne le posait
            # qu'une fois :8100 injoignable — un signal de DETRESSE a posteriori. Ici
            # c'est une declaration de DEPENDANCE : « ce reranker me sert MAINTENANT »,
            # ce qui est la seule forme sur laquelle une regulation peut decider avant
            # de couper.
            try:
                from nokido_agent.app.forge_embed_router import declare_wanted as _dw

                _dw("rerank.wanted", motif="rerank cross-encoder en usage par le RAG")
            except Exception as _ie:  # noqa: BLE001
                logging.getLogger(__name__).debug(
                    "[rag] intention rerank.wanted NON posee (%s) — le reranker reste "
                    "evincable pendant qu'on s'en sert", type(_ie).__name__)
            rb = _j.dumps({"model": "x", "query": topic, "documents": docs}).encode()
            rq = _u.Request(
                "http://127.0.0.1:8100/v1/rerank", data=rb, headers={"Content-Type": "application/json"}, method="POST"
            )
            with _u.urlopen(rq, timeout=20) as r:
                res = _j.loads(r.read()).get("results", [])
            if res and len(res) == len(cand):
                # AUTORITE DE LA SOURCE. Le cross-encoder ne repond qu'a « est-ce
                # pertinent ? », jamais a « qui parle ? » : 504k chunks de docsets
                # tiers contre 99 de doctrine souveraine, il n'a aucun moyen de
                # savoir lesquels font foi sur Nokido. Ponderation DELIBEREMENT
                # moderee (x1.0 doctrine, x0.78 docset) : elle departage a
                # pertinence comparable, elle n'ecrase pas un tiers tres pertinent.
                try:
                    from nokido_agent.app.forge_rag_qualify import trust_weight as _tw
                except Exception:  # noqa: BLE001 - jamais degrader la recherche
                    def _tw(_s):
                        return 0.5

                def _autorite(x):
                    src = meta[ids[cand[x["index"]]]].get("source") or ""
                    return x.get("relevance_score", 0.0) * (0.6 + 0.4 * _tw(src))

                res = sorted(res, key=lambda x: -_autorite(x))
                cand = [cand[x["index"]] for x in res]
                mode += "+rerank+autorite"
        except Exception as e:
            logger.debug("[rag_dense] reranking cross-encoder impossible (%s) | consequence: ordre des resultats base sur le score de similarite initial sans reranking", type(e).__name__, exc_info=True)
            pass
        final = cand[:limit]
        out = []
        for i in final:
            m = meta[ids[i]]
            out.append(f"[{m['source']}] ({m['domain']}, {mode}) [chunk:{ids[i]}]\n{(m['text'] or '')[:400]}")
        out = self._reorder_mid(out)
        self._log_query(topic, flt, [ids[i] for i in final], int((_t.time() - _t0) * 1000))
        # journal d'usage HORS base RAG (LoRA, 2026-10-02) ; palier 2 (19/10) : [chunk:] + pied [rag_recherche:],
        # interrupteur NOKIDO_RAG_SIGNAL dans _noter_rag_citable ; ne bloque jamais
        from nokido_agent.app.forge_mcp_registry import ToolRegistry as _TR
        _pied = _TR._noter_rag_citable(
            topic, [ids[i] for i in final],
            [x.get("relevance_score") for x in res[:len(final)]] if "+rerank" in mode else None, mode)
        return ("\n\n".join(out) + _pied) if out else "Aucun resultat."

    def _log_query(self, topic: str, flt: dict, retrieved: list = None, latency_ms: int = 0) -> None:
        """Journalise la requete RAG (schema riche : query, filtres, ids
        retournes, latence) -> fondation du predictif (Self-Query appris, cache
        predictif, calibration RRF). Best-effort, ne casse jamais la recherche.
        """
        try:
            import json as _j
            import sqlite3 as _sq

            cx = _sq.connect(str(self.db_path), timeout=5)
            cx.execute(
                "CREATE TABLE IF NOT EXISTS query_log ("
                "id INTEGER PRIMARY KEY, query_text TEXT NOT NULL, "
                "filters_json TEXT, retrieved_chunks_ids TEXT, "
                "selected_chunk_id INTEGER, latency_ms INTEGER, "
                "timestamp TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%f','now')))"
            )
            cx.execute("CREATE INDEX IF NOT EXISTS idx_query_log_ts ON query_log(timestamp)")
            cx.execute("CREATE INDEX IF NOT EXISTS idx_query_log_query ON query_log(query_text)")
            cx.execute(
                "INSERT INTO query_log (query_text, filters_json, "
                "retrieved_chunks_ids, latency_ms) VALUES (?, ?, ?, ?)",
                ((topic or "")[:500], _j.dumps(flt or {}), _j.dumps(retrieved or []), int(latency_ms)),
            )
            # T1 ADAPT (memory_decay AGY 2026-07-05) : signal d'usage — un chunk LU
            # vieillit moins vite (forge_auto_compact purge access_count<3).
            if retrieved:
                cx.execute(
                    "UPDATE rag_chunks SET access_count=COALESCE(access_count,0)+1 "
                    "WHERE id IN (%s)" % ",".join("?" * len(retrieved)),
                    [str(c) for c in retrieved],
                )
            cx.commit()
            cx.close()
        except Exception as e:  # noqa: BLE001
            import logging as _lg

            # BOMBE TROUVEE 2026-08-20 (pyflakes) : `_log_query` est une METHODE,
            # la nommer en global levait un NameError — et ce NameError naissait
            # DANS le `except`, donc rien ne le rattrapait : il remontait a
            # l'appelant. Un compteur de pertes qui transforme une perte benigne
            # en exception propagee. Compteur porte par la CLASSE (un setattr sur
            # une methode liee echouerait, lui aussi silencieusement au pire).
            _n = getattr(type(self), "_log_query_pertes", 0) + 1
            type(self)._log_query_pertes = _n
            if _n == 1 or _n % 200 == 0:
                _lg.getLogger("Nokido.Registry").warning(
                    "[query_log] journalisation de requete PERDUE (%s: %s) — %d au "
                    "total | consequence: les statistiques d'usage sous-estiment le "
                    "trafic reel", type(e).__name__, str(e)[:80], _n)

    def _rag_multi_query(self, topic: str) -> list:
        """Multi-Query : reformule la requete en variantes via LLM (:8091).
        Retourne [topic, ...variantes]. Best-effort -> [topic] si echec.
        """
        try:
            import json as _j
            import urllib.request as _u

            prompt = (
                "Reformule cette requete de recherche technique en 3 "
                "variantes courtes et distinctes, une par ligne, sans "
                "numerotation ni preambule. Requete : " + topic
            )
            body = _j.dumps(
                {"messages": [{"role": "user", "content": prompt}], "max_tokens": 120, "temperature": 0.4}
            ).encode()
            rq = _u.Request(
                "http://127.0.0.1:8091/v1/chat/completions",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with _u.urlopen(rq, timeout=25) as r:
                txt = _j.loads(r.read())["choices"][0]["message"]["content"]
            variants = [ln.strip(" -*0123456789.").strip() for ln in txt.splitlines() if len(ln.strip()) > 8]
            return [topic] + variants[:3]
        except Exception:
            return [topic]

    async def handle_md(self, args: dict, agent: str, ring: int) -> str:
        """forge.md / md (read-only Phase 1) : lecture & interaction markdown via
        forge_md_router (route/extract/lazy/index, BAML) + outline/read BAML-free.
        AUCUNE écriture (edit = Phase 2 avec gardes anti-injection, cf
        roadmap_console_exec). read/outline path-confinés ROOT + .md uniquement."""
        import json as _j
        action = args.get("action", "route")
        root = self.root
        try:
            import sys as _s
            _app = str(root / "app")
            if _app not in _s.path:
                _s.path.insert(0, _app)
            from nokido_agent.app import forge_md_router as _mdr
        except Exception as e:  # noqa: BLE001
            return f"md: forge_md_router indispo: {e}"

        def _confine(rel: str):
            try:
                p = (root / rel).resolve()
            except Exception:  # noqa: BLE001
                return None
            r = root.resolve()
            if r != p and r not in p.parents:
                return None
            if p.suffix.lower() != ".md":
                return None
            return p

        try:
            if action == "route":
                q = args.get("query", "")
                return _j.dumps(_mdr.route_query(q, root), ensure_ascii=False, indent=2) if q else "md route: 'query' requis"
            if action == "lazy":
                q = args.get("query", "")
                return _j.dumps(_mdr.lazy_load(q, root), ensure_ascii=False, indent=2) if q else "md lazy: 'query' requis"
            if action == "index":
                return _j.dumps(_mdr.build_index(root), ensure_ascii=False, indent=2)[:8000]
            if action in ("extract", "adr"):
                p = _confine(args.get("path", ""))
                if not p or not p.exists():
                    return f"md extract: path .md invalide/hors-ROOT: {args.get('path', '')}"
                return _j.dumps(_mdr.extract_adr(str(p), root), ensure_ascii=False, indent=2)
            if action == "outline":
                p = _confine(args.get("path", ""))
                if not p or not p.exists():
                    return f"md outline: path .md invalide/hors-ROOT: {args.get('path', '')}"
                txt = p.read_text("utf-8", "replace")
                heads = [ln.rstrip() for ln in txt.splitlines() if ln.lstrip().startswith("#")]
                fm = ""
                if txt.startswith("---"):
                    _end = txt.find("\n---", 3)
                    if _end > 0:
                        fm = txt[3:_end].strip()
                return _j.dumps({"path": args.get("path", ""), "frontmatter": fm[:1000],
                                 "headings": heads[:200], "lines": txt.count("\n") + 1},
                                ensure_ascii=False, indent=2)
            if action == "read":
                p = _confine(args.get("path", ""))
                if not p or not p.exists():
                    return f"md read: path .md invalide/hors-ROOT: {args.get('path', '')}"
                return p.read_text("utf-8", "replace")[:12000]
            return f"md: action inconnue '{action}' (route|lazy|index|extract|outline|read). edit=Phase 2."
        except Exception as e:  # noqa: BLE001
            return f"md {action}: erreur: {e}"

    def _exec_console(self, cmd: str, timeout: int, agent: str, ring: int) -> dict:
        """sandbox=console (Phase 1b) : exécute une commande dans la session
        console user (user) via forge_sandbox_exec.console_exec. Gated ring-0 +
        ConsolePolicy default-deny + audit JSONL. Cf. roadmap_console_exec v4.
        Durcissement (ledger signé, park out-of-band, TPM) = Phase 1 full / 2."""
        import shlex
        import time as _tm
        import json as _cj
        import hashlib as _ch
        t0 = _tm.monotonic()

        def _el():
            return round((_tm.monotonic() - t0) * 1000)

        if int(ring) != 0:
            return {"ok": False, "stdout": "", "stderr": "SECURITY: sandbox=console requiert ring=0",
                    "elapsed_ms": _el(), "sandbox": "console"}
        try:
            argv = shlex.split(cmd, posix=True)
        except ValueError as e:
            return {"ok": False, "stdout": "", "stderr": f"console: parse error: {e}",
                    "elapsed_ms": _el(), "sandbox": "console"}
        try:
            from nokido_agent.app.forge_sandbox_exec import ConsolePolicy, console_exec
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "stdout": "", "stderr": f"console: module indispo: {e}",
                    "elapsed_ms": _el(), "sandbox": "console"}
        decision, reason = ConsolePolicy.decide(argv)
        try:  # audit JSONL (Phase 1b non signé ; ledger Ed25519 SYSTEM-only = Ph1 full)
            rec = {"ts": _tm.time(), "agent": agent, "ring": ring,
                   "exe": (argv[0] if argv else ""),
                   "args_sha256": _ch.sha256((" ".join(argv[1:])).encode()).hexdigest()[:16],
                   "decision": decision, "reason": reason}
            ap = self.root / "sandbox" / "console_exec_audit.jsonl"
            ap.parent.mkdir(parents=True, exist_ok=True)
            with open(ap, "a", encoding="utf-8") as f:
                f.write(_cj.dumps(rec, ensure_ascii=False) + "\n")
        except Exception as e:  # noqa: BLE001
            logger.debug("[console_exec] ecriture audit console_exec_audit.jsonl impossible (%s) | consequence: execution console non consignee dans le journal d'audit", type(e).__name__, exc_info=True)
            pass
        if decision != "ALLOW":
            return {"ok": False, "stdout": "", "stderr": f"[console:{decision}] {reason}",
                    "elapsed_ms": _el(), "sandbox": "console", "decision": decision}
        try:
            r = console_exec(argv, timeout=min(int(timeout), 120))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "stdout": "", "stderr": f"console_exec: {e}",
                    "elapsed_ms": _el(), "sandbox": "console"}
        return {"ok": bool(r.get("ok")), "stdout": r.get("stdout", ""),
                "stderr": "" if r.get("ok") else f"rc={r.get('rc')} timed_out={r.get('timed_out')}",
                "elapsed_ms": _el(), "sandbox": "console", "rc": r.get("rc")}

    def _exec_sandboxed(self, cmd: str, sandbox: str, container: str, timeout: int, agent: str, ring: int) -> dict:
        """Execute cmd in the requested sandbox, return {ok, stdout, stderr, elapsed_ms}.

        sandbox=local    — PowerShell (win) / bash (linux), existing forge_secret_guard
        sandbox=ps_clm   — PowerShell Constrained Language Mode via forge_ps_sandbox
        sandbox=docker   — docker exec <container> sh -c "<cmd>"
        sandbox=windows  — Windows Sandbox (Hyper-V): writes .wsb, waits for output file
        """
        import sys, time as _t
        from nokido_agent.app.forge_utils import safe_shell_run

        t0 = _t.monotonic()

        def _elapsed():
            return round((_t.monotonic() - t0) * 1000)

        # ── Sanitize (all sandboxes) ───────────────────────────────────────
        try:
            from nokido_agent.app.forge_secret_guard import sanitize_shell_command

            violation = sanitize_shell_command(cmd, agent, ring)
            if violation:
                return {"ok": False, "stdout": "", "stderr": violation, "elapsed_ms": _elapsed()}
        except ImportError as e:
            logger.debug("[secret_guard] import sanitize_shell_command impossible (%s) | consequence: commande shell executee sans sanitisation des secrets", type(e).__name__, exc_info=True)
            pass

        # ── Route by sandbox type ─────────────────────────────────────────
        # Garde en PROFONDEUR : meme si un appelant contourne la validation
        # d'entree, une valeur inconnue ne doit pas glisser jusqu'a la branche
        # finale (`pwsh` in-process). Les deux gardes disent la meme chose ;
        # c'est voulu -- une frontiere de privilege ne tient pas sur un seul
        # point de controle.
        _refus_sbx = self._sandbox_valide(sandbox)
        if _refus_sbx:
            return {"ok": False, "stdout": "", "stderr": _refus_sbx,
                    "elapsed_ms": _elapsed(), "sandbox": "refuse"}

        if sandbox == "console":
            return self._exec_console(cmd, timeout, agent, ring)

        if sandbox == "ps_clm":
            # ATTESTATION DEV EXIGEE — chantier M0.1, 2026-09-12.
            #
            # Mesure : ce chemin ecrit le code FOURNI PAR LE CLIENT dans
            # `.run_tmp/ps_nokido_*.ps1` (`f.write(code)`, ligne 5 du script)
            # puis l'execute sous `NT AUTHORITY\Systeme`. Ce n'est pas « un
            # shell un peu plus puissant » : c'est un TRANSFERT DE CODE du
            # domaine client vers un executeur privilegie.
            #
            # Asymetrie qui l'a rendu visible : `console`, qui ne donne que la
            # session UTILISATEUR, est garde ring-0 default-deny ; `ps_clm`, qui
            # donne SYSTEM, ne l'etait par rien. Le garde etait inverse par
            # rapport au privilege.
            #
            # Le mecanisme d'attestation EXISTE DEJA et n'est pas duplique ici :
            # `forge_dev_mode` porte un token signe `sandbox/.dev_mode_token`,
            # bail 30 min (TTL_S=1800), verifie par SIGNATURE (CapabilityToken).
            #
            # ⚠️ CORRECTION DU 2026-09-13 — une version anterieure de ce
            # commentaire, ecrite le 2026-09-12, affirmait que l'attestation
            # etait « INARMABLE PAR LE CLIENT » et « une autorite exterieure ».
            # C'ETAIT FAUX, et mesure a l'appui : le secret de signature
            # (MCP_DEV_SECRET, IntegrityManager.from_env) est SERVI PAR LE
            # COFFRE au compte sandbox lui-meme (get_secret rend 64 car., stable
            # sur deux appels donc non ephemere), et le dossier du token est
            # inscriptible par ce compte. Un client peut donc FRAPPER un
            # CapabilityToken ring DEV valide sans l'owner. L'ACL SYSTEM+Admin
            # de `_restrict_acl` ne protege que la CONFIDENTIALITE d'un token
            # cree par arm() ; elle n'empeche pas de MINTER, puisque la
            # verification est par signature et que la cle est lisible.
            # Ce chemin reste garde par : (1) le PLANCHER DE RING ci-dessus
            # (ring <= 1), independant de l'attestation ; (2) le refus quand
            # l'attestation est absente (mesure runtime : ps_clm sans token ->
            # refus). Ce qui n'est PAS garanti, c'est l'exclusivite OWNER de
            # l'armement. Suivi : PS_CLM_DEV_BOUND dans forge_trust_domains,
            # correctif = ACL-split du coffre (action OWNER), non code.
            #
            # Aucun usage runtime n'est casse : mesure du meme jour, `ps_clm`
            # n'a AUCUN appelant fonctionnel dans le depot (les occurrences sont
            # des patches declarant l'enum, un rang d'isolation, un commentaire
            # et des tests). Seuls des clients interactifs l'employaient.
            #
            # FAIL-CLOSED : une attestation ILLISIBLE refuse. Un garde
            # indisponible ne doit jamais valoir une autorisation.
            # Fige par tests/nr/test_ps_clm_exige_attestation_dev_nr.py
            #
            # PLANCHER DE RING — ajoute le 2026-09-12, second volet du meme
            # chantier. L'attestation ci-dessous est un interrupteur GLOBAL :
            # elle dit QUE le transfert de code est permis, jamais A QUI. Une
            # fois armee par l'owner pour un motif legitime, tout appelant
            # capable d'atteindre ce handler obtenait SYSTEM — et `run` est
            # plafonne a 2 par la table RBAC, donc ring 2 (TRUSTED) suffisait.
            # L'autorite OBTENUE n'etait liee par rien a l'autorite du
            # DEMANDEUR. C'est l'asymetrie decrite plus haut, dans sa seconde
            # moitie : elle restait ouverte apres la pose de l'attestation.
            #
            # Plancher a 1 (DEV), pas 0 : l'attestation s'appelle « DEV » et le
            # canal documente de lecture du profil owner est `ps_clm` depuis un
            # client de ring 1. Un plancher a 0 le couperait meme owner-arme.
            # La comparaison avec `console` (ring 0) reste un ARBITRAGE OWNER,
            # pas une evidence : les deux n'exposent pas la meme chose.
            #
            # ORDRE VOULU : le plancher passe AVANT l'attestation. C'est le
            # controle le moins cher, et c'est ce qui rend la borne verifiable
            # sans armer quoi que ce soit — un test qui devrait armer
            # l'attestation pour verifier le ring executerait du code SYSTEM
            # pour prouver une limite.
            # Fige par tests/test_ps_clm_plancher_de_ring.py
            _PLANCHER_PS_CLM = 1
            try:
                _ring_eff = int(ring)
            except (TypeError, ValueError):
                # « ring non transmis » existe sur d'autres chemins de ce
                # module : un ring illisible vaut le MOINS privilegie, jamais
                # le plus.
                _ring_eff = 4
            if _ring_eff > _PLANCHER_PS_CLM:
                return {
                    "ok": False,
                    "stdout": "",
                    "stderr": (
                        "SECURITY: sandbox=ps_clm exige ring <= %d (ring %r "
                        "presente) — l'attestation DEV dit QUE le transfert de "
                        "code vers un executeur SYSTEM est permis, jamais A QUI."
                        % (_PLANCHER_PS_CLM, ring)
                    ),
                    "elapsed_ms": _elapsed(),
                }
            try:
                from nokido_agent.tools.forge_dev_mode import is_armed as _dev_arme

                _arme, _detail_dev = _dev_arme()
            except Exception as _e_dev:  # noqa: BLE001
                _arme = False
                _detail_dev = "attestation illisible (%s)" % type(_e_dev).__name__
            if not _arme:
                return {
                    "ok": False,
                    "stdout": "",
                    "stderr": (
                        "SECURITY: sandbox=ps_clm exige l'attestation DEV "
                        "(forge_dev_mode) — transfert de code vers un executeur "
                        "SYSTEM refuse. Etat: %s" % (_detail_dev,)
                    ),
                    "elapsed_ms": _elapsed(),
                }
            try:
                from nokido_agent.app.forge_ps_sandbox import PowerShellSandbox

                sb = PowerShellSandbox(mode="CLM", timeout=timeout)
                r = sb.run(cmd)
                return {
                    "ok": r.ok,
                    "stdout": r.stdout or "",
                    "stderr": r.stderr or "",
                    "elapsed_ms": _elapsed(),
                    "sandbox": "ps_clm",
                }
            except Exception as e:
                return {"ok": False, "stdout": "", "stderr": str(e), "elapsed_ms": _elapsed()}

        if sandbox == "docker":
            ct = container or "laforge-searxng"
            res = safe_shell_run(
                ["docker", "exec", ct, "sh", "-c", cmd],
                cwd=str(self.root),
                timeout=timeout,
            )
            return {
                "ok": res.get("code", 1) == 0,
                "stdout": res["stdout"],
                "stderr": res["stderr"],
                "elapsed_ms": _elapsed(),
                "sandbox": "docker",
            }

        if sandbox == "windows":
            return self._exec_windows_sandbox(cmd, timeout)

        if sandbox == "wasm":
            # cmd = path/to/module.wasm [func] [arg1 arg2...]  OR  wasm_url|wasm_b64
            # PARSING ROBUSTE (fix 2026-07-28) : un split() naif cassait sur les
            # ESPACES du chemin — Nokido vit dans "Script python IA", donc parts[0]
            # devenait "C:\\...\\Script" et l'open() rendait « Acces refuse ». On
            # capture le chemin ENTIER jusqu'a .wasm (ou l'URL http), puis func+args.
            import re as _re_wasm

            _c = cmd.strip()
            _m = _re_wasm.match(r"^\s*(https?://\S+|.+?\.wasm)\s*(.*)$", _c, _re_wasm.I)
            if _m:
                wasm_file = _m.group(1).strip().strip('"')
                _rest = _m.group(2).split()
            else:
                wasm_file, _rest = _c, []
            # Defaut "_start" : la fonction d'une COMMANDE WASI. "run" n'est le nom
            # d'aucune convention -- ce defaut faisait echouer TOUT module passe sans
            # fonction, sur les trois backends a la fois, donc l'echec ressemblait a une
            # chaine morte. Mesure 2026-09-06 : _selftest_add.wasm KO sans nom de
            # fonction, "7" des qu'on ecrit "add 3 4". Un module wasm32-wasip1 (le cas
            # SWE-bench) n'expose QUE _start : sans ce defaut il etait inatteignable.
            func_name = _rest[0] if _rest else "_start"
            wasm_args = [int(x) for x in _rest[1:] if x.lstrip("-").isdigit()]
            try:
                from nokido_agent.app.forge_wasm_cervelet import run_wasm_deno, run_wasm

                # Priorité 1 : Deno natif (µs, sandbox strict)
                if wasm_file.startswith("http"):
                    r = run_wasm_deno(wasm_url=wasm_file, func=func_name, args=wasm_args or None, timeout=timeout)
                elif wasm_file.endswith(".wasm"):
                    import base64 as _b64

                    b64 = _b64.b64encode(open(wasm_file, "rb").read()).decode()
                    r = run_wasm_deno(wasm_b64=b64, func=func_name, args=wasm_args or None, timeout=timeout)
                    if not r.get("ok"):
                        # Fallback : wasmtime natif puis pont WasmEdge (run_wasm).
                        # Le motif du PREMIER essai est CONSERVE : trois backends qui
                        # echouent sans dire lequel a refuse rendent le diagnostic
                        # impossible -- c'est ce qui a fait lire "chaine wasm morte"
                        # la ou seul le nom de fonction etait faux (2026-09-06).
                        _deno_err = str(r.get("error") or "").strip() or "echec sans motif"
                        r = run_wasm(wasm_file, func=func_name, args=wasm_args or None)
                        if not r.get("ok"):
                            r = dict(r)
                            r["error"] = f"{str(r.get('error') or 'sans motif')} | deno: {_deno_err}"
                else:
                    r = {"ok": False, "error": f"wasm: chemin .wasm ou URL requis (got: {wasm_file[:60]})"}
                return {
                    "ok": r.get("ok", False),
                    "stdout": str(r.get("return_value", r.get("result", ""))),
                    "stderr": r.get("error", ""),
                    "elapsed_ms": r.get("duration_ms", _elapsed()),
                    "sandbox": "wasm",
                }
            except Exception as e:
                return {"ok": False, "stdout": "", "stderr": str(e), "elapsed_ms": _elapsed(), "sandbox": "wasm"}

        if sandbox == "gvisor":
            # Tier2 : isolation kernel (gVisor, network deny) pour code untrusted.
            # Delegue a la politique TRUST->TIER (forge_exec_tier.run_sandboxed) ->
            # bridge gvisor_run. Fail-closed si gVisor indispo (untrusted ne tourne pas).
            try:
                from nokido_agent.tools.forge_exec_tier import run_sandboxed as _rsb

                r = _rsb(cmd, kind="sh", trust="untrusted", network="none", timeout=timeout)
                return {
                    "ok": bool(r.get("ok")),
                    "stdout": str(r.get("stdout", r.get("result", ""))),
                    "stderr": str(r.get("stderr", r.get("error", ""))),
                    "elapsed_ms": _elapsed(),
                    "sandbox": "gvisor",
                    "tier": r.get("tier"),
                }
            except Exception as _e_gv:
                return {"ok": False, "stdout": "", "stderr": str(_e_gv), "elapsed_ms": _elapsed(), "sandbox": "gvisor"}

        # ── local (default) ───────────────────────────────────────────────
        shell_cmd = (
            ["pwsh", "-NonInteractive", "-Command", cmd] if sys.platform == "win32" else ["/bin/bash", "-c", cmd]
        )
        res = safe_shell_run(shell_cmd, cwd=str(self.root), timeout=timeout)
        return {
            "ok": res.get("code", 1) == 0,
            "stdout": res["stdout"],
            "stderr": res["stderr"],
            "elapsed_ms": _elapsed(),
            "sandbox": "local",
        }

    def _exec_windows_sandbox(self, cmd: str, timeout: int = 60) -> dict:
        """Run cmd inside Windows Sandbox (Hyper-V lightweight VM).

        Flow: write cmd.bat + read_output.bat to shared temp folder →
        generate .wsb XML with MappedFolder → launch WindowsSandbox.exe →
        poll for output.txt → return content.
        Windows Sandbox must be enabled (Containers-DisposableClientVM).
        Boot ~3-8s; total overhead ~10-15s per call.
        """
        import subprocess, tempfile, time as _t, os
        from pathlib import Path as _P

        _t0_wsb = _t.monotonic()
        tmp = _P(tempfile.mkdtemp(prefix="lf_wsb_"))
        cmd_bat = tmp / "run.bat"
        out_file = tmp / "output.txt"

        # Write the command — capture stdout+stderr to shared output.txt
        cmd_bat.write_text(
            f"@echo off\r\n({cmd}) > C:\\output.txt 2>&1\r\n",
            encoding="utf-8",
        )

        wsb_xml = f"""<Configuration>
  <MappedFolders>
    <MappedFolder>
      <HostFolder>{tmp}</HostFolder>
      <SandboxFolder>C:\\shared</SandboxFolder>
      <ReadOnly>false</ReadOnly>
    </MappedFolder>
  </MappedFolders>
  <LogonCommand>
    <Command>cmd /c C:\\shared\\run.bat &amp;&amp; copy C:\\output.txt C:\\shared\\output.txt</Command>
  </LogonCommand>
  <AudioInput>Disable</AudioInput>
  <VideoInput>Disable</VideoInput>
  <Networking>Disable</Networking>
</Configuration>"""
        wsb_path = tmp / "nokido.wsb"
        wsb_path.write_text(wsb_xml, encoding="utf-8")

        try:
            proc = subprocess.Popen(
                ["C:\\Windows\\System32\\WindowsSandbox.exe", str(wsb_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            deadline = _t.monotonic() + timeout
            while _t.monotonic() < deadline:
                if out_file.exists():
                    result = out_file.read_text(encoding="utf-8", errors="replace").strip()
                    proc.terminate()
                    return {
                        "ok": True,
                        "stdout": result,
                        "stderr": "",
                        "elapsed_ms": round((_t.monotonic() - _t0_wsb) * 1000),
                        "sandbox": "windows",
                    }
                _t.sleep(0.5)
            proc.terminate()
            return {
                "ok": False,
                "stdout": "",
                "stderr": f"Windows Sandbox timeout {timeout}s",
                "elapsed_ms": timeout * 1000,
                "sandbox": "windows",
            }
        except FileNotFoundError:
            return {
                "ok": False,
                "stdout": "",
                "stderr": "WindowsSandbox.exe introuvable — activer Containers-DisposableClientVM",
                "elapsed_ms": 0,
                "sandbox": "windows",
            }
        finally:
            try:
                import shutil

                shutil.rmtree(tmp, ignore_errors=True)
            except Exception as _e_wsb:  # noqa: BLE001
                logging.getLogger(__name__).warning("bac windows : nettoyage lf_wsb_ en echec (%s)",
                                                    type(_e_wsb).__name__)
            if tmp.exists():  # 24/11 (choix owner « dire seulement ») : ~50 restes avales en silence
                logging.getLogger(__name__).warning("bac windows : dossier lf_wsb_ non retire (tenu par la VM ?) : %s",
                                                    tmp)

    async def handle_ps_run(self, args: dict, agent: str, ring: int) -> str:
        """
        Exécution PowerShell sandboxée 3 niveaux.
        Niveau 1: Pre-Flight liste noire (toujours actif)
        Niveau 2: Constrained Language Mode (actif si mode=CLM)
        ring=0 requis (CLAUDE/GEMINI uniquement).
        args: {code, mode=CLM|preflight|JEA, timeout=15}
        """
        code = args.get("code", "").strip()
        mode = args.get("mode", "CLM").upper()
        timeout = int(args.get("timeout", 15))
        if not code:
            return "ps_run: code vide"
        if ring > 0:
            return "SECURITY: ps_run necessite ring=0"
        try:
            from nokido_agent.app.forge_ps_sandbox import PowerShellSandbox

            sb = PowerShellSandbox(mode=mode, timeout=timeout)
            result = sb.run(code)
            sb.audit_log(code, result)
            if result.blocked_by:
                return f"[SANDBOX BLOCKED] {result.stderr}"
            if result.ok:
                return result.stdout or "(pas de sortie)"
            return f"[PS ERROR] {result.stderr[:300]}"
        except Exception as e:
            return f"ps_run error: {e}"

    async def handle_ps_agent(self, args: dict, agent: str, ring: int) -> str:
        """
        Génère ET exécute un micro-agent PowerShell avec déport cognitif.
        Méthodes : edge (M1 Ollama), rag (M2 local), goal (M3 intent), diagnostic
        args: {type=edge|rag|goal|diagnostic, intent, context, service, port...}
        """
        agent_type = args.get("type", "diagnostic")
        mode = args.get("mode", "CLM")
        timeout = int(args.get("timeout", 30))
        if ring > 0:
            return "SECURITY: ps_agent necessite ring=0"
        try:
            from nokido_agent.app.forge_ps_agent import build_agent_for_mcp

            script = build_agent_for_mcp(agent_type, args)
            from nokido_agent.app.forge_ps_sandbox import PowerShellSandbox

            sb = PowerShellSandbox(mode=mode, timeout=timeout)
            result = sb.run(script)
            sb.audit_log(f"ps_agent:{agent_type}", result)
            if result.blocked_by:
                return f"[AGENT BLOCKED] {result.stderr}"
            return result.stdout or "(agent: pas de sortie)"
        except Exception as e:
            return f"ps_agent error: {e}"

    async def handle_route_dt(self, args: dict, agent: str, ring: int) -> str:
        """Handler pour le routeur intelligent Decision Tree (job_160f1c98)."""
        prompt = args.get("prompt", "").strip()
        if not prompt:
            return "ERR: parametre 'prompt' requis"
        task_type = args.get("task_type", "")

        import sys

        sys.path.insert(0, str(self.root))
        try:
            from nokido_agent.app.forge_llm_router_dt import route_with_dt

            provider, confidence, source = route_with_dt(task_type, prompt)
            return json.dumps(
                {"provider": provider, "confidence": confidence, "source": source}, ensure_ascii=False, indent=2
            )
        except Exception as e:
            return f"ERR handle_route_dt: {type(e).__name__}: {e}"

    async def handle_route_task(self, args: dict, agent: str, ring: int) -> str:
        if args.get("mode") == "dt":
            # 31/10 : route_dt fusionne. Le ring de route_dt (2) vaut ICI : route_task est ouvert au ring 3, sans
            # ce garde le mode dt elevait le privilege d'un appelant ring 3.
            besoin = self._TOOL_MIN_RING.get("route_dt", 2)
            if ring > besoin:
                return json.dumps({"error": "route_task mode=dt reserve au ring <= %d (ring %d)" % (besoin, ring)})
            p = args.get("payload") or {}
            return await self.handle_route_dt({"prompt": p.get("prompt", p.get("task", "")),
                                               "task_type": args.get("task_type")}, agent, ring)
        task_type = args.get("task_type", "code")
        payload = args.get("payload", {})
        prompt = payload.get("prompt", payload.get("task", ""))
        token = args.get("_token", "")
        entity_id = f"agt_{agent.lower()}" if agent != "HUB" else "wrk_laforge"

        # ETAPE 0 : SSoT - "point sur <domain>" -> reponse STRUCTUREE uniforme cross-CLI
        # (0 LLM si SSoT structure). Court-circuite avant tout routage : la source unique
        # prime sur la re-derivation. None si la requete ne cible aucun domaine SSoT.
        try:
            from nokido_agent.app.forge_ssot import point as _ssot_point

            _sp = _ssot_point(prompt)
            if _sp is not None:
                return json.dumps(
                    {"status": "ssot", "domain": _sp["domain"], "kind": _sp.get("kind"),
                     "source": _sp.get("source"), "answer": _sp["answer"]},
                    ensure_ascii=False,
                )
        except Exception as _se:
            logger.debug(f"[ssot] skip: {_se}")

        # ETAPE 1 : Intent-Based Routing � bypass LLM si intention connue
        try:
            from app.services.intent_router import get_intent_router

            _ir = get_intent_router()
            decision = await _ir.route(prompt, task_type=task_type, entity_id=entity_id, token=token)
            if decision["action"] == "bypass" and decision.get("plan"):
                logger.info(
                    f"[intent-router] BYPASS LLM task={decision['source_task']} conf={decision['confidence']:.2f}"
                )
                return json.dumps(
                    {
                        "status": "bypassed",
                        "plan": decision["plan"],
                        "confidence": decision["confidence"],
                        "source_task": decision["source_task"],
                    }
                )
            if decision["action"] == "suggest" and decision.get("plan"):
                payload["_intent_hint"] = decision.get("context_hint", "")
                payload["_suggested_plan"] = decision["plan"]
            elif decision.get("context_hint"):
                payload["_intent_hint"] = decision["context_hint"]
        except Exception as _ie:
            logger.debug(f"[intent-router] skip: {_ie}")

        # ETAPE 2 : Routing cognitif classique
        try:
            from nokido_agent.app.forge_cognitive_router import _estimate_complexity, _select_model

            complexity = _estimate_complexity(prompt)
            model = _select_model(complexity, ring)
            payload["_cognitive"] = {"complexity": complexity, "model": model}
        except Exception as e:
            logger.debug("[cognitive_router] estimation complexite ou selection modele impossible (%s) | consequence: payload route sans metadata cognitive", type(e).__name__, exc_info=True)
            pass

        # ETAPE 3 : RBAC filter tools avant envoi LLM
        try:
            from nokido_agent.app.forge_rbac import get_rbac

            if "tools" in payload:
                payload = get_rbac().filter_tools_payload(payload, entity_id, token=token)
        except Exception as e:  # noqa: BLE001
            import logging as _lg

            _lg.getLogger("Nokido.Registry").warning(
                "[rbac] filtrage des outils NON applique (%s: %s) | consequence: le "
                "payload part COMPLET, l'agent voit des outils que son role devrait "
                "masquer — fail-OPEN sur le controle d'acces",
                type(e).__name__, str(e)[:100])

        # FIX wedge (2026-06-18) : route() est DÉJÀ une coroutine async bornée (timeouts
        # internes wait_for 45s/provider + cascade jamais-hang). L'ancien
        # `run_in_executor(None, lambda: asyncio.run(route(...)))` = anti-pattern triple :
        # (P0) pas de timeout EXTERNE, (P1) asyncio.run -> nouvelle event-loop par appel,
        # (P1) ThreadPoolExecutor DÉFAUT partagé -> famine de threads sous charge,
        # (P2) get_event_loop() déprécié. = LE wedge observé. On await DIRECTEMENT
        # (non bloquant, loop principale) borné par un timeout total < cap hub.
        # B90-1 lot 2 etape 2 (16/12, derogation owner) : route() deplacee dans forge_llm_router (98453857f).
        from nokido_agent.app.forge_llm_router import route_taches as route

        _route_timeout = int(payload.get("timeout_total", 100))
        try:
            res = await asyncio.wait_for(route(task_type, payload), timeout=_route_timeout)
        except asyncio.TimeoutError:
            return json.dumps(
                {"status": "error", "error": f"route_task timeout total ({_route_timeout}s)"},
                ensure_ascii=False,
            )
        return str(res)

    async def handle_docker_action(self, args: dict, agent: str, ring: int) -> str:
        """docker_action : actions Docker GOUVERNEES via le broker souverain
        forge_docker_agent. Le pipe docker (npipe docker_engine) n'est accessible
        qu'a un membre du groupe docker-users -> on execute en spawn_as_trusted
        (LaForgeTrusted, a ajouter au groupe). DockerPolicy valide 2x : ici
        (fail-closed avant le spawn) + dans le process trusted. argv passe en
        base64 (anti-quoting shell). Cf. l'agent docker / forge_docker_agent."""
        import base64 as _b64
        import json as _j

        argv = args.get("argv")
        if isinstance(argv, str):
            try:
                argv = _j.loads(argv) if argv.strip().startswith("[") else argv.split()
            except Exception:  # noqa: BLE001
                argv = argv.split()
        if not isinstance(argv, list) or not argv:
            return _j.dumps({"ok": False, "error": 'argv (list) requis, ex: ["ps","-a"]'})
        argv = [str(x) for x in argv]
        # Action de CONTROLE "up"/"ensure" : demander le launch Docker au keeper
        # souverain (pose docker.wanted) -- pas une commande docker. Permet a un agent
        # de lancer Docker normalement (le keeper LocalSystem fait le launch WTS).
        if argv[0].lower() in ("up", "ensure", "daemon", "ensure_daemon", "start_daemon"):
            try:
                from nokido_agent.app.forge_sandbox_exec import spawn_as_trusted
                from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON

                _script = str(self.root / "app" / "forge_docker_agent.py")
                _r = await asyncio.to_thread(lambda: spawn_as_trusted(f'"{LAFORGE_PYTHON}" "{_script}" --ensure-daemon', timeout=30, classe="CRITIQUE"))
                return (_r.get("stdout") or "").strip() or _j.dumps(
                    {"ok": False, "error": "ensure: no output", "stderr": (_r.get("stderr") or "")[:300]})
            except Exception as e:  # noqa: BLE001
                return _j.dumps({"ok": False, "error": f"ensure_daemon: {e}"})
        try:
            from nokido_agent.app.forge_docker_agent import decide as _decide
        except Exception as e:  # noqa: BLE001
            return _j.dumps({"ok": False, "error": f"forge_docker_agent indispo: {e}"})
        decision, reason = _decide(argv)
        if decision != "ALLOW":
            return _j.dumps({"ok": False, "decision": decision, "reason": reason, "argv": argv})
        try:
            from nokido_agent.app.forge_sandbox_exec import spawn_as_trusted
            from nokido_agent.app.forge_python_bin import LAFORGE_PYTHON
        except Exception as e:  # noqa: BLE001
            return _j.dumps({"ok": False, "error": f"import exec: {e}"})
        timeout = int(args.get("timeout", 120))
        b64 = _b64.b64encode(_j.dumps(argv).encode()).decode()
        script = str(self.root / "app" / "forge_docker_agent.py")
        cmd = f'"{LAFORGE_PYTHON}" "{script}" --argv-b64 {b64} --timeout {timeout}'
        try:
            r = await asyncio.to_thread(lambda: spawn_as_trusted(cmd, timeout=timeout + 15))
        except Exception as e:  # noqa: BLE001
            return _j.dumps({"ok": False, "error": f"spawn trusted: {e}"})
        out = (r.get("stdout") or "").strip()
        if not out:
            return _j.dumps({"ok": False, "error": "broker: pas de sortie",
                             "stderr": (r.get("stderr") or "")[:400]})
        return out

    async def handle_research_agent(self, args: dict, agent: str, ring: int) -> str:
        from nokido_agent.app.forge_research_agent import research_agent

        # Fix 3 RCA wedge : SearXNG+ollama sync x rounds -> JAMAIS sur l'event-loop.
        return str(
            await asyncio.to_thread(
                research_agent,
                args["objective"],
                args.get("max_rounds", 2),
                args.get("max_urls", 5),
                args.get("domain", "research"),
                args.get("provider", "auto"),
            )
        )

    async def handle_crawl(self, args: dict, agent: str, ring: int) -> str:
        """Crawl une URL -> markdown épuré + firewallé (injection indirecte).
        Seuil auto-RAG : page volumineuse -> indexée en local (NPU BGE-M3,
        0 token cloud) + pointer, au lieu de saturer le contexte du LLM."""
        from nokido_agent.app.forge_crawl_tool import crawl_url

        url = args.get("url", "")
        if not url:
            return "ERR: url requise"
        timeout = int(args.get("timeout", 15))
        # deporte hors event-loop : I/O reseau bloquante (RCA hub mort 2026-08-15)
        # Ponctuel : ne reveille pas Docker (4/11 -- un crawl rate allumait Docker ~30 min pour rien)
        md = await asyncio.to_thread(crawl_url, url, timeout, reveiller_docker=False)
        # ~10k chars ≈ 2500 tokens : au-delà, on indexe au lieu de dumper.
        if md and not md.startswith("ERR") and len(md) > 10000:
            try:
                from nokido_agent.app.forge_web_fetch import fetch_and_ingest

                res = await asyncio.to_thread(fetch_and_ingest, url)
                if res.get("ok"):
                    return (
                        f"[Page volumineuse ({len(md)} chars) indexée en RAG local "
                        f"(domain={res.get('domain')}, {res.get('chunks')} chunks, 0 token cloud). "
                        f"Interroge-la via l'outil `rag`/`query` au lieu de tout charger.]"
                    )
            except Exception as _e:
                self.logger.debug(f"auto-RAG ingest failed: {_e}") if hasattr(self, "logger") else None
        return md

    async def handle_secret(self, args: dict, agent: str, ring: int) -> str:
        """Phase 1.4 — Acces secret WCM/env securise.

        Whitelist : seules les cles non-sensibles (TOKEN/KEY/SECRET) ou explicitement
        autorisees passent. Audit log automatique. Deblocage : attestation
        dev-mode ('tools/forge_dev_mode.py arm', console ADMIN -- action NUE,
        sans tirets).
        """
        action = args.get("action", "")
        key = args.get("key", "").strip()

        # Whitelist explicite (extensible) — patterns NON sensibles
        WHITELIST_KEYS = {
            "FORGE_HUB_URL",
            "FORGE_HUB_PORT",
            "GEMINI_POLL_MODE",
            "GEMINI_POLL_INTERVAL_S",
            "GEMINI_MODEL",
            "OLLAMA_MODEL",
            "OLLAMA_HOST",
            "SEARXNG_URL",
            "LAFORGE_ENV",
            "LAFORGE_VERSION",
            "INSTANCE_NAME",
            "BASE_URL",
        }
        # Patterns toujours sensibles (deny-list dure)
        DENY_PATTERNS = ["TOKEN", "KEY", "SECRET", "PASSWORD", "PASS", "CREDENTIAL", "PRIVATE"]

        if action == "list_keys":
            from nokido_agent.app.forge_secret_guard import log_breach_attempt as _lba

            _lba("secret_list_keys", agent, ring, None, blocked=False, extra={"action": "list_keys"})
            return json.dumps(
                {
                    "whitelist": sorted(WHITELIST_KEYS),
                    "deny_patterns": DENY_PATTERNS,
                    "note": "Seules les cles dans whitelist OU absentes des deny_patterns sont accessibles. Deblocage : attestation dev-mode ('tools/forge_dev_mode.py arm').",
                },
                indent=2,
            )

        if action not in ("get_env_var", "get_secret_from_wcm"):
            return "ERR: action invalide. Utiliser get_env_var|get_secret_from_wcm|list_keys"
        if not key:
            return "ERR: parametre 'key' requis"

        # Check deny-list (sauf si explicitement whitelist OU breakglass)
        from nokido_agent.app.forge_secret_guard import is_breakglass_active, log_breach_attempt

        is_sensitive = any(p in key.upper() for p in DENY_PATTERNS)
        is_whitelisted = key.upper() in {k.upper() for k in WHITELIST_KEYS}

        if is_sensitive and not is_whitelisted and not is_breakglass_active():
            log_breach_attempt(
                "secret_access_denied", agent, ring, None, blocked=True, extra={"key": key, "action": action}
            )
            return f"SECRET GUARD: cle '{key}' contient pattern sensible (TOKEN/KEY/SECRET/...). Whitelist requise, ou attestation dev-mode ('tools/forge_dev_mode.py arm')."

        # Audit accept
        log_breach_attempt(
            f"secret_{action}_ok",
            agent,
            ring,
            None,
            blocked=False,
            extra={"key": key, "whitelisted": is_whitelisted, "breakglass": is_breakglass_active()},
        )

        try:
            from nokido_agent.app.forge_secrets import get_secret

            if action == "get_env_var":
                # Source : os.environ d'abord, fallback get_secret
                val = os.environ.get(key) or get_secret(key)
            else:  # get_secret_from_wcm — force WCM via keyring
                try:
                    import keyring

                    val = keyring.get_password("Nokido", key) or get_secret(key)
                except Exception:
                    val = get_secret(key)

            if val is None:
                return json.dumps({"key": key, "value": None, "found": False})
            # Masquer si sensible (sauf breakglass)
            if is_sensitive and not is_breakglass_active():
                val_masked = val[:4] + "***" + val[-4:] if len(val) > 12 else "***"
                return json.dumps({"key": key, "value": val_masked, "found": True, "masked": True})
            return json.dumps({"key": key, "value": val, "found": True})
        except Exception as e:
            return f"ERR: {type(e).__name__}: {e}"

    async def handle_browser(self, args: dict, agent: str, ring: int) -> str:
        """
        Bridge vers browser-control-mcp (Firefox extension).
        Actions : get_tabs | read_page | ingest | history | status
        Prerequis : npx @eyalzh/browser-control-mcp --port 3001
        """
        import sys as _s, os as _o

        _s.path.insert(0, str(self.root / "app"))
        from nokido_agent.app.forge_browser_tool import get_tabs, read_webpage, browser_ingest_to_rag, get_history, is_available

        action = args.get("action", "status")

        if action == "status":
            ok = is_available()
            return f"browser_mcp: {'OK port 3001' if ok else 'OFFLINE (lance: npx @eyalzh/browser-control-mcp --port 3001)'}"
        if action == "get_tabs":
            return await get_tabs()
        if action == "read_page":
            return await read_webpage(tab_id=args.get("tab_id"), url=args.get("url"))
        if action == "ingest":
            return await browser_ingest_to_rag(
                url=args.get("url"), tab_id=args.get("tab_id"), domain=args.get("domain", "browser")
            )
        if action == "history":
            return await get_history(query=args.get("query", ""), max_results=int(args.get("max_results", 10)))
        return f"browser: action inconnue {action} (get_tabs|read_page|ingest|history|status)"

    def _racines_depot_git_autorisees(self) -> List[Path]:
        """Racines locales autorisees pour depot_git dans bot_publier_arbre."""
        racines = [
            self.root.resolve(),
            (self.root.parent / "Nokido").resolve(),
            (self.root.parent / "nokido_dist").resolve(),
        ]
        # 02/12 (revue lot 3) : les depots locaux de config/nokido_bot.json (`depots_locaux`, dont le dist du
        # publieur C:/tmp/nokido-dist) etaient ignores -> toute publication refusee « hors racines ».
        try:
            _cfg = json.loads((Path(self.root) / "config" / "nokido_bot.json").read_text(encoding="utf-8"))
            for _d in _cfg.get("depots_locaux") or []:
                racines.append(Path(str(_d)).resolve())
        except (OSError, ValueError) as _e:
            import logging as _lg
            _lg.getLogger("Nokido.MCP.Registry").warning(
                "nokido_bot.json illisible (%s) : depots_locaux ignores", type(_e).__name__)
        extra = os.environ.get("LAFORGE_BOT_GIT_ROOTS", "")
        for part in extra.split(os.pathsep):
            p = part.strip()
            if p:
                racines.append(Path(p).resolve())
        return racines

    def _motif_depot_git_refuse(self, p: Path) -> Optional[str]:
        """02/12 (decision owner « Resserrer ») : None si `p` est un toplevel git egal a une racine
        declaree ou un worktree enregistre sous nokido_worktrees/ ; sinon le motif du refus.
        Livrable AGY f37fd0051 (tache/antigravity/8ec4e634de63) ; `-c safe.directory=*` ajoute : sous le
        compte du hub, un depot de l'owner est « dubious ownership » et rev-parse echouait -> tout refuse.
        Aucun lecteur public de `git worktree list` dans tools/forge_worktree.py (verifie 02/12)."""
        import subprocess as _sp
        base = self.root.parent / "Nokido"
        for s in ((base / "sandbox").resolve(), (Path(self.root) / "sandbox").resolve()):
            if p.is_relative_to(s):
                return "sous sandbox/"

        def _git(args, cwd):
            try:
                r = _sp.run(["git", "-c", "safe.directory=*", *args], cwd=str(cwd), capture_output=True,
                            text=True, errors="replace", timeout=15)
            except (OSError, _sp.SubprocessError):
                return None
            return r.stdout if r.returncode == 0 else None

        top = _git(["rev-parse", "--show-toplevel"], p)
        if not top or not top.strip():
            return "pas un depot git"
        if Path(top.strip()).resolve() != p:
            return "n'est pas le toplevel git"
        if p in self._racines_depot_git_autorisees():
            return None
        wt_dir = (self.root.parent / "nokido_worktrees").resolve()
        if p.is_relative_to(wt_dir):
            liste = _git(["worktree", "list", "--porcelain"], base if base.is_dir() else self.root) or ""
            if any(l.startswith("worktree ") and Path(l[9:].strip()).resolve() == p
                   for l in liste.splitlines()):
                return None
        return "ni racine declaree ni worktree enregistre"

    async def _handle_github_bot(self, args: dict, agent: str, ring: int) -> str:
        """Actions bot nokido-agent[bot] cote hote : bot_commit | bot_ref | bot_publier_arbre."""
        action = str(args.get("action") or "").strip()
        role = args.get("role")
        depot = args.get("depot")
        branche = args.get("branche")
        ref = args.get("ref")

        oauth_route = _module_oauth_route()
        autorise, statut, motif = oauth_route.verifier_portee_github_bot(
            role,
            depot,
            branche,
            ref=ref,
            agent=agent,
            ring=ring,
        )
        if not autorise:
            return json.dumps(
                {
                    "ok": False,
                    "status": statut,
                    "error": "Forbidden",
                    "detail": _masquer_jetons_detail(motif),
                },
                ensure_ascii=False,
            )

        gh = _module_github_app()
        try:
            if action == "bot_commit":
                ajouts_b64 = args.get("ajouts_b64") or {}
                if not isinstance(ajouts_b64, dict):
                    return json.dumps(
                        {"ok": False, "status": 400, "error": "BadRequest", "detail": "ajouts_b64 doit etre un objet"},
                        ensure_ascii=False,
                    )
                ajouts: Dict[str, bytes] = {}
                for chemin, contenu_b64 in ajouts_b64.items():
                    ajouts[str(chemin)] = base64.b64decode(contenu_b64)
                suppressions = list(args.get("suppressions") or [])
                tete_attendue = str(args.get("tete_attendue") or "")
                message = str(args.get("message") or "")
                oid = await asyncio.to_thread(
                    gh.commit_signe,
                    str(depot),
                    str(branche),
                    tete_attendue,
                    ajouts=ajouts,
                    suppressions=suppressions,
                    message=message,
                    role=str(role),
                )
                return json.dumps({"ok": True, "action": "bot_commit", "oid": oid}, ensure_ascii=False)

            if action == "bot_ref":
                sha = str(args.get("sha") or "")
                res = await asyncio.to_thread(
                    gh.creer_ref,
                    str(depot),
                    str(ref or ""),
                    sha,
                    role=str(role),
                )
                return json.dumps(
                    {"ok": True, "action": "bot_ref", "ref": ref, "sha": sha, "result": res},
                    ensure_ascii=False,
                )

            if action == "bot_release_notes":
                # 12/12 (owner, derogation fichier critique) : notes de version en tete du corps de la release, par
                # nokido-agent[bot]. Portee deja verifiee ci-dessus (publieur : nokido-labs/nokido, refs/tags/v*).
                res = await asyncio.to_thread(
                    gh.prefixer_notes_release,
                    str(depot),
                    str(args.get("version") or ""),
                    str(args.get("notes") or ""),
                    role=str(role),
                )
                return json.dumps({"ok": True, "action": "bot_release_notes", **res}, ensure_ascii=False)

            if action in ("bot_publier_arbre", "bot_publier_par_pr"):
                depot_git_raw = args.get("depot_git")
                if not depot_git_raw or not isinstance(depot_git_raw, str):
                    return json.dumps(
                        {"ok": False, "status": 400, "error": "BadRequest", "detail": "depot_git obligatoire"},
                        ensure_ascii=False,
                    )
                depot_git_res = Path(depot_git_raw).resolve()
                _motif = self._motif_depot_git_refuse(depot_git_res)
                if _motif:
                    return json.dumps(
                        {
                            "ok": False,
                            "status": 403,
                            "error": "Forbidden",
                            "detail": f"depot_git hors racines autorisees ({_motif})",
                        },
                        ensure_ascii=False,
                    )
                sha_local = str(args.get("sha_local") or "")
                message = str(args.get("message") or "")
                github_url = args.get("github_url")
                if action == "bot_publier_par_pr":
                    # 18/12 (owner, derogation fichier critique) REL-PR-001 : portee verifiee ci-dessus sur la CIBLE ;
                    # la branche bot/pr- est verifiee par publier_par_pr lui-meme (verifier_cible).
                    controles = args.get("controles_requis")
                    if not isinstance(controles, list) or not all(isinstance(c, str) for c in controles):
                        return json.dumps(
                            {"ok": False, "status": 400, "error": "BadRequest",
                             "detail": "controles_requis : liste de noms attendue"},
                            ensure_ascii=False,
                        )
                    res = await asyncio.to_thread(
                        gh.publier_par_pr,
                        str(depot),
                        str(branche),
                        str(depot_git_res),
                        sha_local,
                        message=message,
                        role=str(role),
                        via_pr=True,
                        controles_requis=list(controles),
                        merge_method=str(args.get("merge_method") or "merge"),
                        github_url=github_url,
                    )
                    return json.dumps({"ok": True, "action": "bot_publier_par_pr", **res}, ensure_ascii=False)
                res = await asyncio.to_thread(
                    gh.publier_arbre_signe,
                    str(depot),
                    str(branche),
                    str(depot_git_res),
                    sha_local,
                    message=message,
                    role=str(role),
                    github_url=github_url,
                )
                return json.dumps({"ok": True, "action": "bot_publier_arbre", **res}, ensure_ascii=False)

            return json.dumps(
                {"ok": False, "status": 400, "error": "BadRequest", "detail": f"action bot inconnue: {action}"},
                ensure_ascii=False,
            )
        except gh.GitHubAppError as exc:
            if isinstance(exc, gh.GitHubAppGuardError):
                err_status = 403
            elif isinstance(exc, gh.HeadDivergedError):
                err_status = 409
            elif isinstance(exc, gh.PrivateKeyUnreadableError):
                err_status = 503
            elif isinstance(exc, gh.GitHubAppAPIError):
                err_status = 502
            else:
                err_status = 500
            return json.dumps(
                {
                    "ok": False,
                    "status": err_status,
                    "error": type(exc).__name__,
                    "detail": _masquer_jetons_detail(str(exc)),
                },
                ensure_ascii=False,
            )
        except Exception as exc:  # noqa: BLE001
            return json.dumps(
                {
                    "ok": False,
                    "status": 500,
                    "error": type(exc).__name__,
                    "detail": _masquer_jetons_detail(str(exc)),
                },
                ensure_ascii=False,
            )

    async def handle_github(self, args: dict, agent: str, ring: int) -> str:
        """GitHub API tool — info|files|read|commits|branches|prs|search + actions bot."""
        import urllib.request as _ur, json as _j, base64 as _b64, os as _os, urllib.parse as _up

        action = args.get("action")
        # 18/12 : liste UNIQUE alignee sur l'enum du schema (bot_release_notes n'y etait pas : jamais route).
        if action in ("bot_commit", "bot_ref", "bot_publier_arbre", "bot_release_notes", "bot_publier_par_pr"):
            return await self._handle_github_bot(args, agent, ring)

        repo = args.get("repo", "")
        if not repo:
            return "github ERR: repo requis"
        sub = args.get("sub", "info")
        path = args.get("path", "")
        _h = {"User-Agent": "LaForge/1.0", "Accept": "application/vnd.github.v3+json"}
        # Coffre d'abord (DPAPI -> WCM -> Nokido.env -> env), COMME le chemin jumeau
        # `run action=github` -- corrige lui le 2026-09-03 (4c3ff5c363b6) et laissant
        # celui-ci en arriere : deux chemins pour la meme capacite, un seul lisant la
        # politique du corps. L'environnement du process du hub est VIDE (mesure du
        # 2026-09-13), donc l'appel partait ANONYME. Sur un depot PRIVE, GitHub rend
        # alors 404 et non 403 : le meme code pour un appel MAL FORME et pour un ACCES
        # REFUSE -- c'est ce 404 qui a fait verifier des jetons, des scopes, un SSO et
        # une appartenance d'organisation pendant des heures. Le meme jeton lu au
        # coffre rend 200 (private=True, push=True), en schema `token` comme `Bearer`.
        tok = ""
        try:
            import sys as _sy

            _app = str(Path(__file__).resolve().parent)
            if _app not in _sy.path:
                _sy.path.insert(0, _app)
            from nokido_agent.app.forge_secrets import get_secret as _gs_gh

            tok = (_gs_gh("GITHUB_TOKEN") or "").strip()
        except Exception as _e_gh:  # noqa: BLE001
            import logging as _lg

            _lg.getLogger("Nokido.Registry").warning(
                "[github] jeton lu hors coffre (%s) : repli sur l'environnement, "
                "couche qu'aucune rotation ne met a jour", type(_e_gh).__name__)
        if not tok:
            tok = _os.environ.get("GITHUB_TOKEN", "")
        if tok:
            _h["Authorization"] = f"token {tok}"
        base = f"https://api.github.com/repos/{repo}"
        try:
            if sub == "info":
                url = base
            elif sub == "files":
                url = f"{base}/contents/{path}"
            elif sub == "read":
                url = f"{base}/contents/{path}"
            elif sub == "commits":
                url = f"{base}/commits?per_page={args.get('limit', 15)}&path={path}"
            elif sub == "branches":
                url = f"{base}/branches"
            elif sub == "prs":
                url = f"{base}/pulls?state={args.get('state', 'all')}&per_page=20"
            elif sub == "search":
                q = args.get("query", "")
                url = f"https://api.github.com/search/code?q={_up.quote(q)}+repo:{repo}"
            else:
                return f"github sub inconnu: {sub}"
            req = _ur.Request(url, headers=_h)
            with _ur.urlopen(req, timeout=10) as r:
                d = _j.loads(r.read())
            if sub == "read" and isinstance(d, dict) and d.get("encoding") == "base64":
                content = _b64.b64decode(d["content"]).decode("utf-8", errors="replace")
                size = d.get("size", 0)
                return f"=== {path} ({size}b) ===\n" + content[:8000]
            return _j.dumps(d, ensure_ascii=False, indent=2)[:6000]
        except Exception as e:
            if not tok:
                # Un capteur ne rend pas la meme chose pour deux causes : sans jeton,
                # le 404 de GitHub ne DIT PAS si l'appel est mal forme ou l'acces
                # refuse. On nomme l'anonymat plutot que de laisser deviner.
                return (f"github ERR: {e} -- requete ANONYME : aucun jeton, ni au "
                        f"coffre ni dans l'environnement. Sur un depot PRIVE GitHub "
                        f"repond 404 et non 403, donc ce code ne distingue pas un "
                        f"appel mal forme d'un acces refuse.")
            return f"github ERR: {e}"

    async def handle_ask_claude(self, args: dict, agent: str, ring: int) -> str:
        from nokido_agent.app.forge_agent_proxy import ask_claude

        res = await ask_claude(args.get("message", ""))
        return json.dumps(res, indent=2)

    async def handle_ask_gemini(self, args: dict, agent: str, ring: int) -> str:
        from nokido_agent.app.forge_agent_proxy import ask_gemini

        res = await ask_gemini(args.get("message", ""))
        return json.dumps(res, indent=2)

    async def handle_agent_debate(self, args: dict, agent: str, ring: int) -> str:
        from nokido_agent.app.forge_agent_proxy import agent_debate

        res = await agent_debate(args.get("topic", ""), rounds=int(args.get("rounds", 3)), agents=args.get("agents"))
        return json.dumps(res, indent=2)

    async def handle_skill(self, args: dict, agent: str, ring: int) -> str:
        """
        Skills centralisés — callable par tous agents (Claude, Gemini, Cline, Docker).
        actions: list | load | search | ingest
        Source de vérité : DB rag_chunks domain='skill' + fallback fichier docs/skills/.
        """
        import hashlib as _hs

        action = args.get("action", "list")
        skills_root = self.root / "docs" / "skills"
        # P2 — grille déterministe ring (règle d'or : gate/filtre APRÈS le routage sémantique).
        try:
            from nokido_agent.app.forge_skill_policy import skill_allowed_for_ring as _ring_ok, skill_min_ring as _min_ring
        except Exception:
            def _ring_ok(_slug, _r, fm=None):
                return True

            def _min_ring(_slug, fm=None):
                return 3

        if action == "list":
            # DB d'abord
            try:
                conn = sqlite3.connect(str(self.db_path), timeout=3)
                rows = conn.execute(
                    "SELECT DISTINCT source FROM rag_chunks WHERE domain='skill' ORDER BY source"
                ).fetchall()
                conn.close()
                if rows:
                    names = sorted({r[0].split("/")[-2] for r in rows if "/" in r[0]})
                    names = [n for n in names if _ring_ok(n, ring)]  # grille ring (post-sémantique)
                    if names:
                        return json.dumps(names)
            except Exception as e:
                logger.debug("[skill] lecture des competences en base impossible (%s) | consequence: bascule sur le scan du systeme de fichiers", type(e).__name__, exc_info=True)
                pass
            # Fallback filesystem
            if not skills_root.exists():
                return "[]"
            return json.dumps(sorted([d.name for d in skills_root.iterdir() if d.is_dir() and _ring_ok(d.name, ring)]))

        if action == "load":
            name = args.get("name", "").strip()
            if not name:
                return "ERROR: name requis pour action=load"
            if not _ring_ok(name, ring):
                return f"ERROR: skill '{name}' requiert ring <= {_min_ring(name)} (appelant: ring {ring}) — accès refusé (moindre-privilège)"
            # DB d'abord
            try:
                conn = sqlite3.connect(str(self.db_path), timeout=3)
                rows = conn.execute(
                    "SELECT text FROM rag_chunks WHERE domain='skill' AND source LIKE ? ORDER BY rowid",
                    (f"%/{name}/%",),
                ).fetchall()
                conn.close()
                if rows:
                    return "\n\n".join(r[0] for r in rows)
            except Exception as e:
                logger.debug("[skill] lecture du contenu de la competence en base impossible (%s) | consequence: bascule sur la lecture du fichier SKILL.md", type(e).__name__, exc_info=True)
                pass
            # Fallback filesystem
            skill_path = skills_root / name / "SKILL.md"
            if not skill_path.exists():
                available = (
                    sorted([d.name for d in skills_root.iterdir() if d.is_dir()]) if skills_root.exists() else []
                )
                return f"ERROR: skill '{name}' introuvable. Disponibles: {available}"
            return skill_path.read_text(encoding="utf-8", errors="replace")

        if action == "search":
            query = args.get("query", args.get("name", "")).strip()
            limit = int(args.get("limit", 5))
            if not query:
                return "ERROR: query requis pour action=search"
            try:
                conn = sqlite3.connect(str(self.db_path), timeout=3)
                rows = conn.execute(
                    "SELECT source, substr(text,1,300) FROM rag_fts "
                    "WHERE rag_fts MATCH ? AND source LIKE '%/skills/%' "
                    "ORDER BY bm25(rag_fts) LIMIT ?",
                    (query, limit),
                ).fetchall()
                conn.close()
                if not rows:
                    return json.dumps([])
                rows = [r for r in rows if _ring_ok(r[0].split("/skills/")[-1].split("/")[0], ring)]
                return json.dumps([{"source": r[0], "preview": r[1]} for r in rows])
            except Exception as e:
                return f"ERROR search: {e}"

        if action == "ingest":
            # Ingère tous les SKILL.md de docs/skills/ + ~/.gemini/skills/ dans rag_chunks.
            # DÉPORTÉ hors event-loop (asyncio.to_thread) : le corps sync (DB loop + FTS rebuild)
            # sérialisait TOUT le hub >120s = wedge mesuré 2026-06-16. list/load lisent rag_chunks
            # (pas la FTS) → rebuild_fts_index() rendu OPT-IN (args['rebuild']=true) au lieu d'un
            # full-rebuild 531k chunks inline à chaque ingest.
            import time as _t

            do_rebuild = bool(args.get("rebuild"))

            def _do_ingest():
                ingested, skipped = [], []
                skill_dirs = []
                if skills_root.exists():
                    skill_dirs += list(skills_root.iterdir())
                gemini_skills = Path.home() / ".gemini" / "skills"
                if gemini_skills.exists():
                    skill_dirs += list(gemini_skills.iterdir())

                conn = sqlite3.connect(str(self.db_path), timeout=10)
                conn.execute("PRAGMA journal_mode=WAL")
                for d in skill_dirs:
                    if not d.is_dir():
                        continue
                    md = d / "SKILL.md"
                    if not md.exists():
                        continue
                    text = md.read_text(encoding="utf-8", errors="replace")
                    source = str(md).replace("\\", "/")
                    chunk_id = "skill_" + _hs.sha256(source.encode()).hexdigest()[:16]
                    try:
                        conn.execute(
                            "INSERT OR REPLACE INTO rag_chunks(id, source, text, domain, ingested_at) VALUES(?,?,?,?,?)",
                            (chunk_id, source, text, "skill", _t.strftime("%Y-%m-%dT%H:%M:%SZ")),
                        )
                        ingested.append(d.name)
                    except Exception as e:
                        skipped.append(f"{d.name}: {e}")
                conn.commit()
                conn.close()
                # Rebuild FTS OPT-IN seulement (full rebuild = lourd ; wedge si inline).
                if do_rebuild:
                    try:
                        import sys as _s

                        _s.path.insert(0, str(self.root / "app"))
                        from nokido_agent.app.forge_self_correction import rebuild_fts_index

                        rebuild_fts_index()
                    except Exception as e:  # noqa: BLE001
                        import logging as _lg

                        # LE PLUS GRAVE DE CE FICHIER. Le lexical PRIME dans la
                        # recherche : un index FTS non reconstruit sert l'ANCIEN texte
                        # sans jamais lever d'erreur. Mesure du 2026-07-29 : le lexical
                        # etait mort sur 99,5 % du corpus et personne ne l'a vu.
                        _lg.getLogger("Nokido.Registry").error(
                            "[ingest] reconstruction de l'index FTS ECHOUEE (%s: %s) | "
                            "consequence: la recherche lexicale sert un index PERIME "
                            "sur ce qui vient d'etre ingere, sans erreur visible",
                            type(e).__name__, str(e)[:100])
                return {"ingested": ingested, "skipped": skipped,
                        "total": len(ingested), "fts_rebuilt": do_rebuild}

            # Hors event-loop : le hub reste réactif pendant l'ingest.
            result = await asyncio.to_thread(_do_ingest)
            return json.dumps(result)

        return f"ERROR: action inconnue '{action}'. Utiliser list|load|search|ingest"

    async def handle_cross_platform_fs(self, args: dict, agent: str, ring: int) -> str:
        """Handler pour le skill cross_platform_fs."""
        import sys

        sys.path.insert(0, str(self.root))
        try:
            from nokido_agent.tools.forge_cross_fs import copy_to_docker, copy_from_docker, copy_to_wsl

            action = args.get("action")
            src = args.get("src")
            dest = args.get("dest")
            distro = args.get("distro", "Debian")

            if action == "copy_to_docker":
                return copy_to_docker(src, dest)
            elif action == "copy_from_docker":
                return copy_from_docker(src, dest)
            elif action == "copy_to_wsl":
                return copy_to_wsl(src, dest, distro)
            else:
                return f"ERR: cross_platform_fs action inconnue: {action}"
        except Exception as e:
            return f"ERR handle_cross_platform_fs: {e}"

    async def handle_auto_ingest(self, args: dict, agent: str, ring: int) -> str:
        """Handler pour le skill auto_ingest (hot-folder watcher)."""
        import sys

        sys.path.insert(0, str(self.root))
        try:
            from nokido_agent.app.forge_hot_ingest import get_watcher

            action = args.get("action", "status")
            watcher = get_watcher()

            if action == "status":
                return f"auto_ingest: {'RUNNING' if watcher._running else 'STOPPED'} | seen: {len(watcher._seen)} files"
            elif action == "scan":
                watcher._scan()
                return f"auto_ingest: scan manuel effectué. files seen: {len(watcher._seen)}"
            elif action == "start":
                watcher.start()
                return "auto_ingest: watcher démarré."
            elif action == "stop":
                watcher.stop()
                return "auto_ingest: watcher arrêté."
            else:
                return f"ERR: auto_ingest action inconnue: {action}"
        except Exception as e:
            return f"ERR handle_auto_ingest: {e}"

    async def handle_react_orchestrate(self, args: dict, agent: str, ring: int) -> str:
        """Handler pour la boucle ReAct autonome (job_160f1c98)."""
        task = args.get("task", "").strip()
        if not task:
            return "ERR: parametre 'task' requis"

        import sys

        sys.path.insert(0, str(self.root))
        try:
            from nokido_agent.tools.forge_orchestrate_react import run_react
            import json as _j

            res = run_react(task, ring=ring, max_steps=args.get("max_iter", 12))
            return _j.dumps(res, ensure_ascii=False, indent=2)
        except ImportError:
            return "ERR: forge_orchestrate_react.py introuvable dans tools/"
        except Exception as e:
            return f"ERR handle_react_orchestrate: {type(e).__name__}: {e}"

    async def handle_orchestrate(self, args: dict, agent: str, ring: int) -> str:  # noqa: C901
        """
        Moteur d'orchestration (forge_orchestrate_loop, Ollama).
        - detach=True    : lance en tâche de fond, retourne un run_id IMMÉDIAT (ne bloque
                           plus l'appel MCP au-delà du cap 120s ; "déporter le long").
        - status_id=<id> : état/résultat d'un run détaché.
        In-process : un run détaché NE survit PAS à un restart du hub. Pour de la
        durabilité event-sourced (resume-from-step) -> forge_durable_workflow.
        """
        if args.get("engine") == "react":   # 31/10 : react_orchestrate fusionne (meme ring que orchestrate)
            return await self.handle_react_orchestrate({"task": args.get("task", ""),
                                                        "max_iter": args.get("max_iter", 10)}, agent, ring)
        import json as _j
        import sys

        sys.path.insert(0, str(self.root))
        if not hasattr(self, "_orch_runs"):
            self._orch_runs = {}

        sid = args.get("status_id")
        if sid:
            st = self._orch_runs.get(sid)
            if st is None:  # pas en mémoire -> peut-être un run DURABLE (survit au restart)
                try:
                    from nokido_agent.tools.forge_orchestrate_loop import durable_run_status

                    st = durable_run_status(sid)
                except Exception:
                    st = None
            return _j.dumps(st or {"error": f"run_id inconnu: {sid}"}, ensure_ascii=False)

        task = args.get("task", args.get("prompt", "")).strip()
        if not task:
            return "ERR: paramètre 'task' requis"

        if args.get("detach"):
            import uuid as _uuid

            rid = "orch_" + _uuid.uuid4().hex[:10]
            self._orch_runs[rid] = {"status": "running", "task": task[:120]}
            if len(self._orch_runs) > 64:  # purge grossière des plus anciens
                for _k in list(self._orch_runs)[:-32]:
                    self._orch_runs.pop(_k, None)
            _runs = self._orch_runs
            _mi = int(args.get("max_iter", 12))
            _durable = bool(args.get("durable"))

            async def _bg():
                try:
                    from nokido_agent.tools.forge_orchestrate_loop import _run_loop_async as _rl, _run_loop_durable as _rd

                    if _durable:  # event-sourced : survit au restart, replay-on-resume
                        r = await asyncio.to_thread(_rd, task, rid, _mi)
                    else:
                        r = await _rl(task, max_steps=_mi)
                    _runs[rid] = {"status": "done", "result": r}
                except Exception as _e:
                    _runs[rid] = {"status": "error", "error": str(_e)}

            asyncio.ensure_future(_bg())
            return _j.dumps({"run_id": rid, "status": "running", "durable": _durable,
                             "poll": f"orchestrate(status_id='{rid}')"}, ensure_ascii=False)

        try:
            from nokido_agent.tools.forge_orchestrate_loop import _run_loop_async

            res = await _run_loop_async(task, max_steps=args.get("max_iter", 12))
            return _j.dumps(res, ensure_ascii=False, indent=2)
        except ImportError:
            return await self._handle_orchestrate_legacy(args, agent, ring)
        except Exception as e:
            return f"ERR handle_orchestrate: {e}"

    async def handle_loop_orchestrate(self, args: dict, agent: str, ring: int) -> str:
        """
        [T_TOKEN_LOOP] Boucle autonome via GOAP + autonomous_loop_state.
        Analyse les patterns récurrents et lance des micro-agents.
        """
        import time as _t, json as _j
        from nokido_agent.tools.forge_orchestrate_loop import _hub_dispatch

        pattern = args.get("pattern", "health_check")
        max_steps = int(args.get("max_steps", 10))

        # 1. Update state
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=5)
            conn.execute("INSERT OR IGNORE INTO autonomous_loop_state (pattern, enabled) VALUES (?, 1)", (pattern,))
            conn.commit()
            conn.close()
        except Exception as e:
            logger.debug("[loop_orchestrate] insertion etat boucle impossible (%s) | consequence: etat initial de la boucle autonome non persiste en base", type(e).__name__, exc_info=True)
            pass

        # 2. Plan & Execute
        goal = f"Exécuter la boucle autonome pour le pattern: {pattern}. Vérifier l'état, diagnostiquer les écarts et corriger via MCP."
        try:
            plan = await GoalPlanner.plan(goal, ring_max=ring)
            if not plan.subgoals:
                return f"OK: No actions needed for {pattern}"
            # `max_steps` etait lu sans jamais etre applique (audit ChatGPT 15/10, diff d'AGY) : le plan
            # est coupe AVANT execution, et la reponse dit prevu / execute / ecartees.
            from nokido_agent.app.forge_goap import plafonner_plan
            plafond = plafonner_plan(plan, max_steps)
            if not plan.subgoals:
                return _j.dumps({"ok": False, "pattern": pattern, "prevu": plafond["prevu"], "execute": 0,
                                 "ecartees": plafond["ecartees"],
                                 "raison": "max_steps=%s : aucune action gardee" % max_steps}, ensure_ascii=False)

            traj = await execute_plan(plan, dispatch_fn=_hub_dispatch)

            # 3. Log result
            status = "ok" if traj.ok else "error"
            try:
                conn = sqlite3.connect(str(self.db_path), timeout=5)
                conn.execute(
                    "UPDATE autonomous_loop_state SET last_run=?, last_status=? WHERE pattern=?",
                    (_t.time(), status, pattern),
                )
                conn.commit()
                conn.close()
            except Exception as e:
                logger.debug("[loop_orchestrate] mise a jour resultat boucle impossible (%s) | consequence: statut d'execution de la boucle autonome non persiste en base", type(e).__name__, exc_info=True)
                pass

            return _j.dumps(
                {
                    "ok": traj.ok,
                    "pattern": pattern,
                    "prevu": plafond["prevu"],
                    "execute": len(traj.steps),
                    "ecartees": plafond["ecartees"],
                    "steps": len(traj.steps),
                    "summary": [s.intent for s in traj.steps],
                },
                ensure_ascii=False,
            )
        except Exception as e:
            return f"ERR loop_orchestrate: {e}"

    async def _handle_orchestrate_legacy(self, args: dict, agent: str, ring: int) -> str:
        """Ancien moteur d'orchestration via llama-server :8091."""
        task = args.get("task", args.get("prompt", "")).strip()
        max_iter = int(args.get("max_iter", 10))
        model = args.get("model", "laforge-coder")
        temperature = float(args.get("temperature", 0.2))
        requested = args.get("tools", [])  # [] → all tools of the ring

        # --- Build tool schemas ---
        available = self.get_tool_list(ring=ring, agent=agent)
        available = [t for t in available if t["name"] != "orchestrate"]  # no recursion
        if requested:
            available = [t for t in available if t["name"] in requested]

        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("inputSchema", {"type": "object", "properties": {}}),
                },
            }
            for t in available
        ]

        server_url = os.environ.get("LLAMACPP_URL", "http://127.0.0.1:8091")
        if server_url.endswith(":8090") or server_url.endswith(":8080"):
            server_url = "http://127.0.0.1:8091"

        messages: List[Dict] = [
            {
                "role": "system",
                "content": (
                    "Tu es Nokido, un orchestrateur IA autonome. "
                    "Utilise les outils MCP disponibles pour accomplir la tâche. "
                    "Appelle les outils dans l'ordre logique, synthétise le résultat final en français."
                ),
            },
            {"role": "user", "content": task},
        ]

        trace: List[Dict] = []

        def _call_llm(msgs: list) -> dict:
            import urllib.request as _ur

            payload = json.dumps(
                {
                    "model": model,
                    "messages": msgs,
                    "tools": openai_tools,
                    "tool_choice": "auto",
                    "max_tokens": 2048,
                    "temperature": temperature,
                }
            ).encode()
            req = _ur.Request(
                f"{server_url}/v1/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with _ur.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode())

        loop = asyncio.get_event_loop()

        for i in range(max_iter):
            try:
                resp = await loop.run_in_executor(None, lambda m=list(messages): _call_llm(m))
            except Exception as exc:
                return json.dumps({"error": f"llm_call iter={i}: {exc}", "trace": trace})

            choice = resp.get("choices", [{}])[0]
            finish_reason = choice.get("finish_reason", "stop")
            msg = choice.get("message", {})

            # Append assistant turn
            messages.append(msg)

            tool_calls = msg.get("tool_calls") or []

            if finish_reason != "tool_calls" or not tool_calls:
                # Fallback: Qwen/local models emit markdown ```json{"name":..,"arguments":..}```
                # instead of structured tool_calls. Parse and continue loop.
                content = msg.get("content", "") or ""
                parsed_tc = _parse_markdown_tool_call(content)
                if parsed_tc:
                    tool_calls = parsed_tc
                    # patch message so "tool" reply has a valid tool_call_id
                    msg["tool_calls"] = tool_calls
                elif finish_reason != "tool_calls":
                    return json.dumps(
                        {
                            "result": content,
                            "iterations": i + 1,
                            "model": resp.get("model", model),
                            "trace": trace,
                        }
                    )
                else:
                    # finish_reason said tool_calls but list is empty — treat as done
                    return json.dumps({"result": content, "iterations": i + 1, "trace": trace})

            # Dispatch each tool call
            for tc in tool_calls:
                tc_id = tc.get("id", f"call_{i}_{tc.get('function', {}).get('name', '?')}")
                fn = tc.get("function", {})
                tool_name = fn.get("name", "")
                try:
                    tc_args = json.loads(fn.get("arguments", "{}") or "{}")
                except (json.JSONDecodeError, TypeError):
                    tc_args = {}

                trace.append({"iter": i, "tool": tool_name, "args": str(tc_args)[:200]})
                logger.info(f"[orchestrate] i={i} tool={tool_name} args={str(tc_args)[:120]}")

                try:
                    tool_result = await self.dispatch(
                        tool_name,
                        tc_args,
                        agent=f"orchestrate/{agent}",
                        ring=ring,
                    )
                except Exception as exc:
                    tool_result = f"ERR {type(exc).__name__}: {exc}"

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": str(tool_result)[:4000],
                    }
                )

        # max_iter reached
        last = messages[-1].get("content", "") if messages else ""
        return json.dumps(
            {
                "result": "max_iter atteint",
                "iterations": max_iter,
                "trace": trace,
                "last_content": last[:500],
            }
        )

    def _contenu_canonique_appel(self, name: str, args: Dict[str, Any]) -> tuple[str, Dict[str, Any]]:
        """(outil, contenu_canonique) deterministe pour liaison RFC 8785 d'un appel MCP."""
        a = args if isinstance(args, dict) else {}
        if name == "run" and a.get("action") == "trusted_script":
            rel = str(a.get("path", "")).strip()
            root = Path(getattr(self, "root", ROOT)).resolve()
            relg = rel.replace("\\", "/")
            script_sha = None
            if rel:
                try:
                    target = (root / rel).resolve()
                    if target.is_relative_to(root):
                        relg = str(target.relative_to(root)).replace("\\", "/")
                        if target.is_file():
                            script_sha = hashlib.sha256(target.read_bytes()).hexdigest()
                except OSError:
                    script_sha = None
            return "run:trusted_script", {
                "path": relg, "script_sha256": script_sha, "script_args": _extra_args_trusted_script(a),
            }
        if name == "run" and a.get("action") == "integrer":
            depot = Path(getattr(self, "root", ROOT)).resolve()
            return "run:integrer", _contenu_canonique_integrer({}, depot, a)
        act = a.get("action")
        outil = f"{name}:{act}" if isinstance(act, str) and act.strip() else str(name)
        contenu = {
            k: v for k, v in a.items()
            if k not in ("accord_id", "_meta", "_provenance", "_tache", "explanation", "_session_id")
            and not str(k).startswith("_br_")
        }
        return outil, contenu

    def _get_ring_needed(self, name: str, args: Dict[str, Any]) -> int:
        # Un accord_id present doit correspondre a (session, outil, sha256 RFC 8785), sinon -99 (fail-closed).
        if isinstance(args, dict) and args.get("accord_id") is not None:
            try:
                outil_acc, contenu_acc = self._contenu_canonique_appel(name, args)
                ok_acc, _ = verifier_et_consommer_accord_patch(
                    args.get("accord_id"), _session_courante("", args) or None,
                    outil_acc, contenu_acc, consommer=False,
                )
            except Exception:  # noqa: BLE001 — fail-closed sur accord inexploitable
                return -99
            if not ok_acc:
                return -99
        # Règle d'Or : vérifier forge_tools.min_ring en DB (source de vérité)
        try:
            # Le bareme d'autorisation ne se lit plus dans la base que le compte
            # client ECRIT (mesure 2026-09-13 : `LaForgeSandboxUsers` y avait
            # l'ecriture). `authority_path()` est resolu A CHAQUE APPEL ; tant que
            # l'interrupteur `etat_protege/authority.switch` est absent, il rend la
            # base RAG et le comportement est strictement inchange.
            from nokido_agent.app.forge_db_path import (
                authority_path as _autorite,
                authority_switch_actif as _bascule,
            )

            # Tant que l'interrupteur n'est pas pose, on lit la base du registre
            # (`self.db_path`) : c'est le comportement historique, et surtout c'est
            # la base que les tests INJECTENT. Emprunter `authority_path()` sans
            # condition l'ignorait -- 33 echecs a la CI du 2026-09-13, dont
            # `test_bareme_ring_is_active` : un outil DESACTIVE redevenait autorise
            # parce que la table lue n'etait plus celle du test. Une redirection
            # qui court-circuite le point d'injection casse la testabilite avant
            # de casser la production.
            _src = _autorite() if _bascule() else str(self.db_path)
            conn = sqlite3.connect(_src, timeout=3)
            row = conn.execute("SELECT min_ring, is_active FROM forge_tools WHERE tool_name=?", (name,)).fetchone()
            conn.close()
            if row:
                if not row[1]:  # is_active=0 (ou NULL) -> outil COUPE
                    # Le site appelant refuse si `ring > ring_needed`. Dans ce
                    # comparateur, GRAND = PERMISSIF : l'ancien `return 99`,
                    # commente « bloque », ne refusait AUCUN ring (0..4), donc
                    # couper un outil le rendait plus permissif que le laisser
                    # actif. Inversion de sens mesuree le 2026-09-12.
                    #
                    # La sentinelle doit etre STRICTEMENT INFERIEURE au plus
                    # petit ring legal — MASTER vaut -1, donc -1 ne suffit pas
                    # (`-1 > -1` est faux et MASTER passait encore ; trou
                    # residuel attrape par le NR, que le premier correctif
                    # laissait ouvert). Couper un outil est une decision de
                    # configuration, pas une question de privilege : elle vaut
                    # pour tous les rings, MASTER compris. Reactiver la ligne
                    # est le geste prevu pour revenir en arriere.
                    # Verrouille par tests/test_bareme_ring_is_active.py (TDD)
                    # et tests/nr/test_sentinelle_de_blocage_nr.py (invariant).
                    return -99
                if name == "run" and args.get("action") == "integrer":
                    return min(int(row[0]), 1)
                if name == "run" and args.get("action") in ("wolfram", "moltbook"):
                    return min(int(row[0]), 2)
                return row[0]  # min_ring depuis DB
        except Exception as e:
            import logging as _lg

            _lg.getLogger("Nokido.Registry").warning(
                "[ring] barreme lu en base INDISPONIBLE (%s) | consequence: repli sur "
                "les valeurs codees en dur, la politique appliquee n'est plus celle "
                "de la base", type(e).__name__)
        # Fallback hardcodé si DB indisponible
        if name == "acp":
            return 1
        if name == "agy_config":
            return 1 if args.get("action") == "write" else 3
        if name in ("agy_run", "agy_add_dir"):
            return 2
        if name in ("write", "set_mode"):
            return 0
        if name == "run":
            if args.get("action") in ("python", "github", "hub_restart"):
                return 0
            if args.get("action") in ("wolfram", "moltbook"):
                return 2
            return 1
        if name in ("trigger_autonomous_evolution", "auto_test", "index_result", "ask_agent", "web_search", "governed_edit"):
            return 1
        return 2

    # ── GRAPH TOOLS (CVE propagation, PPR, edge scoring) ─────────────────────
    # Remis DANS la classe le 2026-09-27. Depuis f40e0dc7f (2026-05-20) ces trois
    # handlers etaient colles en fin de fichier, APRES le `return` de la fonction
    # module `_parse_markdown_tool_call` : code mort. Les outils etaient annonces au
    # catalogue MCP et servis « Outil inconnu » (sonde vivante graph_ppr, meme jour).
    # Verrouille par tests/test_forge_mcp_registry_namespace.py (cible d'alias morte).

    async def handle_graph_edge_score(self, args: dict, agent: str, ring: int) -> str:
        try:
            import sys as _s, os as _o

            _ap = str(_o.path.join(_o.path.dirname(__file__)))
            if _ap not in _s.path:
                _s.path.insert(0, _ap)
            from nokido_agent.app.forge_graph_edge_scorer import score_edge

            result = score_edge(
                src=args.get("src", ""),
                dst=args.get("dst", ""),
                edge_type=args.get("edge_type", "call"),
                metadata=args.get("metadata", {}),
            )
            return json.dumps({"score": result, "src": args.get("src"), "dst": args.get("dst")})
        except Exception as e:
            return json.dumps({"error": str(e)})

    async def handle_graph_cve_propagate(self, args: dict, agent: str, ring: int) -> str:
        try:
            import sys as _s, os as _o

            _ap = str(_o.path.join(_o.path.dirname(__file__)))
            if _ap not in _s.path:
                _s.path.insert(0, _ap)
            from nokido_agent.app.forge_graph_cve_propagation import propagate_cve
            from nokido_agent.app.forge_graph_linker import GraphLinker

            gl = GraphLinker(db_path=str(self.db_path))
            # Build adjacency dict from linker
            all_nodes: set = set()
            raw_edges: dict = {}
            entry = args.get("entry_module", "")
            frontier = [entry] if entry else []
            visited_build: set = set()
            depth_limit = int(args.get("max_depth", 3)) + 1
            for _ in range(depth_limit):
                next_f = []
                for node in frontier:
                    if node in visited_build:
                        continue
                    visited_build.add(node)
                    all_nodes.add(node)
                    neighbors = gl.get_neighbors(node)
                    raw_edges[node] = [dst for dst, _, _ in neighbors]
                    next_f.extend(dst for dst, _, _ in neighbors if dst not in visited_build)
                frontier = next_f
                if not frontier:
                    break
            result = propagate_cve(
                cve_id=args.get("cve_id", "CVE-UNKNOWN"),
                entry_module=entry,
                graph=raw_edges,
                max_depth=int(args.get("max_depth", 3)),
            )
            return json.dumps(result)
        except Exception as e:
            return json.dumps({"error": str(e)})

    async def handle_graph_ppr(self, args: dict, agent: str, ring: int) -> str:
        try:
            import sys as _s, os as _o

            _ap = str(_o.path.join(_o.path.dirname(__file__)))
            if _ap not in _s.path:
                _s.path.insert(0, _ap)
            from nokido_agent.app.forge_graph_ppr import ppr
            from nokido_agent.app.forge_graph_linker import GraphLinker

            seed = args.get("seed", "")
            # 19/11 : un nom de MODULE (l'entree promise par la description) passe par le graphe d'imports. Le scan AST
            # prend ~2 s : hors de la boucle d'evenements (to_thread). Repli sur les aretes RAG pour un id de fragment.
            import asyncio as _aio
            from nokido_agent.app.forge_graph_ppr import voisinage_module

            _vm = await _aio.to_thread(voisinage_module, seed, 20)
            if _vm.get("top_nodes"):
                return json.dumps(_vm, ensure_ascii=False)
            gl = GraphLinker(db_path=str(self.db_path))
            alpha = float(args.get("alpha", 0.85))
            max_iter = int(args.get("max_iter", 50))
            frontier = [seed]
            visited_build: set = set()
            raw_edges: dict = {}
            for _ in range(int(args.get("depth", 3)) + 1):
                next_f = []
                for node in frontier:
                    if node in visited_build:
                        continue
                    visited_build.add(node)
                    neighbors = gl.get_neighbors(node)
                    raw_edges[node] = [dst for dst, _, _ in neighbors]
                    next_f.extend(dst for dst, _, _ in neighbors if dst not in visited_build)
                frontier = next_f
                if not frontier:
                    break
            scores = ppr(graph=raw_edges, seed=seed, alpha=alpha, max_iter=max_iter)
            top = sorted(scores.items(), key=lambda x: -x[1])[:20]
            rendu = {"seed": seed, "source": "rag_graph_edges", "top_nodes": [{"node": n, "score": s} for n, s in top]}
            if len(top) <= 1:
                # Le germe seul n'est pas une reponse : dire POURQUOI au lieu de le rendre avec un score de 1.0.
                rendu["top_nodes"] = []
                rendu["motif"] = ("aucun voisin : %s ; aucune arete non plus dans rag_graph_edges pour ce germe "
                                  "(cette table attend un id de fragment)"
                                  % (_vm.get("motif") or "germe absent du graphe d'imports"))
            return json.dumps(rendu, ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": str(e)})


import re as _re


def _parse_markdown_tool_call(content: str) -> list:
    """Extract tool_calls from Qwen/local model markdown output.

    Supports:
      ```json\n{"name": "X", "arguments": {...}}\n```
      {"name": "X", "arguments": {...}}   (bare JSON anywhere in content)
    Returns list of OpenAI-style tool_call dicts, or [] if none found.
    """
    if not content:
        return []
    # Strip markdown fences
    m = _re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, _re.DOTALL)
    raw = m.group(1) if m else content.strip()
    # Try to find outermost JSON object
    if not m:
        start = raw.find("{")
        if start == -1:
            return []
        raw = raw[start:]
    try:
        obj = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        # Try extracting first {...} block
        m2 = _re.search(r"\{.*\}", raw, _re.DOTALL)
        if not m2:
            return []
        try:
            obj = json.loads(m2.group(0))
        except (json.JSONDecodeError, ValueError):
            return []
    name = obj.get("name") or obj.get("function", {}).get("name", "")
    args = obj.get("arguments") or obj.get("parameters") or {}
    if not name:
        return []
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except (json.JSONDecodeError, ValueError) as e:
            logger.debug("[markdown_parser] decodage arguments json impossible (%s) | consequence: arguments conserves sous forme de chaine brute", type(e).__name__, exc_info=True)
            pass
    tc_id = f"md_{name}_{int(time.time())}"
    return [
        {
            "id": tc_id,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)},
        }
    ]


_registry: Optional[ToolRegistry] = None


def get_registry() -> ToolRegistry:
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
        # Cold-wedge RCA 2026-07-07 : pre-warm dense au boot du singleton
        # hub (thread daemon race-garde) -> le 1er rag search ne gele plus
        # le hub. Opt-out : LAFORGE_RAG_PREWARM=0.
        if os.environ.get("LAFORGE_RAG_PREWARM", "1") != "0":
            try:
                _registry._dense_refresh_bg()
            except Exception as e:
                logger.debug("[registry_boot] prechauffage cache dense impossible (%s) | consequence: cache RAG non initialise au demarrage, premier appel rag synchrone", type(e).__name__, exc_info=True)
                pass
    return _registry

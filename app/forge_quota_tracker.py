"""
forge_quota_tracker.py - Tracker quota multi-provider unifie
=============================================================

Recolte la metrique de quota/usage par provider depuis 3 sources :
  1. Endpoints API directs (OpenRouter /v1/key, Anthropic, etc.)
  2. Headers HTTP des dernieres reponses (Groq, GitHub Models)
  3. Tables locales (token_usage, provider_scores) pour aggregation

Expose :
  - get_quota(provider) -> dict avec used/limit/reset_at/source
  - get_all_quotas() -> dict {provider: quota_info}
  - record_response_headers(provider, headers) -> persiste rate limit headers
  - record_429(provider, retry_after) -> log un rate limit hit
  - capturer_reponse(provider, reponse|exception|en-tetes) -> capacite OBSERVEE (2026-10-02)
  - capacite_observee(provider) -> restant, reinitialisation, age ; FRAICHE / PERIMEE / INCONNU

Decision : pas de nouvelle table. Reutilise :
  - token_usage : compteur global par provider/agent
  - provider_scores : status (ok|HTTP 429|HTTP 400|cooldown)
  - cache memoire pour les headers HTTP (TTL 5min)

NE LANCE PAS DE REQUETES BLOQUANTES dans l'event loop principal du hub.
Tous les calls externes sont opt-in via fetch_live=True (defaut False).
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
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

logger = logging.getLogger("Nokido.QuotaTracker")

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "RAG" / "embeddings.db"

# Cache memoire des headers HTTP (TTL 5min)
_HEADER_CACHE: dict[str, dict[str, Any]] = {}
_HEADER_LOCK = threading.Lock()
_HEADER_TTL = 300.0  # 5 minutes


def _now_mono() -> float:
    return time.monotonic()


def _gs(k: str) -> str:
    """Secure secret lookup."""
    try:
        from nokido_agent.app.forge_secrets import get_secret

        return get_secret(k) or ""
    except Exception:
        return os.environ.get(k, "")


# =============================================================================
# RECORD : appele par les providers pour ingurgiter les metadata des reponses
# =============================================================================


def record_response_headers(provider: str, headers: dict[str, str]) -> None:
    """Persiste les headers rate-limit en cache memoire.

    Headers attendus (selon provider) :
      - x-ratelimit-remaining-requests
      - x-ratelimit-remaining-tokens
      - x-ratelimit-reset-requests / -tokens
      - retry-after (en secondes)
    """
    if not isinstance(headers, dict):
        try:
            # httpx ou requests Headers
            headers = dict(headers)
        except Exception:
            return

    extracted = {}
    for k, v in headers.items():
        kl = k.lower()
        if kl.startswith("x-ratelimit-") or kl == "retry-after":
            extracted[kl] = v

    if not extracted:
        return

    with _HEADER_LOCK:
        _HEADER_CACHE[provider] = {
            "headers": extracted,
            "captured_at": _now_mono(),
        }
    logger.debug(f"[QuotaTracker] recorded headers for {provider}: {list(extracted.keys())}")


def record_429(provider: str, retry_after: float = 60.0) -> None:
    """Log un rate-limit hit dans provider_scores (status='HTTP 429')."""
    try:
        with sqlite3.connect(str(DB_PATH), timeout=3) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO provider_scores "
                "(provider, agent_id, ttft_ms, grade, status, measured_at, priority) "
                "VALUES (?, ?, 0, 'BLOCKED', ?, datetime('now'), 9)",
                (provider, "tracker", f"HTTP 429 retry_after={retry_after}s"),
            )
    except Exception as e:
        logger.debug(f"[QuotaTracker] record_429 failed: {e}")


# =============================================================================
# FETCH LIVE : interrogation des endpoints quota
# =============================================================================


def _fetch_openrouter() -> dict[str, Any]:
    """Interroge https://openrouter.ai/api/v1/key avec la cle stockee."""
    import urllib.request

    key = _gs("OPENROUTER_API_KEY")
    if not key:
        return {"source": "openrouter_api", "ok": False, "error": "no key"}
    try:
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/key",
            headers={"Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read().decode())["data"]
        return {
            "source": "openrouter_api",
            "ok": True,
            "free_tier": data.get("is_free_tier"),
            "usage_today_usd": data.get("usage_daily"),
            "usage_week_usd": data.get("usage_weekly"),
            "limit_usd": data.get("limit"),
            "limit_remaining_usd": data.get("limit_remaining"),
            "rate_limit": data.get("rate_limit"),
            "raw": data,
        }
    except Exception as e:
        return {"source": "openrouter_api", "ok": False, "error": str(e)[:200]}


def _fetch_gemini_quota_local() -> dict[str, Any]:
    """Pas d'endpoint quota officiel pour Code Assist. On parse ce qui existe :
    - ~/.gemini/state.json (warnings counts)
    - dernieres erreurs jsonl dans %TEMP%/gemini-client-error-*.json
    """
    import glob

    info = {"source": "gemini_local", "ok": True}
    home_gemini = Path.home() / ".gemini"
    google_accounts = home_gemini / "google_accounts.json"
    if google_accounts.exists():
        try:
            data = json.loads(google_accounts.read_text(encoding="utf-8", errors="replace"))
            info["active_account"] = data.get("active")
            info["available_accounts_count"] = len(data.get("old", [])) + (1 if data.get("active") else 0)
        except Exception:
            __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_quota_tracker.py', 173, exc_info=True)

    oauth_creds = home_gemini / "oauth_creds.json"
    info["oauth_creds_present"] = oauth_creds.exists()

    # Dernieres erreurs gemini-client-error
    try:
        errs = sorted(
            glob.glob(r"C:\WINDOWS\TEMP\gemini-client-error-*.json"),
            key=os.path.getmtime,
            reverse=True,
        )[:3]
        if errs:
            recent_errors = []
            for e in errs:
                try:
                    d = json.loads(Path(e).read_text(encoding="utf-8", errors="replace"))
                    msg = (d.get("error") or {}).get("message", "")
                    mt = os.path.getmtime(e)
                    recent_errors.append(
                        {
                            "ts": time.strftime("%Y-%m-%d %H:%M", time.localtime(mt)),
                            "msg": msg[:150],
                        }
                    )
                except Exception:
                    __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_quota_tracker.py', 199, exc_info=True)
            info["recent_errors"] = recent_errors
            # Detecter quota epuise
            if any("quota" in (e.get("msg") or "").lower() for e in recent_errors):
                info["likely_quota_exhausted"] = True
    except Exception:
        __import__("logging").getLogger(__name__).debug("chemin muet journalise (%s:%d)", 'app/forge_quota_tracker.py', 205, exc_info=True)
    return info


def _fetch_groq_local_headers() -> dict[str, Any]:
    """Groq n'a pas d'endpoint quota direct, mais les headers x-ratelimit-*
    capturees en cache nous donnent le state recent."""
    cached = _HEADER_CACHE.get("groq")
    if not cached:
        return {"source": "groq_headers", "ok": False, "error": "no headers cached yet"}
    age = _now_mono() - cached["captured_at"]
    if age > _HEADER_TTL:
        return {"source": "groq_headers", "ok": False, "error": f"headers stale ({age:.0f}s)"}
    h = cached["headers"]
    return {
        "source": "groq_headers",
        "ok": True,
        "remaining_requests": h.get("x-ratelimit-remaining-requests"),
        "remaining_tokens": h.get("x-ratelimit-remaining-tokens"),
        "reset_requests": h.get("x-ratelimit-reset-requests"),
        "reset_tokens": h.get("x-ratelimit-reset-tokens"),
        "headers_age_s": round(age, 1),
    }


# =============================================================================
# AGGREGATION : combine tables locales + cache
# =============================================================================


def _local_usage_today(provider_filter: str = "") -> dict[str, Any]:
    """Aggrege token_usage sur les dernieres 24h par provider."""
    # `token_usage` est un JOURNAL qui suit `sandbox/journaux.switch` ; ce module
    # lit aussi `provider_scores`, qui reste dans la base du RAG. Substituer la
    # constante globale casserait la seconde ; on resout donc le chemin AU SITE
    # de cette requete-ci. Tant que rien n'est pose, c'est la meme base et le
    # comportement est identique.
    try:
        from nokido_agent.app.forge_db_path import journal_path as _jp
        _base = _jp("token_usage")
    except ImportError:  # muet-ok: repli EXPLICITE sur le chemin historique
        _base = str(DB_PATH)
    try:
        with sqlite3.connect(_base, timeout=3) as conn:
            sql = """
                SELECT provider, COUNT(*) as n_calls,
                       SUM(prompt_tokens) as p_tok,
                       SUM(completion_tokens) as c_tok,
                       SUM(total_tokens) as t_tok,
                       SUM(cost_usd) as cost_usd,
                       AVG(latency_ms) as avg_lat_ms,
                       MAX(ts) as last_call
                FROM token_usage
                WHERE ts >= datetime('now', '-1 day')
            """
            params = []
            if provider_filter:
                sql += " AND provider LIKE ?"
                params.append(f"%{provider_filter}%")
            sql += " GROUP BY provider ORDER BY t_tok DESC"
            rows = conn.execute(sql, params).fetchall()
            cols = [d[0] for d in conn.execute(sql + " LIMIT 0", params).description]
            return {"source": "token_usage_24h", "ok": True, "rows": [dict(zip(cols, r)) for r in rows]}
    except Exception as e:
        return {"source": "token_usage_24h", "ok": False, "error": str(e)[:200]}


def _provider_score(provider: str) -> dict[str, Any]:
    """Lit le score le plus recent pour un provider donne."""
    try:
        with sqlite3.connect(str(DB_PATH), timeout=3) as conn:
            row = conn.execute(
                "SELECT ttft_ms, grade, status, measured_at, priority "
                "FROM provider_scores WHERE provider LIKE ? "
                "ORDER BY measured_at DESC LIMIT 1",
                (f"%{provider}%",),
            ).fetchone()
            if not row:
                return {"source": "provider_scores", "ok": False}
            return {
                "source": "provider_scores",
                "ok": True,
                "ttft_ms": row[0],
                "grade": row[1],
                "status": row[2],
                "measured_at": row[3],
                "priority": row[4],
            }
    except Exception as e:
        return {"source": "provider_scores", "ok": False, "error": str(e)[:200]}


# =============================================================================
# API PUBLIQUE
# =============================================================================
# AGY : Quota par modele depuis surfaces_indisponibles.json
# =============================================================================


def _modeles_suivis_agy() -> tuple[str, ...]:
    """Liste de modeles AGY issus de la table forge_palier_effort.

    Cause du ModuleNotFoundError historique (forge_econome.etat_agy -> INCONNU) :
    l'import de repli `from nokido_agent.tools.forge_palier_effort`
    (app/forge_quota_tracker.py:~311) fait appel a un package `nokido_agent`
    inexistant dans ce worktree. Seul `tools.forge_palier_effort` est valide ;
    le repli invalide est supprime.
    """
    try:
        from tools.forge_palier_effort import TABLE, REPLIS
        mods = []
        for pair in TABLE.get("agy", {}).values():
            if pair and pair[0] and pair[0] not in mods:
                mods.append(pair[0])
        for repli_list in REPLIS.get("agy", {}).values():
            for pair in repli_list:
                if pair and pair[0] and pair[0] not in mods:
                    mods.append(pair[0])
        if mods:
            return tuple(mods)
    except Exception as e:  # noqa: BLE001
        import logging as _lg

        _lg.getLogger("Nokido.Quota").warning("table des modeles AGY illisible (%s) : liste par defaut", type(e).__name__)
    return (
        "gemini-3.8-flash-low",
        "gemini-3.8-flash-medium",
        "claude-sonnet-5-5-low",
        "claude-opus-5-5-medium",
    )


#: Duree de validite d'un `ok` : 6 h = INDISPO_DEFAUT_S de l'executeur (meme borne que la reessai d'un quota sans
#: echeance) ; au-dela des fenetres « Resets in ~2h » observees, une reussite ancienne ne prouve plus rien.
OK_TTL_DEFAUT_S = 6 * 3600.0


def _ttl_ok_s() -> float:
    try:
        return float(os.environ.get("LAFORGE_AGY_OK_TTL_S", ""))
    except (TypeError, ValueError):
        return OK_TTL_DEFAUT_S


def _ok_frais(entry: dict, now: float) -> bool:
    """`ok` valide seulement avec un horodatage `marque` lisible et plus jeune que le TTL (sinon : inconnu)."""
    try:
        return 0 <= now - float(entry.get("marque")) < _ttl_ok_s()
    except (TypeError, ValueError):
        return False


# États du quota AGY lus depuis `agy usage --json`.
ETAT_AGY_VRAI = "VRAI"   # quota disponible (remaining_fraction > 0)
ETAT_AGY_FAUX = "FAUX"   # epuise (remaining_fraction == 0 sur un bucket lu)
ETAT_AGY_ILLISIBLE = "ILLISIBLE"  # donnees corrompues ou manquantes


def _normaliser_remaining_fraction(valeur: Any) -> float | str:
    """Normalise remaining_fraction d'un bucket AGY.

    - entier 0 ou 1 -> 0.0 / 1.0
    - flottant dans [0, 1] -> tel quel
    - tout le reste (entier hors borne, hors [0,1], string, bool, absent) -> ILLISIBLE
    Jamais 0 ni 1 inventes.
    """
    if isinstance(valeur, bool):
        return ETAT_AGY_ILLISIBLE
    if isinstance(valeur, int):
        if valeur == 0 or valeur == 1:
            return float(valeur)
        return ETAT_AGY_ILLISIBLE
    if isinstance(valeur, float):
        return valeur if 0.0 <= valeur <= 1.0 else ETAT_AGY_ILLISIBLE
    return ETAT_AGY_ILLISIBLE


def lire_agy_usage(doc: dict, maintenant: float) -> dict:
    """Fonction pure : parse la sortie JSON d'`agy usage --json` par groupe et par bucket.

    Accepte `doc: dict` et `maintenant: float`. Ne conserve aucune adresse e-mail.
    Rend :
      {
        "groupes": [{"name": str, "buckets": int}, ...],
        "buckets": [
          {
            "groupe": str,
            "bucket_id": str|"ILLISIBLE",
            "window": str|"ILLISIBLE",
            "remaining_fraction": float|"ILLISIBLE",
            "reset_time": str|"ILLISIBLE",
            "observed_at": str,  # ISO 8601 (UTC)
            "version_cli": str|"ILLISIBLE",
            "etat": "VRAI"|"FAUX"|"ILLISIBLE",
          }, ...
        ],
      }

    Tout champ absent ou de type inattendu -> ILLISIBLE pour ce bucket, jamais 0 ni 1 inventes.
    `observed_at` vient du SEUL champ `doc["observed_at"]` (horodatage de capture, pose par qui lance
    `agy usage --json`) : absent ou invalide -> ILLISIBLE, jamais `maintenant` (13/12 : `agy usage --json` ne porte
    pas d'horodatage ; le remplacer par l'heure de lecture faisait passer pour frais un releve de n'importe quel age).
    """
    maintenant = float(maintenant) if isinstance(maintenant, (int, float)) and not isinstance(maintenant, bool) else time.time()

    if not isinstance(doc, dict):
        return {"groupes": [], "buckets": [], "etat": ETAT_AGY_ILLISIBLE}

    command = doc.get("command")
    data = command.get("data") if isinstance(command, dict) else None
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, list):
        return {"groupes": [], "buckets": [], "etat": ETAT_AGY_ILLISIBLE}

    observed_brut = doc.get("observed_at")
    if isinstance(observed_brut, (int, float)) and not isinstance(observed_brut, bool) and observed_brut > 0:
        observed_at = datetime.utcfromtimestamp(float(observed_brut)).isoformat()
    else:
        observed_at = ETAT_AGY_ILLISIBLE

    groupes = []
    buckets = []

    for groupe in groups:
        if not isinstance(groupe, dict):
            continue
        nom_groupe = groupe.get("name")
        liste_buckets = groupe.get("buckets")
        if not isinstance(liste_buckets, list):
            continue
        groupes.append({"name": nom_groupe, "buckets": len(liste_buckets)})

        for bucket in liste_buckets:
            buckets.append(_lire_bucket_agy(bucket, nom_groupe, observed_at))

    # Etat racine agrege : FAUX si au moins un bucket epuise, ILLISIBLE si au moins
    # un bucket illisible (et aucun epuise), VRAI si tous disponibles, sinon ILLISIBLE.
    etats = [b.get("etat") for b in buckets]
    if any(e == ETAT_AGY_FAUX for e in etats):
        etat_racine = ETAT_AGY_FAUX
    elif any(e == ETAT_AGY_ILLISIBLE for e in etats):
        etat_racine = ETAT_AGY_ILLISIBLE
    elif etats:
        etat_racine = ETAT_AGY_VRAI
    else:
        etat_racine = ETAT_AGY_ILLISIBLE

    return {"groupes": groupes, "buckets": buckets, "observed_at": observed_at, "etat": etat_racine}


def _lire_bucket_agy(bucket: Any, groupe: str | None, observed_at: str) -> dict:
    """Parse un bucket unique. Champ absent/type inattendu -> ILLISIBLE pour ce bucket."""
    if not isinstance(bucket, dict):
        return {
            "groupe": groupe,
            "bucket_id": ETAT_AGY_ILLISIBLE,
            "window": ETAT_AGY_ILLISIBLE,
            "remaining_fraction": ETAT_AGY_ILLISIBLE,
            "reset_time": ETAT_AGY_ILLISIBLE,
            "observed_at": observed_at,
            "version_cli": ETAT_AGY_ILLISIBLE,
            "etat": ETAT_AGY_ILLISIBLE,
        }

    bucket_id = bucket.get("id")
    if not isinstance(bucket_id, str):
        bucket_id = ETAT_AGY_ILLISIBLE
    window = bucket.get("window")
    if not isinstance(window, str):
        window = ETAT_AGY_ILLISIBLE
    reset_time = bucket.get("reset_time")
    if not isinstance(reset_time, str):
        reset_time = ETAT_AGY_ILLISIBLE

    remaining = _normaliser_remaining_fraction(bucket.get("remaining_fraction"))

    version_cli = bucket.get("version_cli")
    if not isinstance(version_cli, str):
        version_cli = ETAT_AGY_ILLISIBLE

    if remaining is ETAT_AGY_ILLISIBLE:
        etat = ETAT_AGY_ILLISIBLE
    elif remaining == 0.0:
        etat = ETAT_AGY_FAUX
    else:
        etat = ETAT_AGY_VRAI

    return {
        "groupe": groupe,
        "bucket_id": bucket_id,
        "window": window,
        "remaining_fraction": remaining,
        "reset_time": reset_time,
        "observed_at": observed_at,
        "version_cli": version_cli,
        "etat": etat,
    }


def _famille_bucket_agy(bucket_id: Any) -> str | None:
    """Famille de modeles couverte par un bucket `agy usage` : 'gemini-*' -> gemini, '3p-*' -> tiers (Claude, GPT).
    Identifiant inconnu -> None (le bucket ne parle d'aucun modele, jamais de tous)."""
    if not isinstance(bucket_id, str):
        return None
    b = bucket_id.lower()
    if b.startswith("gemini"):
        return "gemini"
    if b.startswith("3p"):
        return "tiers"
    return None


def _famille_modele_agy(modele: str) -> str:
    return "gemini" if str(modele).lower().startswith("gemini") else "tiers"


def _statut_famille(etats: list) -> str:
    """Liste BLANCHE : 'ok' seulement si au moins un bucket lu et tous VRAI ; un FAUX -> quota_reached ;
    sinon (aucun bucket, ou un ILLISIBLE) -> inconnu / illisible."""
    if any(e == ETAT_AGY_FAUX for e in etats):
        return "quota_reached"
    if not etats:
        return "inconnu"
    if all(e == ETAT_AGY_VRAI for e in etats):
        return "ok"
    return "illisible"


def _fetch_agy_models_quota(doc_usage: dict | None = None, maintenant: float | None = None,
                            indispo_file: Path | None = None) -> dict[str, Any]:
    """Lit l'etat de quota des modeles AGY.

    Prioritaire : un releve frais d'`agy usage --json` (doc_usage) lu par
    `lire_agy_usage` (fraicheur bornee par _ttl_ok_s ; releve perime = INCONNU,
    on retombe alors sur le registre). Sinon : surfaces_indisponibles.json.
    Liste BLANCHE des modeles suivis issue de la table.
    Rend:
      - 'quota_reached' si une indisponibilite non expiree est prouvee en registre ou
        si un bucket du releve est epuise (remaining_fraction == 0).
      - 'ok' UNIQUEMENT si une preuve explicite de validite existe (releve frais avec
        buckets disponibles, ou entry.status == 'ok' frais en registre).
      - 'illisible' si le doc est invalide/corrompu ou le registre est illisible.
      - 'inconnu' si aucune marque n'existe (absence de preuve != ok).
    """
    now = (
        float(maintenant)
        if isinstance(maintenant, (int, float)) and not isinstance(maintenant, bool)
        else time.time()
    )

    # --- Releve frais d'`agy usage --json` (contrat adaptateur quota AGY reel) ---
    if doc_usage is not None:
        releve = lire_agy_usage(doc_usage, now)
        if releve.get("etat") == ETAT_AGY_ILLISIBLE:
            return {m: {"status": "illisible"} for m in _modeles_suivis_agy()}
        observed_iso = releve.get("observed_at", "")
        try:
            observed = datetime.fromisoformat(str(observed_iso)).replace(tzinfo=timezone.utc).timestamp()
        except (TypeError, ValueError):
            observed = None  # horodatage de capture ILLISIBLE : jamais frais (13/12)
        if observed is not None and 0 <= now - observed < _ttl_ok_s():
            par_famille: dict[str, list] = {"gemini": [], "tiers": []}
            for b in releve.get("buckets", []):
                fam = _famille_bucket_agy(b.get("bucket_id"))
                if fam is not None:
                    par_famille[fam].append(b.get("etat"))
            return {m: {"status": _statut_famille(par_famille[_famille_modele_agy(m)]), "source": "agy_usage"}
                    for m in _modeles_suivis_agy()}
        # releve perime ou non horodate : INCONNU pour cette source, on retombe sur le registre ci-dessous.

    indispo_file = indispo_file if indispo_file is not None else ROOT / "sandbox" / "surfaces_indisponibles.json"
    data = None
    illisible = False
    if indispo_file.exists():
        try:
            content = indispo_file.read_text(encoding="utf-8", errors="replace")
            data = json.loads(content)
            if not isinstance(data, dict):
                illisible = True
                data = {}
        except Exception:
            illisible = True
            data = {}
    else:
        data = {}

    modeles = _modeles_suivis_agy()
    now = time.time()
    out = {}
    for m in modeles:
        if illisible:
            out[m] = {"status": "illisible"}
            continue

        entry = data.get(f"AGY:{m.upper()}") or data.get(m.upper())
        if entry and isinstance(entry, dict):
            try:
                jusqu_a_raw = entry.get("jusqu_a", 0)
                jusqu_a = float(jusqu_a_raw)
            except (TypeError, ValueError):
                out[m] = {"status": "illisible"}
                continue
            if now < jusqu_a:
                resets_in = max(0, int(jusqu_a - now))
                h = resets_in // 3600
                m_rem = (resets_in % 3600) // 60
                s_rem = resets_in % 60
                resets_str = f"{h}h{m_rem:02d}m{s_rem:02d}s" if h else f"{m_rem}m{s_rem:02d}s"
                out[m] = {
                    "status": "quota_reached",
                    "jusqu_a": jusqu_a,
                    "resets_in_s": resets_in,
                    "resets_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(jusqu_a)),
                    "resets_in": resets_str,
                    "motif": entry.get("motif", ""),
                }
            elif entry.get("status") == "ok" and _ok_frais(entry, now):
                out[m] = {"status": "ok", "marque": entry.get("marque")}
            else:
                out[m] = {"status": "inconnu"}
        else:
            out[m] = {"status": "inconnu"}
    return out


# 26/11 (owner, technique « opencode_quota_monitor », mode poll) : quotas lus par GET a 0 token. Cles au coffre
# (_gs -> forge_secrets), jamais auth.json/opencode.json. Trois etats ; UNKNOWN n'est ni OK ni EPUISE.
# NR : tests/nr/test_quota_get_zero_token_nr.py. OpenRouter reste servi par _fetch_openrouter.
ETAT_OK, ETAT_EPUISE, ETAT_UNKNOWN = "OK", "EPUISE", "UNKNOWN"
_ENDPOINTS_GET: dict[str, tuple[str, tuple[str, ...]]] = {
    "opencode": ("https://opencode.ai/zen/go/v1/usage", ("OPENCODE_API_KEY",)),
    "mammouth": ("https://api.mammouth.ai/key/info", ("MAMMOUTH_API_TOKEN",)),
    "zai": ("https://api.z.ai/api/monitor/usage/quota/limit", ("ZAI_API_KEY", "ZHIPU_API_KEY")),
    "deepseek": ("https://api.deepseek.com/user/balance", ("DEEPSEEK_API_KEY",)),
    "kimi_coding": ("https://api.kimi.com/coding/v1/usages", ("KIMI_API_KEY", "MOONSHOT_API_KEY")),
    "minimax": ("https://www.minimaxi.com/v1/api/openplatform/coding_plan/remains", ("MINIMAX_API_KEY",)),
}


def _caviarder(objet: Any, cle: str) -> Any:
    """Une reponse peut ECHOIR la cle (label, key_hint) : retrait EXACT de la cle connue (garanti), puis le
    redacteur commun `forge_semantic_firewall.redact_text` (motifs de secrets) ; son mapping des valeurs d'origine
    est jete, jamais rendu. JSON casse par la redaction -> texte redacte."""
    texte = json.dumps(objet, ensure_ascii=False)
    if cle:
        texte = texte.replace(cle, "[CAVIARDE]")
        if len(cle) >= 16:
            texte = texte.replace(cle[:12], "[CAVIARDE]")
    try:
        try:
            from nokido_agent.app.forge_semantic_firewall import redact_text
        except ImportError:
            from forge_semantic_firewall import redact_text
        texte, _ = redact_text(texte)
    except Exception as exc:  # noqa: BLE001 - la cle connue est deja retiree ; le motif generique manque, on le DIT
        logging.getLogger(__name__).debug("[quota_get] redact_text indisponible (%s) : retrait exact seul",
                                          type(exc).__name__)
    try:
        return json.loads(texte)
    except ValueError:
        return texte


def fetch_quota_get(fournisseur: str, *, _ouvrir=None, timeout: float = 10.0) -> dict[str, Any]:
    """Quota d'un fournisseur par son endpoint GET (0 token). etat = OK | EPUISE | UNKNOWN.

    EPUISE seulement PROUVE (402/429, ou deepseek `is_available: false`) ; cle absente, 401/403, reseau, JSON
    illisible -> UNKNOWN. Aucune cle ni URL complete dans le resultat ; `_ouvrir` = urlopen (injecte par les NR)."""
    import urllib.error
    import urllib.request

    base: dict[str, Any] = {"source": "quota_get", "fournisseur": fournisseur, "ok": False}
    spec = _ENDPOINTS_GET.get(fournisseur)
    if spec is None:
        return {**base, "etat": ETAT_UNKNOWN, "error": "fournisseur sans endpoint GET"}
    url, noms = spec
    cle = next((v for v in (_gs(n) for n in noms) if v), "")
    if not cle:
        return {**base, "etat": ETAT_UNKNOWN, "error": "cle absente du coffre (%s)" % "|".join(noms)}
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + cle, "Accept": "application/json",
                                               "User-Agent": "nokido-quota/1"})
    ouvrir = _ouvrir or urllib.request.urlopen
    try:
        with ouvrir(req, timeout=min(float(timeout), 10.0)) as r:
            code = int(getattr(r, "status", 200) or 200)
            corps = r.read(65536).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code in (402, 429):
            return {**base, "etat": ETAT_EPUISE, "http": e.code}
        return {**base, "etat": ETAT_UNKNOWN, "http": e.code, "error": "HTTP %d" % e.code}
    except Exception as e:  # noqa: BLE001 - reseau/timeout : UNKNOWN nomme, jamais le message (il peut porter l'URL)
        return {**base, "etat": ETAT_UNKNOWN, "error": type(e).__name__}
    try:
        data = json.loads(corps)
    except ValueError:
        return {**base, "etat": ETAT_UNKNOWN, "http": code, "error": "JSON illisible"}
    data = _caviarder(data, cle)
    if fournisseur == "deepseek" and isinstance(data, dict) and data.get("is_available") is False:
        return {**base, "etat": ETAT_EPUISE, "http": code, "raw": data}
    return {**base, "ok": True, "etat": ETAT_OK, "http": code, "raw": data}


def _mesure_otel_claude(fetch_live: bool) -> dict[str, Any]:
    """Jetons mesures des surfaces Claude Code (jour UTC). Appel HTTP : seulement si fetch_live."""
    if not fetch_live:
        return {"etat": "ILLISIBLE", "raison": "non interroge (fetch_live=False)"}
    try:
        from nokido_agent.tools import forge_claude_otel

        return forge_claude_otel.mesurer_jour()
    except Exception as e:  # noqa: BLE001 - observateur illisible : dit, jamais 0
        return {"etat": "ILLISIBLE", "raison": type(e).__name__}


def get_quota(provider: str, fetch_live: bool = False) -> dict[str, Any]:
    """Retourne l'etat quota d'un provider.

    Args:
      provider: 'openrouter' | 'gemini' | 'gemini_cli' | 'groq' | 'claude' | 'kimi' | ...
      fetch_live: si True, interroge les endpoints HTTP (peut bloquer 5s).
                  Defaut False -> seulement cache + DB locale.
    """
    p = provider.lower()
    out = {
        "provider": p,
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "live": {},  # source endpoints HTTP
        "headers": {},  # source cache headers
        "local_24h": {},  # source token_usage
        "score": {},  # source provider_scores
    }
    # Tables locales (toujours)
    out["local_24h"] = _local_usage_today(provider_filter=p)
    out["score"] = _provider_score(provider=p)

    if p in ("agy", "antigravity"):
        out["models"] = _fetch_agy_models_quota()
        epuises = [m for m, minfo in out["models"].items() if minfo.get("status") == "quota_reached"]
        illisibles = [m for m, minfo in out["models"].items() if minfo.get("status") == "illisible"]
        ok_models = [m for m, minfo in out["models"].items() if minfo.get("status") == "ok"]
        if epuises:
            out["agy_status"] = {"status": f"quota_reached ({len(epuises)}/{len(out['models'])})", "ok": False}
        elif illisibles:
            out["agy_status"] = {"status": "illisible", "ok": False}
        elif ok_models:
            out["agy_status"] = {"status": "ok", "ok": True}
        else:
            out["agy_status"] = {"status": "inconnu", "ok": False}

    # Observateur MESURE (OTel), a cote de l'estimation `local_24h`, jamais a sa place.
    if p == "claude":
        out["mesure_otel"] = _mesure_otel_claude(fetch_live)

    # Cache headers HTTP
    cached = _HEADER_CACHE.get(p)
    if cached:
        age = _now_mono() - cached["captured_at"]
        if age <= _HEADER_TTL:
            out["headers"] = {
                "ok": True,
                "age_s": round(age, 1),
                "data": cached["headers"],
            }

    if fetch_live:
        if p in ("openrouter", "kimi", "kimi_think", "claude", "glm", "glm5"):
            # tous via OpenRouter
            out["live"] = _fetch_openrouter()
        elif p in ("gemini", "gemini_cli"):
            out["live"] = _fetch_gemini_quota_local()
        elif p == "groq":
            out["live"] = _fetch_groq_local_headers()
        elif p in ("agy", "antigravity"):
            out["live"] = {"source": "surfaces_indisponibles", "ok": True, "models": _fetch_agy_models_quota()}
        elif p in _ENDPOINTS_GET:
            out["live"] = fetch_quota_get(p)
        else:
            out["live"] = {"source": "none", "ok": False, "error": f"no live endpoint for {p}"}

    return out


def get_all_quotas(fetch_live: bool = False) -> dict[str, Any]:
    """Etat consolide de tous les providers connus."""
    providers = [
        "openrouter",
        "gemini",
        "gemini_cli",
        "groq",
        "claude",
        "kimi",
        "glm",
        "mistral",
        "perplexity",
        "ollama",
        "deepseek",
        "agy",
    ]
    out = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "providers": {}}
    for p in providers:
        try:
            out["providers"][p] = get_quota(p, fetch_live=fetch_live)
        except Exception as e:
            out["providers"][p] = {"error": str(e)[:200]}
    return out


NON_MESURABLE = "non mesurable"


def _quota_restant(live: dict[str, Any]) -> dict[str, Any]:
    """Quota restant lu dans `live` ; sinon « non mesurable » + raison (jamais un 0 invente)."""
    if live.get("ok"):
        for champ in ("limit_remaining_usd", "remaining_requests", "remaining_tokens"):
            if live.get(champ) is not None:
                return {"mesurable": True, "champ": champ, "valeur": live[champ]}
    raison = live.get("error") or ("live non interroge" if not live else "aucun champ de quota expose")
    return {"mesurable": False, "valeur": NON_MESURABLE, "raison": raison}


def census_providers(fetch_live: bool = False) -> dict[str, Any]:
    """Census vivant par provider : appels, latence (token_usage 24h), quota restant si mesurable.

    Erreurs : `token_usage` (app/forge_token_monitor.py:389) n'a pas de colonne d'erreur ->
    « non mesurable » avec raison, jamais 0.
    """
    data = get_all_quotas(fetch_live=fetch_live)
    rows_out = []
    for prov, info in data["providers"].items():
        if "error" in info and "local_24h" not in info:
            rows_out.append({"provider": prov, "appels": None, "erreurs": NON_MESURABLE,
                             "latence_ms": None, "quota": {"mesurable": False, "valeur": NON_MESURABLE,
                                                           "raison": info["error"]}})
            continue
        local = info.get("local_24h", {})
        rows = local.get("rows", []) if local.get("ok") else []
        n = sum(r.get("n_calls") or 0 for r in rows)
        lat = [(r.get("avg_lat_ms"), r.get("n_calls") or 0) for r in rows if r.get("avg_lat_ms")]
        poids = sum(c for _, c in lat)
        latence = round(sum(a * c for a, c in lat) / poids, 1) if poids else None
        rows_out.append({
            "provider": prov,
            "appels": n if local.get("ok") else None,
            "erreurs": NON_MESURABLE,
            "erreurs_raison": "token_usage sans colonne d'erreur",
            "latence_ms": latence,
            "quota": _quota_restant(info.get("live", {})),
            "source": local.get("source"),
        })
    return {"ts": data["ts"], "providers": rows_out}


def quota_summary_text(fetch_live: bool = False) -> str:
    """Resume lisible pour TUI / logs."""
    data = get_all_quotas(fetch_live=fetch_live)
    lines = [f"Quota snapshot @ {data['ts']}"]
    for prov, info in data["providers"].items():
        local = info.get("local_24h", {})
        score = info.get("score", {})
        rows_24h = local.get("rows", [])
        n_calls = sum(r.get("n_calls", 0) or 0 for r in rows_24h)
        t_tok = sum(r.get("t_tok", 0) or 0 for r in rows_24h)
        cost = sum(r.get("cost_usd", 0) or 0 for r in rows_24h)
        status = score.get("status", "unknown")
        line = f"  {prov:14s}  24h: {n_calls:>4d}c {t_tok:>7d}tok  ${cost:>5.2f}  status={status}"
        live = info.get("live", {})
        if live.get("ok"):
            if "limit_remaining_usd" in live:
                line += f"  remaining=${live['limit_remaining_usd']}"
            elif "active_account" in live:
                line += f"  account={live['active_account']}"
        lines.append(line)
        otel = info.get("mesure_otel")
        if otel:
            if otel.get("etat") == "MESURE":
                if not otel.get("complet", True):
                    lines.append(f"    - mesure OTel PARTIELLE : {otel.get('spans_illisibles')} span(s) illisible(s)")
                for l in otel["lignes"]:
                    lines.append(f"    - mesure OTel {l['jour_utc']} {l['surface']} {l['modele']}: "
                                 f"entree={l['entree_totale']} (cache lu={l['cache_lecture']}, "
                                 f"ecrit={l['cache_creation']}) sortie={l['sortie']}")
            else:
                lines.append(f"    - mesure OTel ILLISIBLE ({otel.get('raison')})")
        models = info.get("models")
        if models:
            for m_name, m_info in models.items():
                m_st = m_info.get("status", "inconnu")
                if m_st == "quota_reached":
                    lines.append(f"    - {m_name:24s}  status=quota_reached  resets in {m_info.get('resets_in')} ({m_info.get('resets_at')})")
                elif m_st == "illisible":
                    lines.append(f"    - {m_name:24s}  status=illisible")
                elif m_st == "ok":
                    lines.append(f"    - {m_name:24s}  status=ok")
                else:
                    lines.append(f"    - {m_name:24s}  status=inconnu")
    return "\n".join(lines)


# =============================================================================
# CAPACITE OBSERVEE (bb:p2_capacite_fournisseur_observee_0925, retenu le 25/09)
# =============================================================================
# Les fournisseurs compatibles OpenAI (Groq en tete) disent dans CHAQUE reponse ce qui
# reste : x-ratelimit-remaining-tokens / -requests, et quand ca se recharge. Le routeur
# les recevait deja -- litellm les range dans `reponse._hidden_params["additional_headers"]`
# (forme OpenAI + `llm_provider-<en-tete>` brut), et une erreur 429 les porte dans
# `exception.response.headers` -- et personne ne les lisait : `record_response_headers`
# n'avait AUCUN appelant. La capacite se DEDUISAIT des 429, c'est-a-dire trop tard.
#
# Observation seule : le routage ne change pas. Trois etats par champ, jamais deux :
# CONNU (lu et bien forme), INCONNU (en-tete absent), MAL_FORME (present mais illisible ;
# la valeur brute est gardee). Une mesure trop vieille, ou dont la reinitialisation est
# PASSEE (le compteur s'est recharge depuis), est PERIMEE -- jamais presentee comme actuelle.
# Liste BLANCHE de cles (x-ratelimit-*, retry-after) : aucun autre en-tete, donc aucune
# cle d'API, ne peut etre stocke.
CAPACITE_DIR = ROOT / "sandbox" / "capacite_fournisseurs"
PEREMPTION_S = float(os.environ.get("LAFORGE_CAPACITE_PEREMPTION_S", "300"))
CONNU, INCONNU, MAL_FORME = "CONNU", "INCONNU", "MAL_FORME"
FRAICHE, PERIMEE = "FRAICHE", "PERIMEE"
_CHAMPS = {
    "restant_requetes": "x-ratelimit-remaining-requests",
    "restant_tokens": "x-ratelimit-remaining-tokens",
    "limite_requetes": "x-ratelimit-limit-requests",
    "limite_tokens": "x-ratelimit-limit-tokens",
}
_RESETS = {"reinit_requetes": "x-ratelimit-reset-requests",
           "reinit_tokens": "x-ratelimit-reset-tokens", "retry_after": "retry-after"}


def _slug(provider: str) -> str:
    import re
    return re.sub(r"[^a-z0-9_.-]+", "_", str(provider or "").lower())[:64] or "inconnu"


def extraire_entetes(source) -> dict:
    """En-tetes de limite d'une reponse litellm, d'une exception HTTP ou d'un dict d'en-tetes.

    Cles en minuscules, prefixe `llm_provider-` retire ; liste blanche x-ratelimit-* et
    retry-after. Rend {} si rien n'est lisible (jamais d'exception)."""
    brut = None
    try:
        hp = getattr(source, "_hidden_params", None)
        if isinstance(hp, dict):
            brut = hp.get("additional_headers")
        if brut is None:
            rep = getattr(source, "response", None)
            brut = getattr(rep, "headers", None)
        if brut is None and hasattr(source, "items"):
            brut = source
        items = dict(brut).items() if brut is not None else ()
    except Exception:  # noqa: BLE001 - muet-ok : une reponse sans en-tetes lisibles n'en a pas
        return {}
    out = {}
    for k, v in items:
        kl = str(k).lower()
        if kl.startswith("llm_provider-"):
            kl = kl[len("llm_provider-"):]
        if (kl.startswith("x-ratelimit-") or kl == "retry-after") and kl not in out:
            out[kl] = str(v)[:64]
    return out


def capturer_reponse(provider: str, source, maintenant: float | None = None) -> dict:
    """Capte la capacite annoncee par une reponse (ou une erreur) du fournisseur.

    Observation seule, ne leve JAMAIS : un capteur ne fait pas echouer un appel LLM.
    Sans en-tete de limite, rien n'est ecrit (la derniere capture vieillit et sera dite
    PERIMEE ; un fournisseur jamais capte reste INCONNU)."""
    try:
        h = extraire_entetes(source)
        if not h:
            return {"ok": True, "capte": False, "raison": "aucun en-tete de limite"}
        record_response_headers(provider, h)  # cache memoire existant (get_quota)
        t = time.time() if maintenant is None else float(maintenant)
        rec = {"provider": provider, "capture_le": t, "entetes": h,
               "erreur": isinstance(source, BaseException)}
        CAPACITE_DIR.mkdir(parents=True, exist_ok=True)
        f = CAPACITE_DIR / ("%s.json" % _slug(provider))
        tmp = f.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        os.replace(tmp, f)
        return {"ok": True, "capte": True, "entetes": sorted(h)}
    except Exception as e:  # noqa: BLE001 - le capteur se tait par construction, mais le DIT
        logger.debug("[QuotaTracker] capacite non captee pour %s (%s)", provider, type(e).__name__)
        return {"ok": False, "capte": False, "raison": "%s: %s" % (type(e).__name__, str(e)[:80])}


def _duree_s(v: str):
    """Duree en secondes depuis « 6m0s », « 1m30.5s », « 2.1s », « 120ms », « 1h2m » ou « 30 »."""
    import re
    v = (v or "").strip().lower()
    try:
        return float(v)
    except ValueError:  # muet-ok : pas un nombre nu, on essaie la forme « 1m30s »
        pass
    morceaux = re.findall(r"(\d+(?:\.\d+)?)(ms|h|m|s)", v)
    if not morceaux or "".join(n + u for n, u in morceaux) != v:
        return None
    facteur = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}
    return sum(float(n) * facteur[u] for n, u in morceaux)


def capacite_observee(provider: str, maintenant: float | None = None) -> dict:
    """Restant, reinitialisation et age de la derniere capture. FRAICHE / PERIMEE / INCONNU."""
    t = time.time() if maintenant is None else float(maintenant)
    f = CAPACITE_DIR / ("%s.json" % _slug(provider))
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
        capture = float(rec["capture_le"])
        h = dict(rec.get("entetes") or {})
    except FileNotFoundError:
        return {"provider": provider, "etat": INCONNU, "raison": "aucune capture pour ce fournisseur"}
    except Exception as e:  # noqa: BLE001 - capture illisible : INCONNU, dit
        return {"provider": provider, "etat": INCONNU,
                "raison": "capture illisible (%s)" % type(e).__name__}
    age = max(0.0, t - capture)
    champs, reinit = {}, {}
    for nom, cle in _CHAMPS.items():
        if cle not in h:
            champs[nom] = {"etat": INCONNU}
            continue
        try:
            champs[nom] = {"etat": CONNU, "valeur": int(float(h[cle]))}
        except ValueError:
            champs[nom] = {"etat": MAL_FORME, "brut": h[cle]}
    for nom, cle in _RESETS.items():
        if cle not in h:
            reinit[nom] = {"etat": INCONNU}
            continue
        d = _duree_s(h[cle])
        reinit[nom] = ({"etat": MAL_FORME, "brut": h[cle]} if d is None else
                       {"etat": CONNU, "dans_s": round(max(0.0, d - age), 3),
                        "a": round(capture + d, 3)})
    connus = [c for c in champs.values() if c["etat"] == CONNU]
    passes = [r for r in reinit.values() if r["etat"] == CONNU and r["a"] <= t]
    if not connus:
        etat, raison = INCONNU, "aucun compteur restant lisible dans la capture"
    elif age > PEREMPTION_S:
        etat, raison = PERIMEE, "capture vieille de %.0f s (> %.0f s)" % (age, PEREMPTION_S)
    elif passes:
        etat, raison = PERIMEE, "une reinitialisation est passee depuis la capture"
    else:
        etat, raison = FRAICHE, ""
    return {"provider": provider, "etat": etat, "raison": raison, "age_s": round(age, 1),
            "capture_sur_erreur": bool(rec.get("erreur")), "compteurs": champs,
            "reinitialisation": reinit}


# =============================================================================
# CONSOMMATION PAR SLOT (07/11) : lecture pour le futur plafond par slot
# =============================================================================
# Les lignes viennent des proxys API (`forge_llm_format_bridge.tracer_appel_slot`), ecrites par le recorder
# canonique dans `token_usage` : agent_id = agent du slot, session_id = tache (UNKNOWN si le jeton n'en porte pas),
# source = SOURCE_SLOT. Pas de nouvelle table ni de second registre. `INDEXED BY` FORCE l'index pose par
# `forge_token_monitor.migrer` : s'il manque, la requete ECHOUE (ok False, dit) au lieu de balayer la table.

SOURCE_SLOT = "proxy_slot"
_SQL_SLOT = (
    "SELECT COUNT(*), SUM(prompt_tokens), SUM(completion_tokens),"
    " SUM(CASE WHEN prompt_tokens IS NULL OR completion_tokens IS NULL THEN 1 ELSE 0 END),"
    " SUM(cost_usd), SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END)"
    " FROM token_usage INDEXED BY idx_token_usage_slot"
    " WHERE source = ? AND agent_id = ? AND ts >= ? AND ts <= ?"
)


def _base_slot(base: str | None) -> str:
    if base:
        return str(base)
    from nokido_agent.app import forge_token_monitor as _tm  # meme base que l'ecrivain, resolue a chaque appel

    return str(_tm.DB)


def _ts_utc(t: float) -> str:
    # Meme forme que le defaut `datetime('now')` de la colonne `ts` (UTC, texte triable).
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t))


def _connexion_lecture(base: str) -> sqlite3.Connection:
    # Lecture seule : une base absente est une ERREUR dite, jamais une base vide creee en silence.
    return sqlite3.connect(Path(base).resolve().as_uri() + "?mode=ro", uri=True, timeout=3)


def consommation_slot(agent: str, tache: str | None = None, fenetre_s: float = 86400.0,
                      maintenant: float | None = None, base: str | None = None) -> dict[str, Any]:
    """Consommation d'un slot (agent, tache optionnelle) sur [maintenant - fenetre_s, maintenant].

    Rend appels, jetons entree/sortie (sommes des lignes mesurees ; `appels_jetons_inconnus` compte les autres),
    `cout_connu_usd`, `appels_cout_inconnu`, et `cout_usd` : un nombre SEULEMENT si tous les couts sont connus,
    sinon "UNKNOWN" -- jamais 0 ni une somme partielle presentee comme totale. Jetons = estimation du pont
    (len/4) tant que le hub ne remonte pas l'usage reel.
    """
    t = time.time() if maintenant is None else float(maintenant)
    agent_n = str(agent or "").upper()
    debut, fin = _ts_utc(t - float(fenetre_s)), _ts_utc(t)
    res: dict[str, Any] = {"agent": agent_n, "tache": tache, "debut_utc": debut, "fin_utc": fin}
    sql, params = _SQL_SLOT, [SOURCE_SLOT, agent_n, debut, fin]
    if tache is not None:
        sql += " AND session_id = ?"
        params.append(tache)
    try:
        conn = _connexion_lecture(_base_slot(base))
        try:
            n, p_tok, c_tok, n_tok_inc, cout, n_cout_inc = conn.execute(sql, params).fetchone()
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001 - base/index absent ou illisible : ok False, cause dite
        res.update({"ok": False, "erreur": "%s: %s" % (type(e).__name__, str(e)[:160])})
        return res
    n, n_cout_inc = int(n or 0), int(n_cout_inc or 0)
    cout_connu = float(cout or 0.0)
    res.update({
        "ok": True,
        "appels": n,
        "jetons_entree": int(p_tok or 0),
        "jetons_sortie": int(c_tok or 0),
        "appels_jetons_inconnus": int(n_tok_inc or 0),
        "cout_connu_usd": cout_connu,
        "appels_cout_inconnu": n_cout_inc,
        "cout_usd": "UNKNOWN" if n_cout_inc else cout_connu,
    })
    return res


def admission_slot(agent: str, etat_quota: str = "inconnu", plafond_appels: int | None = None,
                   fenetre_s: float = 3600.0, base: str | None = None) -> dict[str, Any]:
    """Admission d'un slot : ADMIS / REFUSE / INCONNU (l'inconnu ne fabrique ni admission ni refus).

    `etat_quota` = etat mesure de la surface (ex. `_fetch_agy_models_quota` : ok | quota_reached | autre = inconnu).
    `second_slot_soutenable` : True/False SEULEMENT si quota ok, consommation lisible ET `plafond_appels`
    (appels/fenetre) fourni ; la conso doit laisser de la place pour un 2e slot (appels*2 <= plafond) ; sinon "UNKNOWN".
    """
    conso = consommation_slot(agent, fenetre_s=fenetre_s, base=base)
    res: dict[str, Any] = {"agent": str(agent or "").upper(), "etat_quota": etat_quota, "consommation": conso}
    if etat_quota == "quota_reached":
        res.update(etat="REFUSE", second_slot_soutenable=False, raison="quota atteint (mesure)")
    elif etat_quota != "ok":
        res.update(etat="INCONNU", second_slot_soutenable="UNKNOWN", raison="etat quota non mesure")
    elif not conso.get("ok"):
        res.update(etat="INCONNU", second_slot_soutenable="UNKNOWN", raison="consommation illisible")
    else:
        res["etat"] = "ADMIS"
        if plafond_appels is None:
            res.update(second_slot_soutenable="UNKNOWN", raison="aucun plafond mesure")
        else:
            res.update(second_slot_soutenable=int(conso.get("appels", 0)) * 2 <= int(plafond_appels),
                       raison="appels %s/%s sur %.0f s" % (conso.get("appels"), plafond_appels, fenetre_s))
    return res


def plan_consommation_slot(base: str | None = None) -> str:
    """Plan SQLite de la lecture par slot (avec tache) : preuve qu'elle passe par l'index, sans balayage."""
    conn = _connexion_lecture(_base_slot(base))
    try:
        rows = conn.execute("EXPLAIN QUERY PLAN " + _SQL_SLOT + " AND session_id = ?",
                            [SOURCE_SLOT, "X", "a", "b", "t"]).fetchall()
    finally:
        conn.close()
    return " | ".join(str(r[-1]) for r in rows)


if __name__ == "__main__":
    import sys

    if "--capacite" in sys.argv:
        _p = sys.argv[sys.argv.index("--capacite") + 1] if len(sys.argv) > sys.argv.index("--capacite") + 1 else "groq"
        print(json.dumps(capacite_observee(_p), ensure_ascii=False, indent=2))
        raise SystemExit(0)
    fetch_live = "--live" in sys.argv
    print(quota_summary_text(fetch_live=fetch_live))

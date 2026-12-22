# -*- coding: utf-8 -*-
"""
tools/forge_taux_autonomie_locale.py — Instrument de mesure du taux d'autonomie locale LLM
==========================================================================================
Roadmap : P2_taux_autonomie_locale_instrument_20261021.

Raison du module dedie :
    Instrument de mesure en LECTURE SEULE, distinct du routeur runtime
    (`app/forge_llm_router.py`) et du daemon ecrivain (`app/forge_token_watchdog.py`),
    garantissant zero ecriture, zero appel fournisseur et zero acces a `%NOKIDO_DATA%/embeddings.db`.

Source de donnees :
    `sandbox/token_usage.db`, table `token_events` (ecrite a chaque appel reussi
    par `app/forge_llm_router.py::_emettre_effort`, avec `provider = slot.name`).

Perimetre (048, 16/12, docs/audits/ETUDE_048_VOIES_LOCALES_2026-12-16.md par. 3) :
    l'instrument mesure les appels ROUTES par `forge_llm_router` (session `llm_router`), pas
    toute l'activite LLM de la machine : ~83 voies locales directes (Ollama, llama-server,
    LM Studio...) contournent le routeur sans emettre d'effort. Les y brancher sans brancher
    les voies cloud directes gonflerait le taux par asymetrie ; la sortie dit donc son
    `perimetre` et ce qui est `hors_perimetre`, et un evenement signe par une autre session
    va dans `illisible`.

Constitution :
    - Une entree dont le slot (ou l'horodatage sous fenetre) est inconnu ou illisible
      va dans `illisible`, JAMAIS dans `local` ni `cloud`.
    - Un slot cloud gratuit (`cost_tier == 0`, ex. `gemini_gemma`, `openrouter_free`,
      `ollama_cloud_ultra`) est classe `cloud`, jamais `local`.
    - `taux_local` vaut `None` si `local + cloud == 0` (jamais 0 %).
"""
from __future__ import annotations

import sys as _sys_amorce
from pathlib import Path as _Path_amorce

_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)

__FORGE_COLOR__ = ("observabilite/autonomie : instrument lecture seule mesurant le taux d'autonomie locale "
                   "des appels LLM ROUTES par forge_llm_router")

import argparse
import json
import math
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Optional

ROOT = Path(__file__).resolve().parent.parent
try:  # racine des DONNEES canonique (paquet installe : jamais site-packages) ; repli checkout
    from nokido_agent.app.forge_db_path import racine_donnees as _racine_donnees
except ImportError:
    try:
        from forge_db_path import racine_donnees as _racine_donnees
    except ImportError:
        _racine_donnees = None
_DONNEES = _racine_donnees() if _racine_donnees else ROOT
DEFAULT_JOURNAL_DB = _DONNEES / "sandbox" / "token_usage.db"

PERIMETRE = "forge_llm_router"
HORS_PERIMETRE = ("appels LLM locaux/cloud directs hors forge_llm_router "
                  "(:11434, :8091, :1234, forge_agent_proxy direct)")
_SESSION_ROUTEUR = "llm_router"  # signature de forge_llm_router._enregistrer_jetons


def _charger_catalogue_slots() -> tuple[frozenset[str], frozenset[str]]:
    """Charge les ensembles canoniques de slots locaux et cloud depuis forge_llm_router."""
    try:
        from nokido_agent.app import forge_llm_router as _r
    except ImportError:
        try:
            from app import forge_llm_router as _r  # type: ignore
        except ImportError:
            import forge_llm_router as _r  # type: ignore

    providers = getattr(_r, "PROVIDERS", {}) or {}
    locaux = {
        str(s).strip().lower()
        for s in getattr(_r, "_LOCAL_SLOTS", ())
        if isinstance(s, str) and s.strip()
    }
    for nom, cfg in providers.items():
        if isinstance(cfg, dict) and cfg.get("ring") == 3:
            locaux.add(str(nom).strip().lower())

    cloud = {
        str(nom).strip().lower()
        for nom, cfg in providers.items()
        if isinstance(cfg, dict) and cfg.get("ring") == 8 and str(nom).strip().lower() not in locaux
    }
    for nom in getattr(_r, "_REPLI_OAUTH", ()):
        if isinstance(nom, str) and nom.strip():
            n = nom.strip().lower()
            if n not in locaux:
                cloud.add(n)

    return frozenset(locaux), frozenset(cloud)


SLOTS_LOCAUX, SLOTS_CLOUD = _charger_catalogue_slots()


def classer_slot(slot: Any) -> str:
    """Classe un nom de slot/provider en 'local', 'cloud' ou 'illisible'."""
    if not isinstance(slot, str):
        return "illisible"
    nom = slot.strip().lower()
    if not nom:
        return "illisible"
    if nom in SLOTS_LOCAUX:
        return "local"
    if nom in SLOTS_CLOUD:
        return "cloud"
    return "illisible"


def _parse_ts(val: Any) -> Optional[datetime]:
    """Parse un horodatage (ISO-8601, epoch int/float ou datetime) en datetime local naif."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, datetime):
        return val.astimezone().replace(tzinfo=None) if val.tzinfo is not None else val
    if isinstance(val, (int, float)):
        if not math.isfinite(val):
            return None
        try:
            return datetime.fromtimestamp(val)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return None
        if s.endswith(("Z", "z")):
            s = s[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return None
        return dt.astimezone().replace(tzinfo=None) if dt.tzinfo is not None else dt
    return None


def _valider_fenetre_s(fenetre_s: Optional[float]) -> Optional[float]:
    if fenetre_s is None:
        return None
    if isinstance(fenetre_s, bool) or not isinstance(fenetre_s, (int, float)) or not math.isfinite(fenetre_s) or fenetre_s < 0:
        raise ValueError("fenetre_s doit etre un nombre >= 0 ou None")
    return float(fenetre_s)


def _resoudre_ref_dt(maintenant: Any) -> datetime:
    if maintenant is None:
        return datetime.now()
    ref_dt = _parse_ts(maintenant)
    if ref_dt is None:
        raise ValueError("maintenant invalide")
    return ref_dt


def taux_autonomie_locale(
    entrees: Iterable[Any],
    fenetre_s: Optional[float] = None,
    *,
    maintenant: Any = None,
) -> dict[str, Any]:
    """Calcule la part d'appels LLM servis en local vs cloud sur la fenetre demandee.

    Retourne `{local, cloud, illisible, total, taux_local}` :
    - `illisible` regroupe les entrees malformees, sans horodatage valide (sous fenetre),
      ou au slot inconnu ; elles ne vont jamais dans `local` ni `cloud`.
    - `taux_local` vaut `round(local / (local + cloud), 4)` si `local + cloud > 0`,
      sinon `None` (jamais 0 %).
    """
    fenetre = _valider_fenetre_s(fenetre_s)
    ref_dt = _resoudre_ref_dt(maintenant)

    local = 0
    cloud = 0
    illisible = 0

    for entree in entrees:
        if not isinstance(entree, dict):
            illisible += 1
            continue

        if fenetre is not None:
            ts_raw = entree.get("ts") if "ts" in entree else entree.get("timestamp")
            dt = _parse_ts(ts_raw)
            if dt is None:
                illisible += 1
                continue
            age = (ref_dt - dt).total_seconds()
            if age < 0 or age > fenetre:
                continue

        # 048 : un evenement signe par une autre session que le routeur n'est pas dans le perimetre ;
        # session absente ou vide = comportement anterieur (journal sans signature).
        session = entree.get("session_id")
        if isinstance(session, str) and session.strip() and session.strip() != _SESSION_ROUTEUR:
            illisible += 1
            continue

        slot_raw = entree.get("slot") if "slot" in entree else entree.get("provider")
        categorie = classer_slot(slot_raw)
        if categorie == "local":
            local += 1
        elif categorie == "cloud":
            cloud += 1
        else:
            illisible += 1

    classes = local + cloud
    total = local + cloud + illisible
    taux_local = round(local / classes, 4) if classes > 0 else None

    return {
        "local": local,
        "cloud": cloud,
        "illisible": illisible,
        "total": total,
        "taux_local": taux_local,
    }


def lire_journal_routage(
    db_path: Optional[str | Path] = None,
    *,
    fenetre_s: Optional[float] = None,
    maintenant: Any = None,
) -> list[dict[str, Any]]:
    """Lit en lecture seule les entrees de `token_events` depuis le journal de routage."""
    db = Path(db_path) if db_path is not None else DEFAULT_JOURNAL_DB
    if db.name.lower() == "embeddings.db":
        raise ValueError("Acces a embeddings.db interdit pour cet instrument")

    fenetre = _valider_fenetre_s(fenetre_s)
    ref_dt = _resoudre_ref_dt(maintenant)

    resolved = db.resolve()
    con = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True, timeout=5)
    try:
        sql = "SELECT ts, provider, session_id, input_tok, output_tok FROM token_events"
        args: tuple[Any, ...] = ()
        if fenetre is not None:
            # Espace < 'T' en ASCII : couvre a la fois les timestamps ISO ('T') et SQLite (' ').
            seuil = (ref_dt - timedelta(seconds=fenetre + 1.0)).strftime("%Y-%m-%d %H:%M:%S")
            sql += " WHERE ts >= ?"
            args = (seuil,)
        rows = con.execute(sql, args).fetchall()
    finally:
        con.close()

    return [
        {
            "ts": r[0],
            "slot": r[1],
            "provider": r[1],
            "session_id": r[2],
            "input_tok": r[3],
            "output_tok": r[4],
        }
        for r in rows
    ]


def mesurer_autonomie_locale(
    db_path: Optional[str | Path] = None,
    *,
    fenetre_h: float = 24.0,
    maintenant: Any = None,
) -> dict[str, Any]:
    """Mesure le taux d'autonomie locale sur le journal SQLite en lecture seule."""
    if isinstance(fenetre_h, bool) or not isinstance(fenetre_h, (int, float)) or not math.isfinite(fenetre_h) or fenetre_h <= 0:
        raise ValueError("fenetre_h doit etre un nombre strictement positif")

    fenetre_s = float(fenetre_h) * 3600.0
    db = Path(db_path) if db_path is not None else DEFAULT_JOURNAL_DB

    try:
        entrees = lire_journal_routage(db, fenetre_s=fenetre_s, maintenant=maintenant)
    except (sqlite3.Error, OSError) as exc:
        return {
            "etat": "ILLISIBLE",
            "motif": f"{type(exc).__name__}: {exc}",
            "perimetre": PERIMETRE,
            "hors_perimetre": HORS_PERIMETRE,
            "source": str(db),
            "fenetre_s": fenetre_s,
            "local": 0,
            "cloud": 0,
            "illisible": 0,
            "total": 0,
            "taux_local": None,
        }

    res = taux_autonomie_locale(entrees, fenetre_s=fenetre_s, maintenant=maintenant)
    return {
        "etat": "OK",
        "perimetre": PERIMETRE,
        "hors_perimetre": HORS_PERIMETRE,
        "source": str(db),
        "fenetre_s": fenetre_s,
        **res,
    }


def main(argv: Optional[list[str]] = None) -> int:
    """Point d'entree CLI lecture seule sur le journal de routage persiste."""
    ap = argparse.ArgumentParser(
        description="Mesure le taux d'autonomie locale (local vs cloud) des appels LLM ROUTES par "
                    "forge_llm_router, depuis son journal ; les appels directs hors routeur ne sont pas mesures."
    )
    ap.add_argument(
        "--fenetre-h",
        type=float,
        default=24.0,
        help="Fenetre temporelle en heures (defaut: 24)",
    )
    ap.add_argument(
        "--db",
        default=None,
        help="Chemin du journal SQLite token_usage.db (defaut: sandbox/token_usage.db)",
    )
    ap.add_argument(
        "--compact",
        action="store_true",
        help="Sortie JSON compacte sur une ligne",
    )
    args = ap.parse_args(argv)

    if not math.isfinite(args.fenetre_h) or args.fenetre_h <= 0:
        print("Erreur: --fenetre-h doit etre > 0", file=sys.stderr)
        return 2

    res = mesurer_autonomie_locale(db_path=args.db, fenetre_h=args.fenetre_h)
    print(json.dumps(res, indent=None if args.compact else 2, ensure_ascii=False))
    return 0 if res.get("etat") == "OK" else 1


if __name__ == "__main__":
    sys.exit(main())

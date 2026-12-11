#!/usr/bin/env python3
"""Banc de mesure en lecture seule des fréquences d'appels d'embedding dans les journaux."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

LATENCE_CPU_MINILM_MS = 5.0  # MiniLM FP32 formes figées (job_3d6ea14c41c9)

PATTERNS_APPELANTS: dict[str, re.Pattern[str]] = {
    "intent_router": re.compile(r"intent_router\._embed|IntentRouter", re.IGNORECASE),
    "forge_intent_risk": re.compile(r"forge_intent_risk\.evaluate_intent|evaluate_intent", re.IGNORECASE),
    "npu_embedder": re.compile(r"forge_npu_embedder|get_npu_embedder|embed_via_probe|get_embed", re.IGNORECASE),
}

RE_TIMESTAMP = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}):\d{2}:\d{2}")
RE_CACHE_HIT = re.compile(r"cache_hit\s*[=:]\s*(\d+|true|1)", re.IGNORECASE)
RE_CACHE_MISS = re.compile(r"cache_miss\s*[=:]\s*(\d+|true|1)", re.IGNORECASE)
RE_BACKEND = re.compile(r"backend\s*[=:]\s*[\"']?([A-Za-z0-9_.-]+)[\"']?", re.IGNORECASE)


def _iter_log_files(logs_dir: Path) -> list[Path]:
    if not logs_dir.exists() or not logs_dir.is_dir():
        return []
    files: list[Path] = []
    for p in sorted(logs_dir.rglob("*")):
        if p.is_file() and p.suffix.lower() in {".log", ".jsonl", ".txt", ".json"}:
            files.append(p)
    return files


def mesurer_frequences(
    logs_dir: Path,
    jours: int = 7,
    maintenant: datetime | None = None,
    latence_cpu_ms: float = LATENCE_CPU_MINILM_MS,
) -> dict[str, Any]:
    """Analyse les journaux existants en lecture seule sur une fenêtre de `jours` jours."""
    ref = maintenant or datetime.now(timezone.utc).replace(tzinfo=None)
    seuil = ref - timedelta(days=jours)

    fichiers = _iter_log_files(logs_dir)
    par_heure: dict[str, int] = defaultdict(int)
    par_appelant: Counter[str] = Counter()
    backends: Counter[str] = Counter()
    cache_hit = 0
    cache_miss = 0
    lignes_lues = 0

    for fichier in fichiers:
        try:
            texte = fichier.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for ligne in texte.splitlines():
            lignes_lues += 1
            appelant_trouve: str | None = None
            for nom, pat in PATTERNS_APPELANTS.items():
                if pat.search(ligne):
                    appelant_trouve = nom
                    break
            if appelant_trouve is None:
                continue

            m_ts = RE_TIMESTAMP.search(ligne)
            if m_ts:
                try:
                    ts = datetime.strptime(f"{m_ts.group(1)} {m_ts.group(2)}", "%Y-%m-%d %H")
                except ValueError:
                    ts = None
                if ts is not None and ts < seuil:
                    continue
                heure_cle = f"{m_ts.group(1)} {m_ts.group(2)}"
            else:
                heure_cle = "inconnu"

            par_appelant[appelant_trouve] += 1
            par_heure[heure_cle] += 1

            m_hit = RE_CACHE_HIT.search(ligne)
            if m_hit:
                val = m_hit.group(1).lower()
                cache_hit += 1 if val in {"true", "1"} else int(val)

            m_miss = RE_CACHE_MISS.search(ligne)
            if m_miss:
                val = m_miss.group(1).lower()
                cache_miss += 1 if val in {"true", "1"} else int(val)

            m_bk = RE_BACKEND.search(ligne)
            if m_bk:
                backends[m_bk.group(1)] += 1

    total_appels = sum(par_appelant.values())
    total_cache = cache_hit + cache_miss
    taux_hit: float | str = round(cache_hit / total_cache, 4) if total_cache > 0 else "ILLISIBLE"
    backends_out: dict[str, int] | str = dict(backends) if backends else "ILLISIBLE"

    appels_par_jour = round(total_appels / max(jours, 1), 2)
    temps_cpu_jour_ms = round(appels_par_jour * latence_cpu_ms, 2)

    return {
        "fenetre_jours": jours,
        "logs_dir": str(logs_dir),
        "fichiers_scannes": len(fichiers),
        "lignes_lues": lignes_lues,
        "total_appels": total_appels,
        "appels_par_jour": appels_par_jour,
        "par_appelant": dict(par_appelant),
        "par_heure": dict(sorted(par_heure.items())),
        "cache": {
            "hit": cache_hit if total_cache > 0 else "ILLISIBLE",
            "miss": cache_miss if total_cache > 0 else "ILLISIBLE",
            "taux_hit": taux_hit,
        },
        "backends": backends_out,
        "latence_cpu_ref_ms": latence_cpu_ms,
        "temps_cpu_jour_ms": temps_cpu_jour_ms,
        "gain_max_npu_jour_ms": temps_cpu_jour_ms,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mesure des fréquences d'appels d'embedding (lecture seule).")
    parser.add_argument("--logs-dir", type=Path, default=Path("logs"), help="Dossier des journaux.")
    parser.add_argument("--jours", type=int, default=7, help="Fenêtre en jours (défaut: 7).")
    parser.add_argument("--out", type=Path, default=None, help="Chemin JSON de sortie optionnel.")
    args = parser.parse_args(argv)

    res = mesurer_frequences(args.logs_dir, jours=args.jours)
    payload = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    print(payload)
    print(
        f"BILAN total_appels={res['total_appels']} appels_par_jour={res['appels_par_jour']} "
        f"taux_hit={res['cache']['taux_hit']} backends={res['backends']} "
        f"temps_cpu_jour_ms={res['temps_cpu_jour_ms']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

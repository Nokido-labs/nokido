"""
forge_task_router.py — DEPRECIE (B90-1 lot 2 etape 3, 16/12).

Tout le routage vit dans forge_llm_router (select_provider_statique, route_taches, _local, ROUTING,
_FAMILY_PROVIDERS, status) ; ce module ne fait que les re-exporter pour les tests d'appui. Aucun module de
production ne doit l'importer (NR tests/nr/test_task_router_deprecie_nr.py). Suppression = decision owner.
"""

__deprecated__ = "forge_llm_router (route_taches, select_provider_statique) — B90-1, 16/12"

import json, os, asyncio
from pathlib import Path

# --- amorce namespace (point d'entree) : `sys.path[0]` vaut le dossier du
# script, pas la racine du depot. Sans cette ligne, `from nokido_agent...`
# leve ModuleNotFoundError quand ce fichier est lance par chemin.
import sys as _sys_amorce
from pathlib import Path as _Path_amorce
_RACINE_AMORCE = str(_Path_amorce(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in _sys_amorce.path:
    _sys_amorce.path.insert(0, _RACINE_AMORCE)


ROOT = Path(__file__).resolve().parent.parent

from nokido_agent.app.forge_llm_router import (
    _FAMILY_PROVIDERS as PROVIDERS,
    ROUTING,
    _keystone_pool_provider,
    _local,
    route_taches as route,
    select_provider_statique as select_provider,
    status,
)


def _load_env():
    # SECRETS au coffre, REGLAGES du fichier (decision owner 2026-10-01) : ce chargeur
    # recopiait tout le .env, secrets compris, EN CLAIR dans os.environ.
    try:
        from nokido_agent.app.forge_secrets import injecter_env_ou_dire
    except ImportError as e:  # dit, jamais avale
        print("[task_router] forge_secrets introuvable (%s) : rien injecte depuis Nokido.env" % e,
              flush=True)
        return
    injecter_env_ou_dire(ROOT / "Nokido.env", "task_router")


_load_env()


if __name__ == "__main__":
    print("=== PROVIDER STATUS ===")
    s = status()
    for name, info in s.items():
        avail = "OK" if info["available"] else "--"
        print(f"  {avail} {name:<18} cost={info['cost']} speed={info['speed']:6s} best={info['best_for']}")

    print("\n=== ROUTING EXAMPLES ===")
    for task in ["generate_queries", "synthesize_short", "write_docs", "analyze_large", "architecture", "vectorize"]:
        print(f"  {task:<22} -> {select_provider(task)}")

    print("\n=== TEST GROQ ===")
    result = asyncio.run(
        route(
            "synthesize_short",
            {
                "prompt": "Resume en 2 phrases: SearXNG est un moteur de recherche open-source qui agregge les resultats de Google, Bing, DuckDuckGo sans tracker les utilisateurs.",
                "max_tokens": 150,
            },
        )
    )
    print(f"  provider={result.get('selected_provider')} ok={result.get('ok')}")
    print(f"  {result.get('text', '')[:200]}")

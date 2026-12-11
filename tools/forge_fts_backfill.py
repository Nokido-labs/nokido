"""forge_fts_backfill.py — rattrape les chunks INVISIBLES au lexical.

DOCTRINE.md §1 : le lexical PRIME. Un chunk present dans `rag_chunks` mais absent de
`rag_fts` n'est retrouvable que par le canal dense — et pas du tout s'il n'a pas encore
de vecteur. Il est en base, il est perdu, et rien ne le signale.

Mesure 2026-07-25 : 708 411 chunks en base, 596 078 en FTS -> 112 333 invisibles (16 %).
Cause historique : plusieurs chemins d'ingestion ecrivaient `rag_chunks` sans doubler
l'ecriture dans `rag_fts` (la table FTS5 n'a AUCUN trigger), dont l'indexeur de doctrine
lui-meme — 121 chunks de doctrine, 0 en lexical.

METHODE — deux lectures sequentielles, jamais de jointure : un `LEFT JOIN` entre deux
tables de ~700 k lignes dont une FTS5 a fait TOMBER le hub le 25/07. On charge les
`chunk_id` deja indexes en memoire (~600 k identifiants) puis on parcourt `rag_chunks`.

Usage :
    LAFORGE_PYTHON tools/forge_fts_backfill.py           # mesure + rattrapage
    LAFORGE_PYTHON tools/forge_fts_backfill.py --dry-run # mesure seule
    LAFORGE_PYTHON tools/forge_fts_backfill.py --limit 20000
"""
from __future__ import annotations

__FORGE_COLOR__ = "memoire/rag : rattrape les chunks invisibles au lexical"  # organe declare le 2026-09-06 (audit de raccordement)

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nokido_agent.app.forge_db_path import open_writer, write_retry  # noqa: E402

BATCH = 2000


def main() -> int:
    # rag_fts : indexe par les triggers (docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md)
    # sans objet apres la migration rag_fts (triggers)
    print("sans objet apres la migration rag_fts (triggers)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

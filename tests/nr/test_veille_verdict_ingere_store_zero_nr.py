"""NR — le verdict de chaine compte les fragments INGERES, et `store` a 0 se dit.

MESURE (23/11, job_5142b6714218, chaine wj_fb9d9b41fe, 10 URL) : crawl completed,
ingest completed n_ingested=270, store degraded n_stored=0 error=None, verdict
publie `completed_empty` (« rien retenu ») alors que 270 fragments etaient au RAG.

Ce que ce fichier protege :
  1. ingest>0 + store degraded + n_stored=0 -> `completed_partial`, jamais `completed_empty` ;
  2. ce cas ne depend pas de la presence d'un noeud `digest` ;
  3. rien ingere + store degraded -> le vide assume ne change pas (non-regression).

HERMETIQUE : aucune base, aucun reseau, aucune ecriture dans V:.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(60)

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "app", _ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app import forge_watch_agent as wa  # noqa: E402

_OK = "completed"


def _chaine(**surcharges) -> list:
    base = [("keywords", _OK), ("verify_kw", _OK), ("search", _OK),
            ("refine", _OK), ("crawl", _OK), ("ingest", _OK), ("store", _OK)]
    return [(n, surcharges.get(n, s)) for n, s in base]


def test_ingere_270_store_degraded_zero_est_partiel_pas_vide():
    """Cas mesure du 23/11 : 270 fragments ingeres, store degraded a 0."""
    v = wa.verdict_chaine(_chaine(store="degraded"), 0, n_ingested=270)
    assert v == "completed_partial", v


def test_store_degraded_sans_ingestion_reste_vide_assume():
    """Rien ingere, rien stocke : le vide assume ne change pas (non-regression)."""
    v = wa.verdict_chaine(_chaine(ingest="degraded", store="degraded"), 0, n_ingested=0)
    assert v == "completed_empty", v

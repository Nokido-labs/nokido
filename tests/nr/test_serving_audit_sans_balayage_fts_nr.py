"""NR 04/12 : forge_veille_serving_audit vérifiait la présence lexicale par `SELECT chunk_id FROM rag_fts WHERE
source = ?`. `source` est UNINDEXED dans rag_fts : sur la base vivante, chaque source auditée = PLEIN BALAYAGE de la
table FTS (règle « jamais de balayage massif du RAG », payé le 15/10 : veille figée 20 min). La présence se vérifie
par fragment, `rag_fts MATCH '"<mots contigus>"' AND chunk_id = ?`, sur un échantillon borné et DIT."""
import inspect
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import forge_veille_serving_audit as A  # noqa: E402


def test_aucune_requete_rag_fts_filtree_par_source_sans_match():
    src = inspect.getsource(A)
    fautives = [m.group(0) for m in re.finditer(r"FROM rag_fts WHERE[^\"']*", src) if "MATCH" not in m.group(0)]
    assert not fautives, fautives

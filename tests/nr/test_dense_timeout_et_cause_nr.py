"""NR 04/12 (decision owner : option A, revue du pair) : la recherche dense rendait 500 {"error": "timed out"} depuis le
02/12. Cause mesuree (job_d43eb082ac03) : le sidecar parle a Qdrant avec un timeout client de 1,0 s alors qu'une
recherche coute 0,74 s (exacte) a 1,36 s (HNSW a froid) sur 1,63 M points. Et l'outil `rag` disait « injoignable »
pour un timeout : TRANSPORT != CAPACITE, la cause doit etre dite.
"""
from __future__ import annotations

import io
import socket
import sys
import urllib.error
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import forge_faiss_sidecar as fs  # noqa: E402


def _http_500(corps: bytes) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("http://127.0.0.1:8098/search", 500, "x", {}, io.BytesIO(corps))


def test_cause_du_dense_est_dite():
    assert fs.classer_echec_dense(_http_500(b'{"error": "timed out"}')) == "TIMEOUT_AMONT"
    assert fs.classer_echec_dense(_http_500(b'{"error": "boom"}')) == "HTTP_500"
    assert fs.classer_echec_dense(TimeoutError("timed out")) == "TIMEOUT"
    assert fs.classer_echec_dense(socket.timeout("timed out")) == "TIMEOUT"
    assert fs.classer_echec_dense(urllib.error.URLError(socket.timeout("timed out"))) == "TIMEOUT"
    assert fs.classer_echec_dense(urllib.error.URLError(ConnectionRefusedError(10061, "refus"))) == "INJOIGNABLE"
    assert fs.classer_echec_dense(ConnectionRefusedError()) == "INJOIGNABLE"


def test_inconnu_n_est_jamais_range_du_cote_transitoire():
    """Liste blanche : ce qu'on ne reconnait pas est ILLISIBLE, jamais TIMEOUT (on conseillerait d'attendre)."""
    assert fs.classer_echec_dense(ValueError("x")) == "ILLISIBLE"
    assert fs.classer_echec_dense(RuntimeError("timeout dans le texte")) == "ILLISIBLE"


def test_budget_sidecar_sous_le_budget_du_hub_et_au_dessus_du_cout_mesure():
    src = (RACINE / "tools" / "forge_qdrant_sidecar.py").read_text(encoding="utf-8")
    debut = src.index("def get_qdrant_client")
    corps = src[debut:src.index("\ndef ", debut + 10)]
    assert "timeout=1.0" not in corps
    assert "QDRANT_TIMEOUT_S" in corps
    import re
    defaut = float(re.search(r'LAFORGE_QDRANT_TIMEOUT_S"\s*,\s*"([\d.]+)"', src).group(1))
    assert 1.36 < defaut < 6.0  # au-dessus du cout HNSW a froid mesure, sous le timeout hub->sidecar (6 s)


def test_l_outil_rag_dit_la_cause():
    reg = (RACINE / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8")
    assert "classer_echec_dense" in reg
    assert "sidecar dense injoignable sur %d" not in reg

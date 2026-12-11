"""NR -- trace_writer_stale : un sidecar de traces ENDORMI par le budget de repos (choix owner 29/11) n'est pas une panne.

Mesure 28/11 : traces figees 17,7 h, NokidoTraceSidecar `sleeping` (repos, sans intention) -> alerte a tort
(DISABLED_BY_POLICY != RESOURCE_UNAVAILABLE). Sidecar `running` mais fige = vraie alerte ; superviseur illisible =
on ne masque RIEN (l'alerte reste).
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_autonomous_loops as AL  # noqa: E402


@pytest.fixture
def fige(tmp_path, monkeypatch):
    (tmp_path / "logs").mkdir()
    (tmp_path / "RAG").mkdir()
    (tmp_path / "logs" / "mcp_audit.log").write_text("x\n", encoding="utf-8")  # audit FRAIS
    c = sqlite3.connect(tmp_path / "RAG" / "execution_traces.db")
    c.execute("CREATE TABLE traces (ts REAL)")
    c.execute("INSERT INTO traces VALUES (?)", (time.time() - 10 * AL._TRACE_STALE_S,))  # traces FIGEES
    c.commit()
    c.close()
    monkeypatch.setattr(AL, "ROOT", tmp_path)
    return tmp_path


def test_sidecar_endormi_par_politique_pas_d_alerte(fige, monkeypatch):
    monkeypatch.setattr(AL, "_statuts_superviseur", lambda: {"NokidoTraceSidecar": "sleeping"})
    out = AL._trace_writer_stale()
    assert out["stale"] is False and out.get("etat") == "ENDORMI_PAR_POLITIQUE", out


def test_sidecar_vivant_mais_fige_alerte(fige, monkeypatch):
    monkeypatch.setattr(AL, "_statuts_superviseur", lambda: {"NokidoTraceSidecar": "running"})
    assert AL._trace_writer_stale()["stale"] is True


def test_superviseur_illisible_ne_masque_rien(fige, monkeypatch):
    monkeypatch.setattr(AL, "_statuts_superviseur", lambda: {})
    out = AL._trace_writer_stale()
    assert out["stale"] is True and out.get("etat") != "ENDORMI_PAR_POLITIQUE", out

"""NR 10/12 : le RAG expose aux pairs s'ouvre selon le RING (decision owner « Elargir selon le ring », seuil ring <= 2
comme lire_vivant). Ring <= RING_MAX_VIVANT : lecons ancrees (session:) et fiches memoire (memory:) en plus des
sources publiques ; ring superieur, inconnu, anonyme ou valeur inattendue : sources publiques seules (fail-closed).
Un extrait interne qui porte un sujet prive est RETIRE avant l'envoi externe (incident 20/11), et compte.
Base FTS FACTICE en tmp_path : jamais la base RAG vivante."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_pair_mcp as P  # noqa: E402

RINGS = {"cli_chatgpt": 2, "cli_hugging": 3}
CHUNKS = [
    ("c1", "lecon rejeu certifiant worktree", "session:2026-12-10:solution"),
    ("c2", "fiche rejeu certifiant reprise", "memory:project_reprise_2026-12-10_rouges"),
    ("c3", "page rejeu certifiant publique", "https://slsa.dev/spec"),
    ("c4", "rejeu certifiant MOTPRIVE banc", "memory:fiche_privee"),
    ("c5", "rejeu certifiant conversation", "conversation:abc"),
]


@pytest.fixture(autouse=True)
def _base(monkeypatch, tmp_path):
    db = tmp_path / "rag.db"
    con = sqlite3.connect(db)
    con.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id, text, source)")
    con.executemany("INSERT INTO rag_fts (chunk_id, text, source) VALUES (?, ?, ?)", CHUNKS)
    con.commit()
    con.close()
    monkeypatch.setattr(P, "chemin_rag", lambda: str(db))
    monkeypatch.setattr(P, "_ring_du_pair", lambda c: RINGS.get(c))
    monkeypatch.setattr(P, "_refus_sujet_prive",
                        lambda chemin, texte, client=None, outil="": "sujet prive" if "MOTPRIVE" in texte else None)


def _sources(res):
    assert res["ok"] is True, res
    return sorted(r["source"].split(":")[0] for r in res["resultats"])


def test_ring_2_recoit_lecons_et_fiches_memoire():
    res = P.rechercher_rag("rejeu certifiant", 10, client="cli_chatgpt")
    assert _sources(res) == ["https", "memory", "session"]
    assert "conversation:" not in res["sources_exposables"]


def test_extrait_interne_prive_retire_et_compte():
    res = P.rechercher_rag("rejeu certifiant", 10, client="cli_chatgpt")
    assert all("MOTPRIVE" not in (r["extrait"] or "") for r in res["resultats"])
    assert res.get("retires_sujet_prive") == 1


@pytest.mark.parametrize("client", ["cli_hugging", "inconnu", None])
def test_ring_superieur_inconnu_ou_anonyme_sources_publiques_seules(client):
    res = P.rechercher_rag("rejeu certifiant", 10, client=client)
    assert _sources(res) == ["https"]
    assert "retires_sujet_prive" not in res


@pytest.mark.parametrize("ring", [None, True, "2", -1, 3, 2.0])
def test_valeur_de_ring_inattendue_ferme(ring):
    assert P.sources_du_ring(ring) == P.SOURCES_EXPOSABLES


def test_seuil_est_celui_de_lire_vivant():
    assert P.sources_du_ring(P.RING_MAX_VIVANT) == P.SOURCES_EXPOSABLES + P.SOURCES_INTERNES_PAIRS
    assert P.sources_du_ring(P.RING_MAX_VIVANT + 1) == P.SOURCES_EXPOSABLES

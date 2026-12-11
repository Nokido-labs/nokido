from __future__ import annotations

import asyncio
import sqlite3
from unittest.mock import patch

from nokido_agent.app import forge_watch_agent


def _creer_base_factice() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE rag_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            content TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            retraction_status TEXT
        )
        """
    )
    conn.execute("CREATE INDEX idx_rag_chunks_source ON rag_chunks(source)")
    conn.executemany(
        "INSERT INTO rag_chunks (source, content, active) VALUES (?, ?, 1)",
        [
            ("https://stateofproof.org/riemann", "Riemann Hypothesis remains open.",),
            ("https://stateofproof.org/riemann", "No accepted proof yet.",),
            ("https://example.org/autre", "Unrelated chunk.",),
        ],
    )
    conn.commit()
    return conn


def test_veille_riemann_page_muette_retourne_illisible():
    conn = _creer_base_factice()

    async def _mock_vide(query: str, max_results: int = 5):
        return []

    with patch("nokido_agent.app.forge_web_fallback.web_search_with_fallback", side_effect=_mock_vide):
        res = forge_watch_agent.verifier_revendication_riemann(
            conn,
            sources=["https://stateofproof.org/riemann"],
        )

    assert res["statut"] == "ILLISIBLE"
    assert res["fragments_marques"] == 0


def test_veille_riemann_ouvert_ne_marque_pas():
    conn = _creer_base_factice()

    async def _mock_ouvert(query: str, max_results: int = 5):
        return [{"title": "State of Proof", "content": "Riemann Hypothesis: open problem, unproven."}]

    with patch("nokido_agent.app.forge_web_fallback.web_search_with_fallback", side_effect=_mock_ouvert):
        res = forge_watch_agent.verifier_revendication_riemann(
            conn,
            sources=["https://stateofproof.org/riemann"],
        )

    assert res["statut"] == "OUVERT"
    assert res["fragments_marques"] == 0
    actifs = conn.execute(
        "SELECT COUNT(*) FROM rag_chunks WHERE source=? AND active=1",
        ("https://stateofproof.org/riemann",),
    ).fetchone()[0]
    assert actifs == 2


def test_veille_riemann_revendique_marque_fragments_et_utilise_index():
    conn = _creer_base_factice()

    plan = conn.execute(
        "EXPLAIN QUERY PLAN SELECT id FROM rag_chunks WHERE source IN (?) AND +active=1",
        ("https://stateofproof.org/riemann",),
    ).fetchall()
    plan_txt = " ".join(str(row) for row in plan).upper()
    assert "INDEX" in plan_txt
    assert "SCAN" not in plan_txt

    async def _mock_revendique(query: str, max_results: int = 5):
        return [{"title": "State of Proof", "content": "Riemann Hypothesis: proof claimed and resolved."}]

    with patch("nokido_agent.app.forge_web_fallback.web_search_with_fallback", side_effect=_mock_revendique):
        res = forge_watch_agent.verifier_revendication_riemann(
            conn,
            sources=["https://stateofproof.org/riemann"],
        )

    assert res["statut"] == "REVENDIQUE"
    assert res["fragments_marques"] == 2
    lignes = conn.execute(
        "SELECT active, retraction_status FROM rag_chunks WHERE source=?",
        ("https://stateofproof.org/riemann",),
    ).fetchall()
    assert lignes == [(0, "REVENDIQUE"), (0, "REVENDIQUE")]

    autre = conn.execute(
        "SELECT active, retraction_status FROM rag_chunks WHERE source=?",
        ("https://example.org/autre",),
    ).fetchone()
    assert autre == (1, None)


def test_un_seul_symbole_verifier_revendication_riemann():
    import inspect

    src = inspect.getsource(forge_watch_agent)
    assert src.count("def verifier_revendication_riemann(") == 1


def test_appel_depuis_boucle_active_sans_runtimeerror():
    conn = _creer_base_factice()

    async def _mock_revendique(query: str, max_results: int = 5):
        return [{"title": "State of Proof", "content": "Riemann Hypothesis: proof claimed and resolved."}]

    async def _appel():
        with patch(
            "nokido_agent.app.forge_web_fallback.web_search_with_fallback",
            side_effect=_mock_revendique,
        ):
            return forge_watch_agent.verifier_revendication_riemann(
                conn,
                sources=["https://stateofproof.org/riemann"],
            )

    res = asyncio.run(_appel())
    assert res["statut"] == "REVENDIQUE"
    assert res["fragments_marques"] == 2


def test_lecture_page_simulee_au_niveau_organe_web():
    conn = _creer_base_factice()

    async def _mock_vide(query: str, max_results: int = 5):
        return []

    # Le repli nomme (web_search_with_fallback) est l'organe web unique utilise.
    with patch("nokido_agent.app.forge_web_fallback.web_search_with_fallback", side_effect=_mock_vide) as mocked:
        forge_watch_agent.verifier_revendication_riemann(conn, sources=["https://stateofproof.org/riemann"])
        assert mocked.called
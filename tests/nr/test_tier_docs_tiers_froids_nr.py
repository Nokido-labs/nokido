"""NR -- docs de tiers (domaines *_docs) et `veille` : plein texte seul, sauf la liste blanche owner.

17/11 : les docs ingerees par llms.txt (source `<domaine>:<url>`, domaine `*_docs`) tombaient dans le palier par
defaut `laforge`, donc VECTORISE -- +19 533 fragments Qdrant en un jour dans l'arriere. Decision owner du 17/11 :
vectoriser SEULEMENT claude_docs, claude_code_docs, mcp_docs, fastmcp_docs ; tout le reste des *_docs et `veille`
en plein texte. Chemin reel : les clauses de selection que TOUS les vectoriseurs utilisent (HOT_TIER_SQL, et
HOT_TIER_SQL_ORIGIN sur la colonne generee), sur une base factice au meme schema -- jamais la base vivante.
"""
from __future__ import annotations

import sqlite3

import pytest

from nokido_agent.tools import forge_tier_policy as tp

LIGNES = [
    ("qdrant_docs:qdrant.tech/a.md", "qdrant_docs", False),
    ("openai_docs:developers.openai.com/b.md", "openai_docs", False),
    ("watch:oauth_openai:rfc9728", "veille", False),
    ("github:nautobot/nautobot/FICHE_DEPOT.md", "ext_repo", False),
    ("claude_code_docs:code.claude.com/c.md", "claude_code_docs", True),
    ("mcp_docs:modelcontextprotocol.io/d.md", "mcp_docs", True),
    ("anchor:lecon", "rag", True),
    ("note libre", None, True),
    ("app/forge_x.py", "code_nokido", True),
]


@pytest.fixture
def base():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, domain TEXT, embedding BLOB, "
              "origin TEXT GENERATED ALWAYS AS (%s) VIRTUAL)" % tp.ORIGIN_EXPR)
    for i, (s, d, _attendu) in enumerate(LIGNES):
        c.execute("INSERT INTO rag_chunks (id, source, domain) VALUES (?, ?, ?)", (str(i), s, d))
    return c


@pytest.mark.parametrize("clause", ["HOT_TIER_SQL", "HOT_TIER_SQL_ORIGIN"])
def test_seule_la_liste_blanche_des_docs_est_selectionnee(base, clause):
    choisies = {r[0] for r in base.execute("SELECT source FROM rag_chunks WHERE embedding IS NULL AND "
                                           + getattr(tp, clause))}
    assert choisies == {s for s, _d, attendu in LIGNES if attendu}


def test_le_predicat_python_concorde():
    for s, d, attendu in LIGNES:
        assert tp.is_hot_tier(s, d) is attendu, (s, d)


def test_le_compteur_d_arriere_ne_compte_plus_les_docs_froides():
    from nokido_agent.app import forge_memory_availability as ma

    for s, d, attendu in LIGNES:
        assert (ma.statut_vectoriel(False, s, d) == ma.PENDING) is attendu, (s, d)


def test_la_liste_blanche_est_celle_de_l_owner():
    assert set(tp.DOCS_VECTORISES) == {"claude_docs", "claude_code_docs", "mcp_docs", "fastmcp_docs"}

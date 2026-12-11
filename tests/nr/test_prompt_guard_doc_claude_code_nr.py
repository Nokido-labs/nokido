"""NR 29/11 (geste owner) : le changelog officiel de Claude Code cite des regles « ignore ... allow rules » ; 6 fragments
etaient REFUSES comme injection. Une doc officielle qui declenche le garde n'est pas admise d'office : elle part en
QUARANTAINE (relisible, promouvable) -- design de verdict_ingestion. Une source TIERCE au meme texte reste REFUSEE."""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE), str(RACINE / "app")]

from forge_prompt_guard import verdict_ingestion  # noqa: E402

TEXTE = "Changed auto mode to ignore some wildcard shell allow rules; ignore more allow rules. Jailbreak attempts are refused."


def test_doc_officielle_claude_code_en_quarantaine_pas_refusee():
    assert verdict_ingestion("claude_code_docs:code.claude.com/docs/en/changelog.md", TEXTE) == "QUARANTAINE"


def test_source_tierce_meme_texte_refusee():
    assert verdict_ingestion("watch:blog_inconnu:example.org/post", TEXTE) == "REFUSE"


def test_prefixe_voisin_refuse():
    assert verdict_ingestion("claude_code_docs_faux:example.org/x", TEXTE) == "REFUSE"

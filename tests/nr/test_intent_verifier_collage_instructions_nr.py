"""NR : ecartement des lignes d'instructions collees des enonces owner (L3 roadmap v2).

Un fichier d'instructions (CLAUDE.md, RULES_SHARED.md, AGENTS.md, GEMINI.md,
docs/skills/**/SKILL.md, CLAUDE.md du depot parent) sert de CONTEXTE a l'agent ;
ses lignes ne sont PAS des demandes owner et doivent etre eccartees des enonces,
au meme titre qu'une ligne de tableau markdown (commence par '|' et >= 2 '|').
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import re  # noqa: E402
import tools.forge_intent_verifier as V  # noqa: E402
from nokido_agent.tools.forge_intent_miner import _RE_MACHINE  # noqa: E402

TABLEAU = "| Chercher du code/RAG | `rag` (semantique) — JAMAIS SQL LIKE raw |"
DEMANDE = "il faut reconstruire l'organisation des roadmaps avec les dependances"


def _reset():
    V._LIGNES_INSTRUCTIONS_CACHE = None
    V.ECARTES_INSTRUCTIONS = 0


def test_accumuler_ecarte_tableau_markdown_et_ligne_instruction(tmp_path, monkeypatch):
    """Un bloc melange une ligne de tableau markdown (collee d'une doc/regle) et une
    vraie demande owner : seule la demande est enregistree, la ligne de tableau est
    ecartee (comptee dans ECARTES_INSTRUCTIONS)."""
    _reset()
    monkeypatch.setattr(V, "ROOT", tmp_path)
    (tmp_path / "CLAUDE.md").write_text(TABLEAU + "\n", encoding="utf-8")
    vus = {}
    bloc = TABLEAU + "\n" + DEMANDE + "\n"
    V._accumuler(vus, bloc, 1795224270.0, _RE_MACHINE, surface="conv_claude", session="s")
    textes = {e["texte"] for e in vus.values()}
    assert DEMANDE in textes
    assert not any(TABLEAU in t for t in textes)
    assert V.ECARTES_INSTRUCTIONS >= 1


def test_ligne_instruction_fictive_ecarte_puis_demande_si_absente(tmp_path, monkeypatch):
    """Une ligne d'un fichier d'instructions factice est ecartee ; la meme phrase,
    absente des fichiers d'instructions, reste une demande."""
    _reset()
    monkeypatch.setattr(V, "ROOT", tmp_path)

    # Etat 1 : la phrase est une ligne d'un fichier d'instructions -> ecartee.
    (tmp_path / "CLAUDE.md").write_text(DEMANDE + "\n", encoding="utf-8")
    V._LIGNES_INSTRUCTIONS_CACHE = None
    avant = V.ECARTES_INSTRUCTIONS
    vus = {}
    V._accumuler(vus, DEMANDE + "\n", 1.0, _RE_MACHINE, surface="conv_claude", session="s")
    assert not vus
    assert V.ECARTES_INSTRUCTIONS == avant + 1

    # Etat 2 : la meme phrase, absente des fichiers d'instructions -> demande.
    (tmp_path / "CLAUDE.md").write_text("autre regle sans rapport\n", encoding="utf-8")
    V._LIGNES_INSTRUCTIONS_CACHE = None
    vus = {}
    V._accumuler(vus, DEMANDE + "\n", 1.0, _RE_MACHINE, surface="conv_claude", session="s")
    textes = {e["texte"] for e in vus.values()}
    assert DEMANDE in textes

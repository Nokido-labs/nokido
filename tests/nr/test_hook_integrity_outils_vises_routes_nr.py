"""NR 15/11 : une regle CODEE dans un garde mais jamais ROUTEE par son matcher est un garde muet.

Mesure 15/11 : hook_capability_gate porte depuis le 8-9/11 les regles « Monitor apres assign » et « veilleur apres
restart » (court == "task" / "hub"), mais le matcher de ~/.claude/settings.json ne routait que
mcp__nokido-oauth__run|governed_edit : sur la surface OAuth, ces regles n'ont JAMAIS tire, et l'owner a du redire
« c'est fait ». hook_integrity_check doit le voir au demarrage.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import hook_integrity_check as h  # noqa: E402

GATE = "C:/x/Nokido/tools/hook_capability_gate.py"


def _row(matcher, cible=GATE, event="PreToolUse"):
    return {"settings": "s.json", "event": event, "matcher": matcher, "cible": cible, "etat": "ok", "detail": ""}


def test_matcher_du_15_11_manque_hub_et_task():
    m = "Bash|Read|mcp__nokido-oauth__run|mcp__nokido-oauth__governed_edit"
    manquants = h._outils_non_routes([_row(m)])
    assert "mcp__nokido-oauth__hub" in manquants and "mcp__nokido-oauth__task" in manquants
    assert "mcp__nokido-oauth__run" not in manquants


def test_matcher_complet_ne_signale_rien():
    m = ("Bash|mcp__nokido-oauth__run|mcp__nokido-oauth__governed_edit|mcp__nokido-oauth__hub|mcp__nokido-oauth__task"
         "|mcp__laforge-sovereign-hub__run|mcp__laforge-sovereign-hub__governed_edit"
         "|mcp__laforge-sovereign-hub__hub|mcp__laforge-sovereign-hub__task")
    assert h._outils_non_routes([_row(m)]) == []


def test_chaque_prefixe_vu_est_exige():
    m = "mcp__laforge-sovereign-hub__run|mcp__nokido-oauth__run|mcp__nokido-oauth__hub|mcp__nokido-oauth__task"
    manquants = h._outils_non_routes([_row(m)])
    assert "mcp__laforge-sovereign-hub__task" in manquants
    assert "mcp__nokido-oauth__task" not in manquants


def test_matchers_de_plusieurs_settings_sont_unis():
    a = _row("mcp__nokido-oauth__run|mcp__nokido-oauth__governed_edit")
    b = _row("mcp__nokido-oauth__hub|mcp__nokido-oauth__task")
    assert h._outils_non_routes([a, b]) == []


def test_matcher_regex_large_couvre():
    assert h._outils_non_routes([_row("mcp__nokido-oauth__.*")]) == []


def test_autre_garde_ou_autre_evenement_ignore():
    assert h._outils_non_routes([_row("mcp__nokido-oauth__run", cible="C:/x/tools/bash_guard.py"),
                                 _row("mcp__nokido-oauth__run", event="PostToolUse")]) == []

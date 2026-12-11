# -*- coding: utf-8 -*-
"""NR -- 26/11 (audit z.ai A2) : GEMINI.md portait en tete un « BOOT CONTEXT — 2026-09-08 » (quota 0 %, session ID)
ecrit par tools/quota_hook.py, lu comme actuel 2,5 mois plus tard par tout agent. Un etat de session ne s'ecrit plus
dans un fichier de regles versionne : le hook l'imprime (contexte de hook), le fichier reste propre."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_quota_hook_n_ecrit_jamais_gemini_md():
    src = (ROOT / "tools" / "quota_hook.py").read_text(encoding="utf-8")
    assert "GEMINI_MD.write_text" not in src


def test_gemini_md_sans_etat_de_session():
    tete = (ROOT / "GEMINI.md").read_text(encoding="utf-8")[:2000]
    assert "## BOOT CONTEXT" not in tete
    assert "Session ID" not in tete

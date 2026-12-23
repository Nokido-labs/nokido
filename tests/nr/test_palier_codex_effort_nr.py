# -*- coding: utf-8 -*-
"""NR -- 30/10 : la surface Codex recoit un effort par taille, via la cle VERIFIEE dans la doc officielle
(config-reference.md) `model_reasoning_effort`, passee par `codex exec -c`. Fournisseur = openai (le rendu delegue
disait anthropic) ; modele None = profil de l'owner, aucun modele Codex mesure au census."""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_palier_effort as pe  # noqa: E402


def test_codex_modele_par_taille_sans_effort():
    """20/12 (owner) : Codex Free sans effort ; deux modeles joignables (models_cache.json 20/12)."""
    s, m, l = (pe.resoudre("codex", t) for t in "SML")
    assert (s["modele"], m["modele"], l["modele"]) == ("gpt-5.6-luna", "gpt-6-luna", "gpt-6-luna")
    assert not s["effort"] and not m["effort"] and not l["effort"]


def test_codex_fournisseur_openai():
    assert pe.FOURNISSEUR["codex"] == "openai"

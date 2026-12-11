"""Garde des identifiants de modeles Claude en fin de vie.

Liste unique : config/modeles_claude_fin_de_vie.json, relue a chaque appel.
Date de fin de vie future = AVERTISSEMENT ; atteinte ou passee = REFUS.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

# 10/12 - correction rouge bloc_1 : declaration lisible seule (classement sans le filet imports)
__FORGE_COLOR__ = "immunitaire/garde-modeles-fin-de-vie"

LISTE = Path(__file__).resolve().parents[1] / "config" / "modeles_claude_fin_de_vie.json"


def charger(liste: Path | None = None) -> list[dict]:
    """Entrees {id, fin_de_vie, successeur}. Liste absente ou illisible : l'erreur remonte (jamais « tout va bien »)."""
    return json.loads(Path(liste or LISTE).read_text(encoding="utf-8"))["modeles"]


def _juger(entree: dict, aujourdhui: date | None) -> dict:
    passee = (aujourdhui or date.today()) >= date.fromisoformat(entree["fin_de_vie"])
    return {**entree, "statut": "REFUS" if passee else "AVERTISSEMENT"}


def signaler(texte: str, aujourdhui: date | None = None, liste: Path | None = None) -> list[dict]:
    """Identifiants perimes cites dans un texte, y compris prefixes (`anthropic/`) ou suffixes d'effort (`-high`).

    Un suffixe numerique designe un autre identifiant : la version datee a sa propre entree.
    """
    return [
        _juger(e, aujourdhui)
        for e in charger(liste)
        if re.search(re.escape(e["id"]) + r"(?![A-Za-z0-9]|-\d)", texte)
    ]


def verifier_modele(modele: str, aujourdhui: date | None = None, liste: Path | None = None) -> dict:
    """Verdict pour un identifiant : statut OK, AVERTISSEMENT ou REFUS (+ successeur et date si perime)."""
    trouves = signaler(modele, aujourdhui, liste)
    return trouves[0] if trouves else {"id": modele, "statut": "OK"}

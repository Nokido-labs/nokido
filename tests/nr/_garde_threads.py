"""Garde NON bloquant des threads fuyants entre modules de tests (choix owner 14/11).

Logique de pytest-threadleak reimplementee, sans dependance : un module de tests qui laisse
un thread vivant pollue les suivants du meme processus (pre-vol job_78ff0afe59db : lecture
HUB_JWT_SECRET par forge_jwt_router depuis un thread d'un test anterieur, famille B). On
NOMME le fuyant et sa pile (d'ou il tourne), on ne fait jamais echouer un test : la mesure
du bruit precede toute bascule en garde bloquant.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

_PILE_MAX = 6


def instantane() -> set[int]:
    """Identifiants des threads vivants a cet instant."""
    return {t.ident for t in threading.enumerate() if t.ident is not None}


def _cible(t: threading.Thread) -> str:
    f = getattr(t, "_target", None)
    if f is None:
        return type(t).__module__ + "." + type(t).__qualname__ + ".run"
    return "%s.%s" % (getattr(f, "__module__", "?"), getattr(f, "__qualname__", repr(f)))


def _pile(ident: int) -> list[str]:
    cadre = sys._current_frames().get(ident)
    if cadre is None:
        return []
    lignes = traceback.extract_stack(cadre)[-_PILE_MAX:]
    return ["%s:%d %s" % (os.path.basename(c.filename), c.lineno, c.name) for c in lignes]


def fuyants(avant: set[int]) -> list[dict]:
    """Threads nes depuis `avant` et encore vivants (le thread courant exclu)."""
    courant = threading.get_ident()
    sortie = []
    for t in threading.enumerate():
        if t.ident is None or t.ident in avant or t.ident == courant or not t.is_alive():
            continue
        # Minuteur de pytest-timeout du test en cours : outil de la suite, pas une fuite (bruit mesure
        # au pre-vol job_78cd46c44b2d, threads_fuyants.jsonl).
        if t.name.startswith("pytest_timeout"):
            continue
        sortie.append({"nom": t.name, "daemon": bool(t.daemon), "cible": _cible(t), "pile": _pile(t.ident)})
    return sortie


def journaliser(module: str, liste: list[dict], chemin) -> None:
    """Ajoute une ligne JSONL ; MUET sur toute erreur (garde non bloquant)."""
    try:
        p = Path(chemin)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": round(time.time(), 3), "pid": os.getpid(), "module": module,
                                 "fuyants": liste}, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 - un journal de mesure ne fait jamais echouer un test
        pass

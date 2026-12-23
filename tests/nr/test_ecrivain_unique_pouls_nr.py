"""NR E-002 -- un seul ecrivain des pouls : `forge_heartbeat.beat_daemon`.

Vérifie que `app/forge_biblio_worker.py` ne rédige plus lui-même
`sandbox/biblio_worker.heartbeat` (pas de `write_text`/`open(..., "w")`
visant un `.heartbeat`), et que le pouls canonique reste lisible par
`forge_heartbeat.lire_pouls("biblio_worker")` avec un statut FRESH.

Les 3 autres cibles de la consigne sont laissées intactes, résultat (non
echec) explique dans le message de commit :
- `tools/forge_embed_worker_isolated.py` : wrapper Win32 Job Object lance
  en standalone, sans `nokido_agent` importable (pas d'amorce sys.path
  vers `nokido_agent.app`).
- `tools/forge_llama_worker_isolated.py` : idem, compte d'exécution isolé.
- `tools/forge_privileged_bridge.py` : son pouls est un timestamp brut
  (`sandbox/priv_bridge/.heartbeat`) lu par `daemon_alive()` en `float()`
  (L438-440) ; le format JSON de `beat_daemon` casserait ce lecteur.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE.parent), str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_heartbeat as hb  # noqa: E402

CIBLE_BIBLIO = RACINE / "app" / "forge_biblio_worker.py"

# Une ecriture directe vise un .heartbeat quand la ligne contient à la fois
# `.heartbeat` (chemin de pouls) et `write_text` ou `.open(` avec mode "w".
_ECRITURE_AD_HOC = re.compile(r"write_text|\.open\(")


def _source(chemin: Path) -> str:
    return chemin.read_text(encoding="utf-8")


def test_biblio_worker_ne_ecrit_plus_directement_son_pouls():
    """Aucune ecriture directe de .heartbeat dans forge_biblio_worker.py."""
    src = _source(CIBLE_BIBLIO)
    for ligne in src.splitlines():
        if ".heartbeat" in ligne and _ECRITURE_AD_HOC.search(ligne):
            pytest.fail(
                "ecriture ad hoc de .heartbeat dans forge_biblio_worker.py : "
                + ligne.strip()
            )


def test_pouls_biblio_lisible_fresh_via_canon(monkeypatch, tmp_path):
    """Le pouls canonique de biblio_worker est lisible par lire_pouls, statut FRESH."""
    d = tmp_path / "sandbox"
    d.mkdir()
    monkeypatch.setattr(hb, "_ROOT", tmp_path)
    hb.beat_daemon(
        "biblio_worker",
        interval_s=30,
        searxng_url="http://localhost:8080",
        last_cycle_stats={"reviewed": 1, "retry": 0, "error": 0},
    )
    p = hb.lire_pouls("biblio_worker")
    assert p["present"] is True
    assert p["lisible"] is True
    assert p["statut"] == "FRESH"
    assert p["contenu"].get("interval_s") == 30
    assert p["contenu"].get("searxng_url") == "http://localhost:8080"

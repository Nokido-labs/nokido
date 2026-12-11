# -*- coding: utf-8 -*-
"""NR 15/11 : un rapport docs/rapports/*.md livre dont les lignes sont des PLACEHOLDERS de gabarit
(« Description du probleme 1 », « TODO », « lorem », « <a completer> ») -> RAPPORT_CREUX (pas done),
cause dite. Un rapport reel, court mais concret, reste inchange (pas de faux positif)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import forge_task_executor as T  # noqa: E402


def _git(d, *a):
    return subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=60, check=True).stdout.strip()


def _depot(rapport: str):
    d = Path(tempfile.mkdtemp())
    _git(d, "init", "-q")
    (d / "app").mkdir()
    (d / "app" / "reel.py").write_text("x = 1\n", encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "init")
    avant = _git(d, "rev-parse", "HEAD")
    (d / "docs" / "rapports").mkdir(parents=True)
    (d / "docs" / "rapports" / "registre.md").write_text(rapport, encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "rapport")
    return str(d), avant


GABARIT = (
    "# Registre des decisions\n\n"
    "**Probleme 1**: Description du probleme 1\n\n"
    "**Decision 1**: Description de la decision 1\n\n"
    "**Probleme 2**: Description du probleme 2\n\n"
    "**Decision 2**: Description de la decision 2\n"
)

REEL_COURT = (
    "# Registre\n\n"
    "**Probleme 1**: le cache TTL expire a 60 s dans app/reel.py, d'ou des relectures.\n\n"
    "**Decision 1**: passer le TTL a 300 s, mesure sur 3 runs.\n"
)


def test_gabarit_vide_est_rapport_creux():
    d, avant = _depot(GABARIT)
    m = T._rapport_creux(d, (avant, 0))
    assert m and "RAPPORT_CREUX" in m
    assert "Description du probleme 1" in m


def test_rapport_reel_court_inchange():
    d, avant = _depot(REEL_COURT)
    assert T._rapport_creux(d, (avant, 0)) is None


def test_placeholder_todo_et_lorem_detectes():
    d, avant = _depot("# R\n\nTODO\n\nlorem ipsum dolor\n\n<a completer>\n")
    m = T._rapport_creux(d, (avant, 0))
    assert m and "RAPPORT_CREUX" in m


def test_verdict_juge_gabarit_pas_done():
    d, avant = _depot(GABARIT)
    ok, effet, _ = T._juger_livraison(True, "OK_DONE", d, (avant, 0))
    assert not ok and "RAPPORT_CREUX" in effet
    assert T.verdict_automatique(ok, effet, "OK_DONE", None) == "REJETEE"


def test_verdict_juge_rapport_reel_court_reste_done():
    d, avant = _depot(REEL_COURT)
    ok, effet, _ = T._juger_livraison(True, "OK_DONE", d, (avant, 0))
    assert "RAPPORT_CREUX" not in effet

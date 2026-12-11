"""NR KPI-FIX-2 : la garde RED ne se satisfait pas d'une negation ni d'un faux sha (audit S6, S7, P7)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from forge_kpi_methode import red_cite  # noqa: E402


@pytest.mark.parametrize("corps", [
    "pas de RED observé",
    "aucun RED",
    "aucun RED observé avant le code",
    "sans RED observé",
    "non vu rouge",
    "no red observed",
    "ligne 1\nPas de RED observe ici",
])
def test_negation_ne_compte_pas(corps):
    assert red_cite("fix(a): x", corps)["red_cite"] is False


@pytest.mark.parametrize("corps", ["red defaced", "red facade1x", "RED effaced"])
def test_faux_sha_ne_compte_pas(corps):
    assert red_cite("fix(a): x", corps)["red_cite"] is False


@pytest.mark.parametrize("corps", [
    "RED observé", "vu rouge", "red 1a2b3c4", "RED 1a2b3c4d5e6f",
    "pas de souci. RED observé", "ligne 1\nRED observe",
])
def test_temoins_positifs(corps):
    assert red_cite("fix(a): x", corps)["red_cite"] is True


@pytest.mark.parametrize("sujet", ["fix!: x", "fix(a)!: x", "feat!: x", "fix: x", "feat(a): x"])
def test_rupture_est_correctif(sujet):
    assert red_cite(sujet, "")["correctif"] is True


@pytest.mark.parametrize("sujet", ["Fix: x", "fixup! x", "feature: x", "docs: x", None])
def test_non_correctifs(sujet):
    assert red_cite(sujet, "RED observé")["correctif"] is False

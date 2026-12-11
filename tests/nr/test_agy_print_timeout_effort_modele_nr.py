"""NR 28/11 (mesure job_8a8f68c6 : gemini-4-carbon-high en tache S, 2 tours de 600 s coupes par --print-timeout,
RIEN_PRODUIT) : le palier du --print-timeout AGY double pour un modele de niveau high/xhigh/max, borne au palier L ;
les autres modeles et le forcage LAFORGE_AGY_PRINT_TIMEOUT_S sont inchanges."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_task_executor as T  # noqa: E402

S, M, L = (T.AGY_PRINT_TIMEOUT_PAR_TAILLE[k] for k in ("S", "M", "L"))


@pytest.mark.parametrize("modele", ["gemini-4-carbon-high", "claude-opus-5-5-max", "gemini-4-neon-xhigh"])
def test_modele_fort_double_le_palier(modele):
    assert T.print_timeout_agy_s(taille="S", env={}, modele=modele) == min(2 * S, L)


def test_double_borne_au_palier_l():
    assert T.print_timeout_agy_s(taille="L", env={}, modele="claude-opus-5-5-high") == L
    assert T.print_timeout_agy_s(taille="M", env={}, modele="claude-opus-5-5-high") == min(2 * M, L)


@pytest.mark.parametrize("modele", [None, "gemini-4-argon-low", "gemini-3.8-flash-medium", "gemini-pro-orchestrator"])
def test_autres_modeles_inchanges(modele):
    assert T.print_timeout_agy_s(taille="S", env={}, modele=modele) == S


def test_forcage_env_prime():
    assert T.print_timeout_agy_s(taille="S", env={"LAFORGE_AGY_PRINT_TIMEOUT_S": "300"},
                                 modele="gemini-4-carbon-high") == 300

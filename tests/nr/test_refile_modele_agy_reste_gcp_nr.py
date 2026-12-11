"""NR 28/11 (mesure job_2982c314 : tache `modele_agy: claude-opus-5-5-high` refilee ANTIGRAVITY_GCP -> ANTIGRAVITY a
05:05:26, lancee en gemini-3.8-flash-medium, « Individual quota reached… 126h », laissee pending chez une surface a sec) :
une tache qui porte la directive `modele_agy:` (choix owner PAR ROLE, lue sur le seul slot gcp) n'est jamais une
cible de repli hors ANTIGRAVITY_GCP."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE, RACINE / "app", RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import forge_task_executor as T  # noqa: E402


@pytest.fixture
def tout_sain(monkeypatch):
    monkeypatch.setattr(T, "_executeur_bat", lambda a: True)
    monkeypatch.setattr(T, "_executeur_suspendu", lambda a: False)
    monkeypatch.setattr(T, "_opencode_hors_quota", lambda a: False)
    monkeypatch.setattr(T, "statut_coupe_circuit", lambda a: ("CLOSED", None))
    monkeypatch.setattr(T, "surface_est_indisponible", lambda a: None)
    monkeypatch.setattr(T, "_modele_cible_agy_table", lambda a, t: "gemini-3.8-flash-medium")
    monkeypatch.setattr(T, "lire_pouls_boucle", lambda a: ("BAT", {"reclamation": "permise"}))
    monkeypatch.setattr(T, "_harness_vivant", lambda: (True, None))


DESC = "consigne:X.md@abc — taille: M\nmodele_agy: claude-sonnet-5-5-high"


@pytest.mark.parametrize("cible", ["ANTIGRAVITY", "AGY", "MISTRAL", "OPENCODE_DEFAUT"])
def test_directive_modele_agy_jamais_repliee_hors_gcp(tout_sain, cible):
    assert T._candidat_eligible(cible, desc=DESC) is False


def test_sans_directive_le_repli_reste_possible(tout_sain):
    assert T._candidat_eligible("ANTIGRAVITY", desc="consigne:X.md@abc — taille: M") is True

# -*- coding: utf-8 -*-
"""NR - diagnostic() dit l'etat REEL d'un nom present seulement dans Nokido.env (revue du 13/11).

diagnostic() classait NON_SERVI tout nom secret du fichier, sans lire LAFORGE_DOTENV_MODE : en mode observe (le
retour arriere prevu), get_secret servait pourtant la valeur. Et un nom reserve ferme, jamais servi par le fichier,
etait dit TROUVE. La regle vit desormais dans _etat_dotenv, pure ; ce NR n'ouvre ni coffre ni fichier .env.
"""
import inspect
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

FS = pytest.importorskip("forge_secrets", reason="forge_secrets non importable")


@pytest.fixture
def regles(monkeypatch):
    monkeypatch.setattr(FS, "est_un_secret", lambda nom: nom.startswith("SECRET_"))
    monkeypatch.setattr(FS, "NOMS_RESERVES", {"RESERVE_FERME", "RESERVE_TRANSITION"})
    monkeypatch.setattr(FS, "RESERVES_EN_TRANSITION", {"RESERVE_TRANSITION"})
    monkeypatch.delenv("LAFORGE_DOTENV_MODE", raising=False)


@pytest.mark.parametrize("nom, mode, attendu", [
    ("SECRET_X", "ferme", "NON_SERVI"),
    ("SECRET_X", "observe", "TROUVE"),
    ("SECRET_X", "observee", "NON_SERVI"),      # toute valeur inconnue vaut ferme
    ("REGLAGE_X", "ferme", "TROUVE"),
    ("REGLAGE_X", "observe", "TROUVE"),
    ("RESERVE_FERME", "observe", "NON_SERVI"),  # jamais servi par le fichier
    ("RESERVE_TRANSITION", "ferme", "TROUVE"),
])
def test_etat_dotenv(regles, nom, mode, attendu):
    assert FS._etat_dotenv(nom, mode) == (attendu, "dotenv")


def test_le_mode_est_lu_a_chaque_appel(regles, monkeypatch):
    assert FS._etat_dotenv("SECRET_X")[0] == "NON_SERVI"
    monkeypatch.setenv("LAFORGE_DOTENV_MODE", "observe")
    assert FS._etat_dotenv("SECRET_X")[0] == "TROUVE"


def test_diagnostic_utilise_la_regle():
    source = inspect.getsource(FS.diagnostic)
    assert "_etat_dotenv(nom)" in source

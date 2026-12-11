"""NR -- un livrable n'est SUCCESS que si les NR QU'IL APPORTE sont verts (consigne F, mesure du 20/11).

Lots ANTIGRAVITY 2b (`aed4a4598`) et A (`171dd40be`) rendus SUCCESS avec leurs propres NR rouges. Le juge rejoue
desormais CES SEULS fichiers tests/nr/*.py du diff, via le rejoueur EXISTANT du contrat tests_verts
(`_rejouer_contrat_tests`) : aucun second rejoueur. Git et pytest sont des doublures.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(60)

RACINE = Path(__file__).resolve().parents[2]
EFFET = "[effet observe] commits produits : 1 (500cbdf91..93826cfb7) ; fichiers non commites : 0"
NR = ["tests/nr/test_apporte_nr.py"]


def _module(monkeypatch, apportes, rejeu):
    spec = importlib.util.spec_from_file_location("livraison_rejoue_ses_nr_nr", RACINE / "tools" / "forge_task_executor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "_effet_observe", lambda workdir, avant: EFFET)
    monkeypatch.setattr(m, "_contenu_livre", lambda workdir, avant, autorises=None: None)
    monkeypatch.setattr(m, "_nr_apportes", lambda workdir, avant: list(apportes))
    appels = []

    def _rejouer(workdir, chemins, timeout=None):
        appels.append(list(chemins))
        return rejeu

    monkeypatch.setattr(m, "_rejouer_contrat_tests", _rejouer)
    return m, appels


def _juger(m, tmp_path):
    return m._juger_livraison(True, "travail livre", str(tmp_path), ("500cbdf91", 0))


def test_a_nr_apporte_vert_reste_success(monkeypatch, tmp_path):
    m, appels = _module(monkeypatch, NR, ("VERT", "3 tests passes"))
    ok, effet, _ = _juger(m, tmp_path)
    assert appels == [NR]
    assert ok is True, effet
    assert "NR_ROUGE_AU_COMMIT_VERT" not in effet


def test_b_nr_apporte_rouge_pas_success_et_tests_nommes(monkeypatch, tmp_path):
    m, _ = _module(monkeypatch, NR, ("ROUGE", "2/3 en echec (mod.test_a::test_un, mod.test_b::test_deux)"))
    ok, effet, _ = _juger(m, tmp_path)
    assert ok is False
    assert "NR_ROUGE_AU_COMMIT_VERT" in effet
    assert "test_un" in effet and "test_deux" in effet


def test_c_delai_depasse_illisible_jamais_vert(monkeypatch, tmp_path):
    m, _ = _module(monkeypatch, NR, ("ILLISIBLE", "rejeu hors delai (300s)"))
    ok, effet, _ = _juger(m, tmp_path)
    assert ok is False
    assert m._MARQUE_ILLISIBLE in effet and "hors delai" in effet
    assert "NR_ROUGE_AU_COMMIT_VERT" not in effet


def test_d_diff_sans_nr_inchange(monkeypatch, tmp_path):
    m, appels = _module(monkeypatch, [], ("ROUGE", "ne doit pas etre appele"))
    ok, effet, _ = _juger(m, tmp_path)
    assert appels == []
    assert ok is True, effet

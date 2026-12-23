# -*- coding: utf-8 -*-
"""Tests NR : garde de solde Mammouth, lot 2a (lecture serveur + sortie de quarantaine)."""
from __future__ import annotations

import json
import logging
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

import tools.forge_free_tier_census as census  # noqa: E402

FAUSSE_CLE = "sk-test-" + "z" * 24


@pytest.fixture(autouse=True)
def _bloquer_reseau(monkeypatch):
    """Aucun appel reseau autorise dans ces NR."""
    def _interdit(*args, **kwargs):
        raise AssertionError("Appel reseau interdit dans test_garde_solde_mammouth_lot2a_nr")

    monkeypatch.setattr(urllib.request, "urlopen", _interdit)


def test_lire_depense_serveur_mammouth_200_persiste_source_key_info(tmp_path):
    chemin = tmp_path / "mammouth_depense.json"
    t0 = datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc).timestamp()

    def lecteur_ok(url, en_tetes):
        assert url.endswith("/key/info") and "key=" not in url  # cle en Bearer seul (mesure 20/12 job_7036d64b6e4c)
        assert en_tetes.get("Authorization") == f"Bearer {FAUSSE_CLE}"
        assert en_tetes.get("User-Agent") == "nokido-census/1"
        return 200, json.dumps({"key": FAUSSE_CLE, "info": {"spend": 0.1234, "max_budget": 2.0}})

    val = census.lire_depense_serveur_mammouth(cle=FAUSSE_CLE, lecteur=lecteur_ok, chemin=chemin, maintenant=t0)
    assert val == pytest.approx(0.1234)
    etat = census.lire_etat_depense(chemin=chemin)
    assert etat["depense_usd"] == pytest.approx(0.1234)
    assert etat["source"] == "key_info"
    assert etat["plafond_serveur_usd"] == pytest.approx(2.0)
    assert FAUSSE_CLE not in chemin.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "statut,corps",
    [
        (403, '{"error": "forbidden"}'),
        (200, "{json_casse"),
        (200, json.dumps({"info": {"max_budget": 2.0}})),
    ],
)
def test_lire_depense_serveur_mammouth_erreurs_laissent_etat_inchange(tmp_path, caplog, statut, corps):
    chemin = tmp_path / "mammouth_depense.json"
    chemin.write_text(json.dumps({"depense_usd": 0.5, "releve_le": 1700000000}), encoding="utf-8")
    avant = chemin.read_text(encoding="utf-8")

    def lecteur(url, en_tetes):
        return statut, corps

    with caplog.at_level(logging.DEBUG):
        res = census.lire_depense_serveur_mammouth(cle=FAUSSE_CLE, lecteur=lecteur, chemin=chemin)

    assert res is None
    assert chemin.read_text(encoding="utf-8") == avant
    assert FAUSSE_CLE not in caplog.text


def test_garde_fou_a_cle_jamais_dans_journaux_exceptions_ni_etat(tmp_path, caplog):
    chemin = tmp_path / "mammouth_depense.json"

    def lecteur_exception(url, en_tetes):
        raise RuntimeError(f"echec reseau sur {url} avec {FAUSSE_CLE}")

    with caplog.at_level(logging.DEBUG):
        res = census.lire_depense_serveur_mammouth(cle=FAUSSE_CLE, lecteur=lecteur_exception, chemin=chemin)

    assert res is None
    assert FAUSSE_CLE not in caplog.text
    for rec in caplog.records:
        assert FAUSSE_CLE not in rec.getMessage()
    assert not chemin.exists()


def test_reverifier_quarantaine_etats(tmp_path):
    chemin = tmp_path / "mammouth_depense.json"
    t0 = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc).timestamp()

    # Aucune quarantaine
    assert census.reverifier_quarantaine(cle=FAUSSE_CLE, chemin=chemin, maintenant=t0) == "AUCUNE"

    # Quarantaine active -> ACTIVE sans appel du lecteur
    census.mettre_en_quarantaine("Budget exceeded", chemin=chemin, maintenant=t0)

    def lecteur_interdit(url, en_tetes):
        raise AssertionError("Le lecteur ne doit pas etre appele quand la quarantaine est active")

    assert (
        census.reverifier_quarantaine(
            cle=FAUSSE_CLE, lecteur=lecteur_interdit, chemin=chemin, maintenant=t0 + 3600
        )
        == "ACTIVE"
    )

    # Cooldown expire + 403 -> ILLISIBLE, quarantaine maintenue
    t_apres = t0 + 25 * 3600
    assert (
        census.reverifier_quarantaine(
            cle=FAUSSE_CLE, lecteur=lambda u, h: (403, "forbidden"), chemin=chemin, maintenant=t_apres
        )
        == "ILLISIBLE"
    )

    # Cooldown expire + depense >= seuil -> MAINTENUE (depuis mis a jour)
    assert (
        census.reverifier_quarantaine(
            cle=FAUSSE_CLE,
            lecteur=lambda u, h: (200, json.dumps({"info": {"spend": census.MAMMOUTH_SEUIL_DEPENSE_USD}})),
            chemin=chemin,
            maintenant=t_apres,
        )
        == "MAINTENUE"
    )
    etat_maint = census.lire_etat_depense(chemin=chemin)
    assert etat_maint["quarantaine"]["depuis"] == pytest.approx(t_apres)

    # Cooldown expire (mois suivant) + depense < seuil -> LEVEE
    t_mois_suivant = datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc).timestamp()
    assert (
        census.reverifier_quarantaine(
            cle=FAUSSE_CLE,
            lecteur=lambda u, h: (200, json.dumps({"info": {"spend": 0.05}})),
            chemin=chemin,
            maintenant=t_mois_suivant,
        )
        == "LEVEE"
    )
    etat_levee = census.lire_etat_depense(chemin=chemin)
    assert etat_levee["quarantaine"] is None

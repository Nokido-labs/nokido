# -*- coding: utf-8 -*-
"""Tests NR : garde de solde Mammouth (lot 1 — fonctions pures + etat)."""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

import tools.forge_free_tier_census as census  # noqa: E402


@pytest.fixture(autouse=True)
def _bloquer_reseau(monkeypatch):
    """Aucun appel reseau autorise dans ces NR."""
    def _interdit(*args, **kwargs):
        raise AssertionError("Appel reseau interdit dans test_garde_solde_mammouth_nr")

    monkeypatch.setattr(urllib.request, "urlopen", _interdit)


def test_parser_depense_usd():
    assert census.parser_depense_usd("1.2e-05") == pytest.approx(1.2e-5)
    assert census.parser_depense_usd("  0.00068 ") == pytest.approx(0.00068)
    assert census.parser_depense_usd(0.5) == pytest.approx(0.5)
    assert census.parser_depense_usd(0) == 0.0
    assert census.parser_depense_usd(None) is None
    assert census.parser_depense_usd("") is None
    assert census.parser_depense_usd("abc") is None
    assert census.parser_depense_usd("-1") is None
    assert census.parser_depense_usd(-0.1) is None
    assert census.parser_depense_usd("nan") is None
    assert census.parser_depense_usd("inf") is None


def test_relever_depense_mammouth_absent_ne_modifie_rien(tmp_path):
    chemin = tmp_path / "mammouth_depense.json"
    assert census.lire_etat_depense(chemin=chemin) == {}
    assert census.relever_depense_mammouth({"content-type": "application/json"}, chemin=chemin) is None
    assert not chemin.exists()

    chemin.write_text(json.dumps({"depense_usd": 0.42, "releve_le": 1700000000}), encoding="utf-8")
    avant = chemin.read_text(encoding="utf-8")
    assert census.relever_depense_mammouth({"x-litellm-key-spend": "invalide"}, chemin=chemin) is None
    assert chemin.read_text(encoding="utf-8") == avant


def test_relever_depense_mammouth_casse_et_non_regression_mensuelle(tmp_path):
    chemin = tmp_path / "mammouth_depense.json"
    t1 = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc).timestamp()
    t2 = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc).timestamp()
    t_mois_suivant = datetime(2026, 12, 1, 0, 5, tzinfo=timezone.utc).timestamp()

    v1 = census.relever_depense_mammouth({"X-LiteLLM-Key-Spend": "0.50"}, chemin=chemin, maintenant=t1)
    assert v1 == pytest.approx(0.50)

    # Meme mois : valeur plus basse ignoree (on garde 0.50)
    v2 = census.relever_depense_mammouth({"x-litellm-key-spend": "0.20"}, chemin=chemin, maintenant=t2)
    assert v2 == pytest.approx(0.50)
    assert census.lire_etat_depense(chemin=chemin)["depense_usd"] == pytest.approx(0.50)

    # Mois suivant : valeur plus basse acceptee (renouvellement)
    v3 = census.relever_depense_mammouth({"x-litellm-key-spend": "0.05"}, chemin=chemin, maintenant=t_mois_suivant)
    assert v3 == pytest.approx(0.05)
    assert census.lire_etat_depense(chemin=chemin)["depense_usd"] == pytest.approx(0.05)


def test_classer_refus_mammouth():
    assert census.classer_refus_mammouth(402, "payment required") == "SOLDE"
    assert census.classer_refus_mammouth(403, "Budget has been exceeded") == "SOLDE"
    assert census.classer_refus_mammouth(403, "model not allowed for this key") == "PERMISSION"
    assert census.classer_refus_mammouth(401, "invalid api key") == "PERMISSION"
    assert census.classer_refus_mammouth(500, "internal error") == "AUTRE"


def test_quarantaine_active_cooldown_et_mois(tmp_path):
    chemin = tmp_path / "mammouth_depense.json"
    t0 = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc).timestamp()
    census.relever_depense_mammouth({"x-litellm-key-spend": "1.90"}, chemin=chemin, maintenant=t0)
    census.mettre_en_quarantaine("Budget exceeded", chemin=chemin, maintenant=t0)

    etat = census.lire_etat_depense(chemin=chemin)
    assert etat["depense_usd"] == pytest.approx(1.90)
    assert census.quarantaine_active(etat, maintenant=t0 + 3600) == (True, "Budget exceeded")
    assert census.quarantaine_active(etat, maintenant=t0 + 25 * 3600) == (False, "A_REVERIFIER")

    t_mois_suivant = datetime(2026, 12, 1, 0, 5, tzinfo=timezone.utc).timestamp()
    assert census.quarantaine_active(etat, maintenant=t_mois_suivant) == (False, "A_REVERIFIER")
    assert census.quarantaine_active({}) == (False, "")


def test_verifier_appel_mammouth_garde_solde():
    catalogue = {
        "modeles": {
            "gpt-4.1-mini": {
                "prix_entree_usd_mtok": 100.0,
                "prix_sortie_usd_mtok": 100.0,
            }
        }
    }
    # Etat vide : comportement strictement inchange
    ok_vide, raison_vide, cout_vide = census.verifier_appel_mammouth(
        "gpt-4.1-mini", 400, 100, catalogue, etat={}
    )
    assert ok_vide is True
    assert raison_vide == "ok"
    assert cout_vide is not None and cout_vide > 0.01

    # Quarantaine active -> refus immediat
    # 21/11 : quarantaine RECENTE -- elle ne vaut que < 24 h (MAMMOUTH_COOLDOWN_QUARANTAINE_S) ; une date fixe (20/11 10:00)
    # faisait pourrir le test le lendemain (rouge sur alpha e5cda314f, job_f9b0e65505a9).
    t0 = __import__("time").time() - 60
    etat_q = {"quarantaine": {"depuis": t0, "motif": "solde epuise"}}
    ok_q, raison_q, cout_q = census.verifier_appel_mammouth(
        "gpt-4.1-mini", 400, 100, catalogue, etat=etat_q
    )
    assert ok_q is False
    assert "quarantaine solde" in raison_q
    assert cout_q is None

    # Depense 1.79 $ + cout > 1.80 $ -> refus
    etat_seuil = {"depense_usd": 1.79}
    ok_s, raison_s, cout_s = census.verifier_appel_mammouth(
        "gpt-4.1-mini", 400, 100, catalogue, etat=etat_seuil
    )
    assert ok_s is False
    assert "1.80" in raison_s
    assert cout_s == pytest.approx(cout_vide)

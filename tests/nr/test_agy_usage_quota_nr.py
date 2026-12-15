"""NR : adaptateur quota AGY reel dans forge_quota_tracker (consigne adaptateur_quota_agy_usage.md).

Livre par OPENCODE_GPTOSS (da218956b), corrige le 13/12 :
- un releve SANS horodatage de capture n'est jamais frais (avant : `observed_at` absent -> l'heure de lecture) ;
- le statut se calcule PAR FAMILLE de buckets (gemini-* / 3p-*) : un quota Claude/GPT epuise ne bloque plus Gemini ;
- une famille sans bucket lu -> inconnu, jamais ok (liste blanche) ;
- registre `surfaces_indisponibles.json` injecte (tmp_path) : le NR ne depend plus de l'etat vivant ;
- chaque test sur `_fetch_agy_models_quota` exige un resultat NON VIDE (une boucle sur {} passait).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RACINE), os.path.join(str(RACINE), "tools"), os.path.join(str(RACINE), "app")]

import forge_quota_tracker as qt  # noqa: E402

MAINTENANT = 1_797_140_000.0
FIXTURE = RACINE / "tests" / "fixtures" / "agy_usage_1_5_30.json"


def _echantillon(observed_at=None) -> dict:
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if observed_at is not None:
        doc["observed_at"] = observed_at
    return doc


def _doc(buckets) -> dict:
    return {"observed_at": MAINTENANT - 60, "command": {"data": {"groups": [{"name": "G", "buckets": buckets}]}}}


def _fetch(doc, tmp_path):
    res = qt._fetch_agy_models_quota(doc_usage=doc, maintenant=MAINTENANT,
                                      indispo_file=tmp_path / "surfaces_indisponibles.json")
    assert res, "aucun modele AGY suivi : le NR ne prouverait rien"
    return res


def test_fixture_sans_adresse_email():
    assert "@" not in FIXTURE.read_text(encoding="utf-8")


def test_json_reel_deux_groupes_lus():
    releve = qt.lire_agy_usage(_echantillon(), maintenant=MAINTENANT)
    assert releve["etat"] != "ILLISIBLE"
    assert len(releve["groupes"]) == 2, releve["groupes"]
    assert len(releve["buckets"]) == 4, releve["buckets"]
    for b in releve["buckets"]:
        assert b["remaining_fraction"] == 1.0, b
        assert b["etat"] == "VRAI", b
    assert "@" not in json.dumps(releve, ensure_ascii=False)


def test_adresse_email_en_entree_jamais_en_sortie():
    """IDN-PRIV-001 : l'entree porte des adresses (racine, groupe, bucket) ; la sortie n'en garde aucune."""
    doc = _doc([{"id": "gemini-5h", "window": "5h", "remaining_fraction": 1, "reset_time": "2026-12-13T09:00:00Z",
                 "account": "compte.test@example.invalid"}])
    doc["account"] = {"email": "compte.test@example.invalid"}
    doc["command"]["data"]["user"] = "compte.test@example.invalid"
    doc["command"]["data"]["groups"][0]["owner"] = "compte.test@example.invalid"
    assert "@" in json.dumps(doc)
    releve = qt.lire_agy_usage(doc, maintenant=MAINTENANT)
    assert releve["buckets"], releve
    assert "@" not in json.dumps(releve, ensure_ascii=False)


def test_sans_horodatage_de_capture_observed_at_illisible():
    releve = qt.lire_agy_usage(_echantillon(), maintenant=MAINTENANT)
    assert releve["observed_at"] == "ILLISIBLE"


def test_json_invalide_illisible():
    assert qt.lire_agy_usage({"command": "pas un dict"}, maintenant=MAINTENANT)["etat"] == "ILLISIBLE"
    assert qt.lire_agy_usage("pas un dict du tout", maintenant=MAINTENANT)["etat"] == "ILLISIBLE"


def test_bucket_sans_remaining_fraction_illisible_jamais_disponible():
    releve = qt.lire_agy_usage(_doc([{"id": "gemini-weekly", "window": "weekly",
                                      "reset_time": "2026-12-19T09:00:00Z"}]), maintenant=MAINTENANT)
    b = releve["buckets"][0]
    assert b["remaining_fraction"] == "ILLISIBLE"
    assert b["etat"] == "ILLISIBLE"


def test_remaining_zero_epuise_et_entier_un_vaut_1_0():
    releve = qt.lire_agy_usage(_doc([
        {"id": "gemini-5h", "window": "5h", "remaining_fraction": 0, "reset_time": "2026-12-13T09:00:00Z"},
        {"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 1, "reset_time": "2026-12-19T09:00:00Z"},
    ]), maintenant=MAINTENANT)
    zero, un = releve["buckets"]
    assert (zero["remaining_fraction"], zero["etat"]) == (0.0, "FAUX")
    assert (un["remaining_fraction"], un["etat"]) == (1.0, "VRAI")


def test_fetch_releve_frais_tout_disponible_ok(tmp_path):
    res = _fetch(_echantillon(observed_at=MAINTENANT - 60), tmp_path)
    for m, info in res.items():
        assert info == {"status": "ok", "source": "agy_usage"}, (m, info)


def test_fetch_releve_sans_horodatage_jamais_frais(tmp_path):
    res = _fetch(_echantillon(), tmp_path)
    for m, info in res.items():
        assert info.get("source") != "agy_usage", (m, info)
        assert info["status"] == "inconnu", (m, info)


def test_fetch_releve_perime_inconnu(tmp_path):
    res = _fetch(_echantillon(observed_at=MAINTENANT - 8 * 3600.0), tmp_path)
    for m, info in res.items():
        assert info["status"] == "inconnu", (m, info)


def test_fetch_familles_isolees(tmp_path):
    res = _fetch(_doc([
        {"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 1, "reset_time": "2026-12-19T09:00:00Z"},
        {"id": "3p-5h", "window": "5h", "remaining_fraction": 0, "reset_time": "2026-12-13T09:00:00Z"},
    ]), tmp_path)
    gemini = {m: i for m, i in res.items() if m.lower().startswith("gemini")}
    tiers = {m: i for m, i in res.items() if not m.lower().startswith("gemini")}
    assert gemini, "aucun modele gemini suivi"
    for m, info in gemini.items():
        assert info["status"] == "ok", (m, info)
    for m, info in tiers.items():
        assert info["status"] == "quota_reached", (m, info)


def test_fetch_famille_sans_bucket_inconnu_jamais_ok(tmp_path):
    res = _fetch(_doc([
        {"id": "3p-weekly", "window": "weekly", "remaining_fraction": 1, "reset_time": "2026-12-19T09:00:00Z"},
    ]), tmp_path)
    gemini = {m: i for m, i in res.items() if m.lower().startswith("gemini")}
    assert gemini
    for m, info in gemini.items():
        assert info["status"] == "inconnu", (m, info)


def test_fetch_bucket_inconnu_ne_parle_d_aucun_modele(tmp_path):
    res = _fetch(_doc([
        {"id": "autre-chose", "window": "5h", "remaining_fraction": 0, "reset_time": "2026-12-13T09:00:00Z"},
    ]), tmp_path)
    for m, info in res.items():
        assert info["status"] == "inconnu", (m, info)

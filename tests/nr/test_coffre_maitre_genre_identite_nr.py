"""NR 24/11 : FORGE_MCP_TOKEN (jeton maitre) est du genre identite pour le coffre cloisonne.

Mesure 24/11 (job_aa99621f9a12) : sous LaForgeSbxOffline le maitre etait LISIBLE et JAMAIS observe -- le genre
identite ne couvrait que FORGE_TOKEN_*, alors que forge_hub_client._resoudre_jeton retombe sur FORGE_MCP_TOKEN en
dernier recours. Sans observation, impossible de savoir qui casserait au refus (etape suivante : jeton de job
echange RFC 8693 + DPoP RFC 9449, choix owner « Progressif », consigne « conforme RFC »).
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
from app import forge_secrets as FS  # noqa: E402


def _bac(monkeypatch, tmp_path):
    j = tmp_path / "obs.jsonl"
    monkeypatch.setattr(FS, "_JOURNAL_OBSERVATIONS", j)
    monkeypatch.setattr(FS, "_compte_du_jeton", lambda: "LaForgeSbxOffline")
    monkeypatch.setattr(FS, "_principal_exempte", lambda: None)
    monkeypatch.setenv("NOKIDO_COMPTES_BAC", "LaForgeSbxOffline,LaForgeSbxOnline")
    return j


def test_maitre_lu_depuis_le_bac_est_observe(monkeypatch, tmp_path):
    j = _bac(monkeypatch, tmp_path)
    ok, raison = FS.observer_lecture_cloisonnee("FORGE_MCP_TOKEN")
    assert ok is True and raison == "aurait_refuse:bac_ring_le_3"
    lignes = [json.loads(l) for l in j.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lignes) == 1 and lignes[0]["cle"] == "FORGE_MCP_TOKEN"
    assert not ({"valeur", "value", "secret"} & set(lignes[0]))


def test_maitre_hors_bac_reste_ok(monkeypatch, tmp_path):
    _bac(monkeypatch, tmp_path)
    monkeypatch.setattr(FS, "_compte_du_jeton", lambda: "user")
    assert FS.observer_lecture_cloisonnee("FORGE_MCP_TOKEN") == (True, "ok")


def test_cle_provider_reste_hors_genre(monkeypatch, tmp_path):
    _bac(monkeypatch, tmp_path)
    assert FS.observer_lecture_cloisonnee("GROQ_API_KEY") == (True, "ok")

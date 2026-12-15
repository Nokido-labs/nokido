"""NR IDN-NOM-001 / IDN-NOM-002 / IDN-AGY-001 : gabarit de nommage des clients OAuth pre-inscrits
et pre-inscription de `nkc_agy_cli_oauth_interactif`.
"""
import json
from pathlib import Path

from app import forge_oauth_clients as C


def test_clients_preinscrits_hors_derogation_conformes():
    hors_derogation = [cid for cid in C.CLIENTS_PREINSCRITS if cid not in C.DEROGATION_GABARIT_NKC]
    assert hors_derogation, "au moins un client pre-inscrit doit suivre le gabarit"
    for cid in hors_derogation:
        assert C.client_id_conforme(cid), f"{cid} doit respecter le gabarit IDN-NOM-001/002"


def test_nkc_agy_cli_oauth_interactif_present_public_redirection():
    preinscrits = C.clients_preinscrits()
    assert "nkc_agy_cli_oauth_interactif" in preinscrits
    client = preinscrits["nkc_agy_cli_oauth_interactif"]
    assert client["token_endpoint_auth_method"] == "none"
    assert client["redirect_uris"] == ["https://antigravity.google/oauth-callback"]
    assert client["preinscrit"] is True


def test_client_id_conforme_refuse_invalides():
    assert not C.client_id_conforme("nkc_agy_cli_oauth_user@example.com")
    assert not C.client_id_conforme("nkc_agy_cli_oauth_S-1-5-21-1")
    assert not C.client_id_conforme("nkc_agy_cli_dcr_interactif")
    assert not C.client_id_conforme("nkc_AGY_cli_oauth_interactif")


def test_registre_identite_oauth_agy_cli_interactif():
    chemin = Path(__file__).resolve().parent.parent.parent / "config" / "agent_identities.json"
    agents = json.loads(chemin.read_text(encoding="utf-8"))["agents"]
    entree = agents.get("OAUTH_NKC_AGY_CLI_OAUTH_INTERACTIF")
    assert entree is not None
    assert entree["surface"] == "interactive"
    assert entree["ring"] == 1

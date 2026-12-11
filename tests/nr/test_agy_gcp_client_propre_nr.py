"""NR 27/11 : agy-gcp (Vertex AI ADC) a son PROPRE client OAuth pre-inscrit, distinct d'agy et des slots headless.

Owner : « creer un profil distinct via son alias pour le raccorder au mcp proprement ». Sans client propre, agy-gcp
reprenait le client DCR d'agy (abonnement) : provenance, ring et quota de deux surfaces confondus.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_oauth_clients as oc  # noqa: E402


def test_agy_gcp_client_public_distinct():
    c = oc.CLIENTS_PREINSCRITS.get("nkc_agy_gcp")
    assert c, "client nkc_agy_gcp absent"
    assert c["token_endpoint_auth_method"] == "none"
    assert c["redirect_uris"] == ["https://antigravity.google/oauth-callback"]
    autres = {k for k in oc.CLIENTS_PREINSCRITS if k.startswith("nkc_agy")} - {"nkc_agy_gcp"}
    assert "nkc_agy_headless_1" in autres
    assert all(oc.CLIENTS_PREINSCRITS[k]["client_name"] != c["client_name"] for k in autres)

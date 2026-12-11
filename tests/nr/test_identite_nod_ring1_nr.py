"""NR 04/12 (decision owner, AskUserQuestion : « Identite Nod ring 1 ») : Nod lisait les ressources du hub avec le jeton
generique FORGE_MCP_TOKEN (ring 4) ; le catalogue des ressources exige ring <= 1, d'ou -32002 « Resource not found »
(refus VOULU par la politique). Remede : une identite NOD dediee, ring 1, jeton propre au coffre (FORGE_TOKEN_NOD),
tracable par provenance et revocable seule -- jamais l'abaissement de ring_max des ressources.
"""
from __future__ import annotations

import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _registre() -> dict:
    return json.loads((RACINE / "config" / "agent_identities.json").read_text(encoding="utf-8"))["agents"]


def test_nod_est_declare_ring_1_avec_jeton_direct():
    nod = _registre().get("NOD")
    assert nod, "identite NOD absente du registre"
    assert nod.get("ring") == 1
    assert nod.get("jeton_direct") is not False
    assert nod.get("mailbox") == "NOD"


def test_nod_est_charge_par_le_guichet_des_jetons():
    from nokido_agent.app import forge_auth_tokens as fat

    assert "NOD" in fat._agents_connus()


def test_les_ressources_restent_reservees_au_ring_1():
    """Le remede n'est PAS d'ouvrir les ressources au ring 4."""
    src = (RACINE / "app" / "forge_mcp_ressources.py").read_text(encoding="utf-8")
    assert '"ring_max": 4' not in src and "'ring_max': 4" not in src

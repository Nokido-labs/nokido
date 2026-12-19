"""NR BUS-T03 : un fait ne voyage jamais en datagramme (canal TELEMETRY)."""
import pytest

from app import forge_critical_events as fce

ID = {"nom": "agent_test", "ring": 2, "llm": False}


def _env(kind):
    return {"kind": kind, "channel": "TELEMETRY", "payload": {}}


@pytest.mark.parametrize("kind", ["CLAIM", "DECISION", "TACHE_TRANSITION", "PROPOSITION", "PREUVE_NR", "LEDGER"])
def test_fiable_refuse_en_datagramme(kind):
    r = fce.admettre(_env(kind), ID)
    assert r["ack"] is False
    assert r["code"] == "BUS_ERR_KIND_FIABLE_TELEMETRY"


def test_kind_inconnu_refuse_en_datagramme():
    r = fce.admettre(_env("KIND_JAMAIS_VU"), ID)
    assert r["ack"] is False
    assert r["code"] == "BUS_ERR_KIND_INCONNU_DATAGRAMME"


def test_ephemere_passe_les_gardes_datagramme():
    r = fce.admettre(_env("HEARTBEAT"), ID)
    # Pas de refus de classement ; TELEMETRY n'a pas de support reel -> refus de canal non raccorde, jamais de kind.
    assert r.get("code") not in ("BUS_ERR_KIND_FIABLE_TELEMETRY", "BUS_ERR_KIND_INCONNU_DATAGRAMME")

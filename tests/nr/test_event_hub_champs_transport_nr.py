"""NR -- outil hub `event` : champs de TRANSPORT ignores, champ inconnu du client refuse (essai reel 16/12).

Essai REEL apres restart (hub pid 20560) : `event publish channel=EVENTS` rendait
`BUS_ERR_SCHEMA champ inconnu : _br_agent, _br_ts, explanation`. Le hub injecte `_br_*` (pont) et `explanation`
(exige par le contrat de TOUT outil) dans les arguments : ce sont des champs de transport, pas du message. Ils sont
retires avant `admettre` ; tout autre champ inconnu reste refuse (liste blanche de l'admission intacte).
"""
from __future__ import annotations

import json

import pytest

from nokido_agent.app import forge_critical_events as fce


@pytest.fixture(autouse=True)
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical_events.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False)


_ARGS = {"action": "publish", "channel": "EVENTS", "kind": "essai", "payload": {"a": 1},
         "explanation": "pourquoi cet appel", "_br_agent": "OAUTH_X", "_br_ts": 1797437600.0}


def test_champs_de_transport_ignores():
    r = json.loads(fce.admettre_depuis_hub(dict(_ARGS), "agt_claude", 1))
    assert r.get("ack") is True, r


def test_champ_inconnu_du_client_toujours_refuse():
    r = json.loads(fce.admettre_depuis_hub(dict(_ARGS, inconnu=1), "agt_claude", 1))
    assert r.get("ack") is False and r.get("code") == "BUS_ERR_SCHEMA", r
    assert "inconnu" in r.get("motif", "") and "_br_agent" not in r.get("motif", ""), r


def test_payload_en_chaine_json_decode_par_le_hub():
    """Essai REEL post-restart 2 (hub pid 23016) : un client MCP au schema en cache envoie `payload` en CHAINE JSON
    -> `BUS_ERR_SCHEMA payload non objet`. Le hub decode une chaine qui est un OBJET JSON ; toute autre chaine reste
    refusee."""
    ok = json.loads(fce.admettre_depuis_hub(dict(_ARGS, payload='{"a": 1}'), "agt_claude", 1))
    assert ok.get("ack") is True, ok
    ko = json.loads(fce.admettre_depuis_hub(dict(_ARGS, payload="pas du json"), "agt_claude", 1))
    assert ko.get("ack") is False and ko.get("code") == "BUS_ERR_SCHEMA", ko
    ko2 = json.loads(fce.admettre_depuis_hub(dict(_ARGS, payload="[1, 2]"), "agt_claude", 1))
    assert ko2.get("ack") is False and ko2.get("code") == "BUS_ERR_SCHEMA", ko2


def test_historique_ignore_aussi_le_transport():
    r = json.loads(fce.historique_depuis_hub({"action": "history", "channel": "STATE", "explanation": "x",
                                              "_br_agent": "OAUTH_X", "_br_ts": 1.0}))
    assert r.get("canal") == "STATE", r

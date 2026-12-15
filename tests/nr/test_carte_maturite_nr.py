"""Tests NR pour la carte de maturite NTP (preuves_depuis_registres + carte_maturite)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.forge_capability_crosswalk import carte_maturite, preuves_depuis_registres


def _faux_niveau(preuves: dict, target_ntp=None) -> dict:
    ordre = ("envisagee", "declaree", "specifiee", "implementee", "atteignable", "observee")
    verified = -1
    trou = None
    for idx, cle in enumerate(ordre):
        val = preuves.get(cle, "UNKNOWN")
        if val is True:
            verified = idx
        else:
            trou = {"niveau": cle, "etat": val if val is not None else "UNKNOWN"}
            break
    return {
        "verified_ntp": verified if verified >= 0 else None,
        "target_ntp": target_ntp,
        "trou": trou,
    }


def test_preuves_positif_complet():
    cap = {
        "id": "CAP-ask",
        "tool": "ask",
        "handler": {"module": "app/hub.py", "fonction": "handle_ask", "ligne": 10},
        "reachable_from": {"ring_min": 1, "au_catalogue": True},
        "calls_au_gel": 3,
        "tests": ["tests/test_ask.py"],
    }
    contrat = {
        "preconditions": ["hub_vivant"],
        "expected_effect": "reponse_modele",
        "acceptance_criteria": ["status == 200"],
    }
    atteign = {"etat": "PROVEN"}
    promesse = {"promise_ref": "PROM-1", "owner_organ": "Cortex/Hub"}

    p = preuves_depuis_registres(cap, contrat, atteign, promesse)
    assert p == {
        "envisagee": True,
        "declaree": True,
        "specifiee": True,
        "implementee": True,
        "atteignable": True,
        "observee": True,
    }


def test_mention_test_seule_ne_prouve_pas_specifiee():
    cap = {
        "id": "CAP-ping",
        "tool": "ping",
        "tests": ["tests/test_ping.py"],
        "handler": {"module": "app/hub.py", "fonction": "handle_ping", "ligne": 5},
    }
    p = preuves_depuis_registres(cap, None, None, None)
    assert "specifiee" not in p


def test_donnee_absente_jamais_false():
    p = preuves_depuis_registres(None, None, None, None)
    assert p == {}
    for val in p.values():
        assert val is not False
    calc = _faux_niveau(p)
    assert calc["trou"] == {"niveau": "envisagee", "etat": "UNKNOWN"}


def test_carte_maturite_sans_promesse_et_promesses_orphelines():
    capacites = {
        "CAP-inv": {
            "id": "CAP-inv",
            "tool": "inv",
            "calls_au_gel": 2,
            "handler": {"module": "m.py", "fonction": "handle_inv", "ligne": 1},
            "reachable_from": {"ring_min": 0, "au_catalogue": True},
        },
        "CAP-prom": {
            "id": "CAP-prom",
            "tool": "prom",
            "calls_au_gel": 1,
            "handler": {"module": "m.py", "fonction": "handle_prom", "ligne": 2},
            "reachable_from": {"ring_min": 0, "au_catalogue": True},
        },
    }
    promesses = {
        "PROM-OK": {
            "promise_ref": "PROM-OK",
            "capability_id": "CAP-prom",
            "owner_organ": "Cortex/Hub",
            "target_ntp": 5,
        },
        "PROM-ORPH": {
            "promise_ref": "PROM-ORPH",
            "titre": "Promesse sans capacite ni organe",
        },
    }

    res = carte_maturite(capacites, {}, {}, promesses, _faux_niveau)

    assert len(res["capacites"]) == 2
    assert [x["capability_id"] for x in res["sans_promesse"]] == ["CAP-inv"]
    assert [x["promise_ref"] for x in res["promesses_orphelines"]] == ["PROM-ORPH"]


def test_cap_declaree_vaut_envisagee_et_calls_non_numerique():
    p = preuves_depuis_registres(
        {"id": "CAP-1", "tool": "mon_outil", "calls_au_gel": "invalide"},
        None,
        None,
        None,
    )
    assert p.get("envisagee") is True
    assert p.get("declaree") is True
    assert "observee" not in p

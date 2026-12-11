"""NR : l'escalade de la coagulation porte la CAUSE REELLE d'une embolie.

Emetteur : tools/forge_organ_pulse.py `_alert` (persist "organ_pulse:heartbeat").
Forme reelle d'un point du pouls (forge_organ_pulse.pulse, points[name]) :
    {"status": "embolie", "detail": "lag max récent=2720ms (...)"}
Le test construit le payload PAR LE CODE DE L'EMETTEUR (persist capture), puis le fait
lire a tools/forge_coagulation._cause_escalade. Il ne recopie pas le vocabulaire.
"""
import json
import sys
import types

import pytest

from tools import forge_coagulation as coag
from tools import forge_organ_pulse as op


def _pouls_embolie():
    """Forme de sortie de pulse() : points[name] = dict status/detail."""
    points = {
        "event_loop": {"status": "embolie", "detail": "lag max récent=2720ms (4 pic(s) >= 1800ms en 10min)"},
        "phantom_services": {"status": "warn",
                             "detail": "heartbeat fige (pid vivant, boucle morte): ['NokidoTaskExecutor']"},
        "hub": {"status": "clear", "detail": "ok"},
    }
    return {"verdict": "embolie", "embolies": ["event_loop"], "warns": ["phantom_services"], "points": points}


@pytest.fixture
def persist_capte(monkeypatch, tmp_path):
    """Stub de forge_critical_events.persist : capture le payload que l'emetteur ecrit."""
    captures = []

    def persist(kind, severity, payload):
        captures.append({"kind": kind, "severity": severity, "payload": payload})

    fake_ce = types.ModuleType("nokido_agent.app.forge_critical_events")
    fake_ce.persist = persist
    fake_ce.alerter_owner = lambda *a, **k: "stub"
    fake_end = types.ModuleType("nokido_agent.app.forge_endocrine")
    fake_end.release = lambda *a, **k: None
    for nom, mod in {
        "nokido_agent": types.ModuleType("nokido_agent"),
        "nokido_agent.app": types.ModuleType("nokido_agent.app"),
        "nokido_agent.app.forge_critical_events": fake_ce,
        "nokido_agent.app.forge_endocrine": fake_end,
    }.items():
        monkeypatch.setitem(sys.modules, nom, mod)
    monkeypatch.setattr(op, "PULSE_LOG", tmp_path / "organ_pulse.log")
    monkeypatch.setattr(op, "ESCALADE_ETAT", tmp_path / "organ_pulse_escalade.json")
    return captures


def test_payload_emis_porte_le_detail_de_la_cause(persist_capte):
    """L'emetteur transmet a la coagulation le detail des points en embolie."""
    op._alert(_pouls_embolie())
    assert persist_capte, "l'emetteur n'a rien persiste"
    payload = persist_capte[-1]["payload"]
    assert "event_loop" in json.dumps(payload.get("points", {}), ensure_ascii=False)
    assert "lag max" in json.dumps(payload.get("points", {}), ensure_ascii=False)


def test_escalade_affiche_la_cause_de_lembolie(persist_capte):
    """Bout en bout : l'alerte coagulation contient le nom du point et son detail reel."""
    op._alert(_pouls_embolie())
    ev = {"kind": persist_capte[-1]["kind"], "severity": "high", "payload": persist_capte[-1]["payload"]}
    cause = coag._cause_escalade(ev)
    assert "cause: ILLISIBLE" not in cause
    assert "event_loop" in cause
    assert "lag max" in cause


def test_repli_chaine_et_dict_detail_inchanges():
    """Non-regression : la forme {"detail": ...} et le texte non JSON gardent leur lecture."""
    assert coag._cause_escalade({"kind": "self_care", "payload": {"detail": "panne X"}}) == "panne X"
    assert coag._cause_escalade({"kind": "x", "payload": "pas du json"}) == "cause: ILLISIBLE"

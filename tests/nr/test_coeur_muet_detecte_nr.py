"""NR E-008 (matrice bus) -- un participant prive du tick central le DETECTE, le declare au journal et alerte.

Seules les TRANSITIONS s'emettent (jamais chaque tick) : vers `echappement` -> RYTHME_ECHAPPEMENT + incident
COEUR_INACCESSIBLE (dedoublonne : N organes = 1 incident non traite) ; retour `sinusal` -> RYTHME_SINUSAL_RETROUVE.
On constate « impossible de s'accorder », jamais « coeur mort » (STALE != DEAD) : la cause appartient au diagnostic.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE.parent), str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from nokido_agent.app import forge_cardiac_node as coeur  # noqa: E402
from nokido_agent.app import forge_critical_events as fce  # noqa: E402
from nokido_agent.app import forge_heartbeat as hb  # noqa: E402


@pytest.fixture()
def monde(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical_events.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False)
    monkeypatch.setattr(fce, "_voie_haute_amygdale", lambda *a, **k: None, raising=False)
    etat = {"pouls": {"tick": 1, "periode_s": 5}}
    monkeypatch.setattr(coeur, "lire", lambda: etat["pouls"])
    return etat


def _kinds():
    return [e["kind"] for e in fce.lire_journal(limit=50) if e["kind"].startswith("RYTHME_")]


def test_transitions_seules_emises(monde):
    cad = hb.Cadence("organe_test", cycle_s=60, reprendre=False)
    cad._accorder()                       # inconnu -> sinusal : demarrage normal, rien
    cad._accorder()                       # sinusal -> sinusal : rien
    monde["pouls"] = None
    cad._accorder()                       # sinusal -> echappement
    cad._accorder()                       # echappement -> echappement : rien (pas d'inondation)
    monde["pouls"] = {"tick": 9, "periode_s": 5}
    cad._accorder()                       # echappement -> sinusal
    assert _kinds() == ["RYTHME_ECHAPPEMENT", "RYTHME_SINUSAL_RETROUVE"]
    (ev,) = [e for e in fce.lire_journal(limit=50) if e["kind"] == "RYTHME_ECHAPPEMENT"]
    assert ev["producer"] == "organe_test" and ev["epistemic"] == "OBSERVATION"
    assert "mort" not in str(ev["payload"]).lower()


def test_prive_du_tick_des_le_depart_est_declare(monde):
    monde["pouls"] = None
    hb.Cadence("organe_seul", cycle_s=60, reprendre=False)._accorder()
    assert _kinds() == ["RYTHME_ECHAPPEMENT"]


def test_alerte_dedoublonnee_entre_organes(monde):
    monde["pouls"] = None
    for nom in ("a", "b", "c"):
        hb.Cadence(nom, cycle_s=60, reprendre=False)._accorder()
    assert len([e for e in fce.lire_journal(limit=50) if e["kind"] == "RYTHME_ECHAPPEMENT"]) == 3
    with fce._conn() as c:
        n = c.execute("SELECT COUNT(*) FROM forge_critical_events WHERE kind = 'COEUR_INACCESSIBLE'").fetchone()[0]
    assert n == 1


def test_journal_indisponible_ne_casse_pas_la_cadence(monde, monkeypatch):
    monkeypatch.setattr(fce, "journaliser", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("base")))
    monde["pouls"] = None
    cad = hb.Cadence("organe_robuste", cycle_s=60, reprendre=False)
    cad._accorder()
    assert cad.rythme == "echappement"

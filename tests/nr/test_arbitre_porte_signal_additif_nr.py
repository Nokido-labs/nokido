"""NR -- la porte metacognitive est un SIGNAL de l'arbitre, jamais un remplacant de son contrat.

Rouge preexistant 17/12 (test_bunker_grade_nr::TestArbitrator) : des que
`nokido_agent.app.forge_metacognition_gate` devenait importable, `evaluate_confidence` rendait le seul score de
la porte et sautait l'heuristique : une reponse technique correcte et courte (porte 0.55) partait en escalade,
et `expected_format="json"` n'etait plus verifie du tout (un texte libre pouvait passer pour un JSON).
"""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))


def _porte(monkeypatch, score):
    """Installe une fausse porte qui rend `score` (le vrai module n'est jamais requis par ce NR)."""

    class _Silo:
        final_score = score
        hedging_count = 0

    class _Scorer:
        def score(self, _r):
            return _Silo()

    mod = types.ModuleType("nokido_agent.app.forge_metacognition_gate")
    mod.ConfidenceScorer = _Scorer
    for nom in ("nokido_agent", "nokido_agent.app"):
        monkeypatch.setitem(sys.modules, nom, sys.modules.get(nom) or types.ModuleType(nom))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_metacognition_gate", mod)


@pytest.fixture
def arb():
    import forge_arbitrator
    return forge_arbitrator


def test_porte_basse_seule_n_escalade_pas_une_bonne_reponse(monkeypatch, arb):
    _porte(monkeypatch, 0.55)
    r = arb.evaluate_confidence("La fonction utilise AES-256-GCM pour chiffrer les secrets du .env.", ring=1)
    assert r.needs_escalation is False
    assert any("gate_score=0.55" in x for x in r.reasons), "le signal de la porte doit rester visible"


def test_porte_haute_ne_masque_pas_un_json_absent(monkeypatch, arb):
    _porte(monkeypatch, 0.95)
    r = arb.evaluate_confidence("voici la reponse en texte libre", ring=1, expected_format="json")
    assert r.needs_escalation is True
    assert "JSON attendu" in str(r.reasons)


def test_porte_haute_ne_masque_pas_l_incertitude(monkeypatch, arb):
    _porte(monkeypatch, 0.95)
    r = arb.evaluate_confidence("Je ne suis pas sûr, peut-être que c'est lié à la configuration, je suppose.", ring=1)
    assert r.needs_escalation is True
    assert "incertitude" in str(r.reasons)


def test_ring0_reste_bloque_avec_porte(monkeypatch, arb):
    _porte(monkeypatch, 0.10)
    r = arb.evaluate_confidence("x", ring=0)
    assert r.ring_blocked is True and r.needs_escalation is False and r.suggested_level == "local"


def test_porte_illisible_dite_pas_muette(monkeypatch, arb):
    """Sans porte importable, l'heuristique decide seule et la raison le dit (UNKNOWN != NO)."""
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_metacognition_gate", None)
    r = arb.evaluate_confidence("La fonction utilise AES-256-GCM pour chiffrer les secrets du .env.", ring=1)
    assert r.needs_escalation is False
    assert any("porte ILLISIBLE" in x for x in r.reasons)

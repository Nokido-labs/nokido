"""NR -- les alertes owner (registre forge_critical_events) arrivent a Claude A CHAQUE TOUR.

Owner 23/11 : « une alerte immunite garde lexical vient d'apparaitre (tu ne captes toujours pas
l'emission de ces alertes !) ». Mesure : alerte 996 `immunite:garde_intent_lexical_degrade`
(error) visible de l'owner, absente du hook `[sense]` qui ne lisait que les alertes d'ORGANE ;
le registre owner n'etait lu qu'au demarrage de session (claude_session_start).
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT)]

import claude_inbox_tick as T  # noqa: E402


def _faux_registre(monkeypatch, alertes):
    vues = []
    surfaces = {"demarrage", "tray"}  # table FERMEE du vrai registre (forge_critical_events._SURFACES)

    def _verifier(surface):
        if surface not in surfaces:
            raise ValueError("surface inconnue : %s" % surface)

    def _en_attente(surface, limit=10):
        _verifier(surface)
        return [a for a in alertes if a["id"] not in vues]

    def _marquer(ids, surface):
        _verifier(surface)
        vues.extend(ids)

    ce = types.SimpleNamespace(
        unprocessed=lambda *a, **k: [],
        alertes_en_attente=_en_attente,
        marquer_vues=_marquer,
        _rang=lambda g: {"error": 3, "WARN": 2, "warn": 2, "INFO": 1, "info": 1}.get(g, 0),
    )
    pkg = types.ModuleType("nokido_agent.app")
    pkg.forge_critical_events = ce
    monkeypatch.setitem(sys.modules, "nokido_agent.app", pkg)
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_critical_events", ce)
    return vues


def _sans_hub(monkeypatch, tmp_path):
    monkeypatch.setattr(T, "_hub_health", lambda: {"up": True, "body": {}})
    monkeypatch.setattr(T, "_hub_pulse", lambda: {})
    monkeypatch.setattr(T, "SENSE_STATE", tmp_path / "sense.json")


def test_alerte_owner_error_apparait_au_tour_puis_marquee_vue(monkeypatch, tmp_path):
    _sans_hub(monkeypatch, tmp_path)
    vues = _faux_registre(monkeypatch, [{
        "id": 996, "gravite": "error", "sujet": "immunite:garde_intent_lexical_degrade",
        "detail": "Garde semantique MCP sans embedding : repli LEXICAL", "emetteur": "forge_intent_risk"}])
    sortie = T._sense() or ""
    assert "immunite:garde_intent_lexical_degrade" in sortie
    assert 996 in vues, "une alerte montree doit etre marquee vue pour ne pas revenir a chaque tour"
    assert "immunite" not in (T._sense() or ""), "deja vue : pas de repetition"


def test_aucune_alerte_owner_rien_a_dire(monkeypatch, tmp_path):
    _sans_hub(monkeypatch, tmp_path)
    _faux_registre(monkeypatch, [])
    assert "alertes owner" not in (T._sense() or "")

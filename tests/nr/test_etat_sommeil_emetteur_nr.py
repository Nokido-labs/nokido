"""NR BUS-C03 (L3-bis) -- le circadien publie l'etat de sommeil, la porte thalamique l'attenue seulement sur SOMMEIL.

L'etat est injecte (fichier temporaire), jamais lu sur la machine.
"""
from __future__ import annotations

import json
from pathlib import Path

from nokido_agent.app import forge_circadian as C

RACINE = Path(__file__).resolve().parents[2]


def _ecrire(tmp_path, last_fired):
    p = tmp_path / "etat.json"
    p.write_text(json.dumps({"last_fired": last_fired}), encoding="utf-8")
    return p


def test_etat_de_sommeil_persiste_donne_sommeil(tmp_path):
    p = _ecrire(tmp_path, {"JOUR": 100.0, "CREPUSCULE": 200.0, "NREM3": 300.0})
    assert C.etat_sommeil(chemin=p, maintenant=400.0) == "SOMMEIL"


def test_etat_d_eveil_persiste_donne_eveil(tmp_path):
    p = _ecrire(tmp_path, {"NREM3": 100.0, "REM": 200.0, "AURORE": 300.0})
    assert C.etat_sommeil(chemin=p, maintenant=400.0) == "EVEIL"


def test_derniere_phase_perimee_donne_illisible(tmp_path):
    # Relecture Claude : un NREM3 tire il y a 13 h ne dit plus que le corps dort (le circadien ne bat plus).
    p = _ecrire(tmp_path, {"JOUR": 100.0, "NREM3": 300.0})
    assert C.etat_sommeil(chemin=p, maintenant=300.0 + 13 * 3600) == "ILLISIBLE"
    assert C.etat_sommeil(chemin=p, maintenant=300.0 + 11 * 3600) == "SOMMEIL"


def test_fichier_absent_donne_illisible(tmp_path):
    assert C.etat_sommeil(chemin=tmp_path / "absent.json") == "ILLISIBLE"


def test_fichier_corrompu_donne_illisible(tmp_path):
    p = tmp_path / "etat.json"
    p.write_text("{pas du json", encoding="utf-8")
    assert C.etat_sommeil(chemin=p) == "ILLISIBLE"


def test_etat_sans_phase_lisible_donne_illisible(tmp_path):
    assert C.etat_sommeil(chemin=_ecrire(tmp_path, {})) == "ILLISIBLE"
    assert C.etat_sommeil(chemin=_ecrire(tmp_path, {"INCONNUE": 1.0})) == "ILLISIBLE"


def _stub_fusion(monkeypatch, etat_fn):
    import sys
    import types
    from nokido_agent.app import forge_parietal_fusion as fpf

    appels_sommeil = []
    monkeypatch.setattr(fpf, "_active_hormones", lambda: {})
    monkeypatch.setitem(
        sys.modules,
        "nokido_agent.app.forge_anatomy_state",
        types.SimpleNamespace(get_anatomy_state=lambda: {}),
    )
    monkeypatch.setitem(
        sys.modules,
        "nokido_agent.app.forge_amygdala",
        types.SimpleNamespace(appraise=lambda _d: types.SimpleNamespace(valence=0.0, tag="neutral", salience=0.0)),
    )
    monkeypatch.setitem(
        sys.modules,
        "nokido_agent.tools.forge_organ_pulse",
        types.SimpleNamespace(pulse=lambda: None),
    )
    monkeypatch.setitem(
        sys.modules,
        "forge_system_mood",
        types.SimpleNamespace(mood_summary=lambda: None),
    )
    monkeypatch.setitem(
        sys.modules,
        "nokido_agent.app.forge_critical_events",
        types.SimpleNamespace(
            monter_vers_cognition=lambda *, sommeil=False: appels_sommeil.append(sommeil),
            montes_recents=lambda: [],
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "nokido_agent.app.forge_circadian",
        types.SimpleNamespace(etat_sommeil=etat_fn),
    )
    return fpf, appels_sommeil


def test_l_appelant_attenue_seulement_sur_sommeil(monkeypatch):
    etat = ["SOMMEIL"]
    fpf, appels = _stub_fusion(monkeypatch, lambda: etat[0])

    fpf._fuse_calcule()
    etat[0] = "EVEIL"
    fpf._fuse_calcule()
    etat[0] = "ILLISIBLE"
    fpf._fuse_calcule()

    assert appels == [True, False, False]


def test_panne_de_l_emetteur_ne_bloque_pas_la_porte(monkeypatch):
    def _boom():
        raise RuntimeError("emetteur en panne")

    fpf, appels = _stub_fusion(monkeypatch, _boom)
    percept = fpf._fuse_calcule()
    assert isinstance(percept, dict) and "focus" in percept
    assert appels == [False]

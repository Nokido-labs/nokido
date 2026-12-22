# -*- coding: utf-8 -*-
"""NR EFF-CLI-007 : journalisation de l'effort reellement transmis a chaque delegation.

Exigence EFF-CLI-007 (docs/clients/SPEC_EFFORT_TRANSMIS_AUX_CLI_2026-12-18.md) :
Chaque delegation journalise {surface, modele, effort_demande, effort_transmis, drapeau}
avec effort_transmis dans {<niveau>, "NON_TRANSMIS", "UNKNOWN"} :
- AGY -> le niveau ecrit dans l'argv ;
- surface dont le drapeau existe mais que l'executeur n'ecrit pas (vibe, opencode) -> "NON_TRANSMIS" ;
- surface dont DRAPEAUX_LUS donne drapeau None -> "UNKNOWN".
"""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (str(RACINE), str(RACINE / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import forge_task_executor as te  # noqa: E402


def test_journalisation_effort_transmis_red(monkeypatch):
    """Les trois cas (niveau transmis, NON_TRANSMIS, UNKNOWN) sont distincts et journalises."""
    captures: list[tuple[str, dict]] = []
    monkeypatch.setattr(te, "_journaliser", lambda ev, payload: captures.append((ev, dict(payload))))

    # a. AGY : --effort present dans argv -> effort_transmis = niveau ecrit
    ligne_agy = te._journaliser_effort_transmis(
        "agy",
        "gemini-4-hydrogen-high",
        "high",
        argv=["agy", "--print", "tache", "--effort", "high", "--model", "gemini-4-hydrogen-high"],
    )

    # b. Vibe : drapeau --thinking existe dans DRAPEAUX_LUS mais absent de l'argv -> NON_TRANSMIS
    ligne_vibe = te._journaliser_effort_transmis(
        "vibe",
        "codestral-latest",
        "low",
        argv=["--agent", "auto-approve", "--workdir", ".", "--output", "json"],
    )

    # c. Surface avec drapeau=None dans DRAPEAUX_LUS -> UNKNOWN
    ligne_unknown = te._journaliser_effort_transmis(
        "surface_sans_drapeau",
        "modele-x",
        "medium",
        argv=["modele-x"],
        drapeaux_lus={"surface_sans_drapeau": {"drapeau": None, "niveaux_aide": ()}},
    )

    assert len(captures) == 3
    for ev, payload in captures:
        assert ev == "effort_transmis"
        assert set(payload.keys()) == {"surface", "modele", "effort_demande", "effort_transmis", "drapeau"}

    assert ligne_agy["surface"] == "agy"
    assert ligne_agy["modele"] == "gemini-4-hydrogen-high"
    assert ligne_agy["effort_demande"] == "high"
    assert ligne_agy["effort_transmis"] == "high"
    assert ligne_agy["drapeau"] == "--effort"

    assert ligne_vibe["surface"] == "vibe"
    assert ligne_vibe["effort_transmis"] == "NON_TRANSMIS"
    assert ligne_vibe["drapeau"] == "--thinking"

    assert ligne_unknown["surface"] == "surface_sans_drapeau"
    assert ligne_unknown["effort_transmis"] == "UNKNOWN"
    assert ligne_unknown["drapeau"] is None

    # Les trois valeurs d'effort_transmis doivent etre distinctes
    assert len({ligne_agy["effort_transmis"], ligne_vibe["effort_transmis"], ligne_unknown["effort_transmis"]}) == 3


def test_journalisation_effort_transmis_isolation_exception(monkeypatch):
    """NR negatif : DRAPEAUX_LUS force a une valeur qui leve -> UNKNOWN + raison, aucune exception propagee."""
    import forge_palier_effort as pe

    class _BrokenDict(dict):
        def get(self, *args, **kwargs):
            raise RuntimeError("table_corrompue")

    captures: list[tuple[str, dict]] = []
    monkeypatch.setattr(te, "_journaliser", lambda ev, payload: captures.append((ev, dict(payload))))
    monkeypatch.setattr(pe, "DRAPEAUX_LUS", _BrokenDict())

    ligne = te._journaliser_effort_transmis("agy", "gemini-4-hydrogen-high", "high", argv=["--effort", "high"])
    assert ligne["effort_transmis"] == "UNKNOWN"
    assert "table_corrompue" in ligne.get("raison", "")
    assert len(captures) == 1
    assert captures[0][1]["effort_transmis"] == "UNKNOWN"


def test_journalisation_opencode_set_model(monkeypatch):
    """NR positif (#high -> high) et negatif (sans suffixe -> NON_TRANSMIS) sur _appliquer_modele."""
    captures: list[tuple[str, dict]] = []
    monkeypatch.setattr(te, "_journaliser", lambda ev, payload: captures.append((ev, dict(payload))))

    class _DummyClient:
        def request(self, *args, **kwargs):
            return None

    client = _DummyClient()
    te._appliquer_modele(client, "sid-1", {}, "anthropic/claude-sonnet#high")
    te._appliquer_modele(client, "sid-2", {}, "anthropic/claude-sonnet")

    assert len(captures) == 2
    assert captures[0][1]["surface"] == "opencode"
    assert captures[0][1]["effort_transmis"] == "high"
    assert captures[1][1]["surface"] == "opencode"
    assert captures[1][1]["effort_transmis"] == "NON_TRANSMIS"

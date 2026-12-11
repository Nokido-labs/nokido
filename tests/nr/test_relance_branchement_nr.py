"""Tests NR du branchement 3 bras de NOKIDO_RELANCE dans forge_takehome_evolution."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

import tools.forge_takehome_evolution as E  # noqa: E402


@pytest.fixture
def _preparer_env_isole(monkeypatch, tmp_path):
    base = tmp_path / "kernel_v2.py"
    base.write_text("def f():\n    return 1\n", encoding="utf-8")
    evo = tmp_path / "evo"
    evo.mkdir()
    reg = tmp_path / "registre.jsonl"

    monkeypatch.setattr(E, "EVO", evo)
    monkeypatch.setattr(E, "REGISTRE", reg)
    monkeypatch.setattr(E, "_journal", lambda r: None)
    monkeypatch.setattr(E, "_reporter_verdict", lambda *a, **k: {})
    monkeypatch.setattr(E, "admettre_map_elites", lambda *a, **k: ({}, False, False))
    monkeypatch.setattr(E, "_deja_juge", lambda sha: None)
    monkeypatch.setattr(E, "_observer_avant_juge", lambda *a, **k: {"statut_filtre": "OK", "violations": []})
    monkeypatch.setattr(E, "_completer_observation", lambda *a, **k: None)
    monkeypatch.setattr(E, "_journaliser_observation", lambda *a, **k: None)
    monkeypatch.setattr(E, "_archiver_candidat", lambda *a, **k: None)
    monkeypatch.setattr(E, "charger_archive_map_elites", lambda *a, **k: {})
    monkeypatch.setattr(E, "meilleur_prouve", lambda *a, **k: {"cycles": 1000, "candidat": str(base)})
    monkeypatch.setattr(E, "_base_du_meilleur", lambda p: Path(p))
    monkeypatch.setattr(E, "_axes", lambda: [("axe_a", "desc a"), ("axe_b", "desc b"), ("axe_c", "desc c")])
    monkeypatch.setattr(E.fb, "juger", lambda *a, **k: {"statut": "OK", "correct": True, "cycles": 1200})
    monkeypatch.setattr(E.fb, "consigner", lambda *a, **k: {"empreinte": "deadbeef"})
    return base


def test_relance_zero_reference_round_robin(monkeypatch, _preparer_env_isole):
    monkeypatch.setenv("NOKIDO_RELANCE", "0")
    appels = []

    def faux_iter(i, axe, base, meilleur, **kw):
        appels.append((axe[0], kw.get("consigne_relance")))
        return {"i": i, "axe": axe[0], "verdict": "REGRESSION", "banc": {"cycles": 1200}}

    monkeypatch.setattr(E, "iteration", faux_iter)
    assert E.main(["--iterations", "4"]) == 0
    assert [a for a, _ in appels] == ["axe_a", "axe_b", "axe_c", "axe_a"]
    assert all(c is None for _, c in appels)


def test_relance_collant_pivote_sans_note(monkeypatch, _preparer_env_isole):
    monkeypatch.setenv("NOKIDO_RELANCE", "collant")
    appels = []

    def faux_iter(i, axe, base, meilleur, **kw):
        appels.append((axe[0], kw.get("consigne_relance")))
        return {"i": i, "axe": axe[0], "verdict": "REGRESSION", "banc": {"cycles": 1200}}

    monkeypatch.setattr(E, "iteration", faux_iter)
    assert E.main(["--iterations", "5"]) == 0
    # Reste sur axe_a pendant DIRECTION_SEUIL_STAGNE (3) iterations, puis pivote sur axe_b, jamais de consigne
    assert [a for a, _ in appels] == ["axe_a", "axe_a", "axe_a", "axe_b", "axe_b"]
    assert all(c is None for _, c in appels)


def test_relance_un_controleur_complet(monkeypatch, _preparer_env_isole):
    monkeypatch.setenv("NOKIDO_RELANCE", "1")
    appels = []

    def faux_iter(i, axe, base, meilleur, **kw):
        appels.append((axe[0], kw.get("consigne_relance")))
        return {"i": i, "axe": axe[0], "verdict": "REGRESSION", "banc": {"cycles": 1200}}

    monkeypatch.setattr(E, "iteration", faux_iter)
    assert E.main(["--iterations", "5"]) == 0
    assert appels[0] == ("axe_a", None)
    assert appels[1][0] == "axe_a" and appels[1][1] is not None and "reflechir" in appels[1][1]
    assert appels[3][0] == "axe_b" and appels[3][1] is None

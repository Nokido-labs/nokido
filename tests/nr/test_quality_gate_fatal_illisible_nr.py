"""NR 16/12 : un message FATAL de pylint (F0xxx) est ILLISIBLE, jamais une note de qualite 0.0/10.

Mesure : forge_llm_router note 9.26/10 hors commit (job_911afc39ca81, job_90a69333d586) mais « pylint 0.0/10 < 7.0 »
au gate du commit. Pylint force le score a 0 des qu'un message fatal sort (analyse impossible) : le gate lisait ce 0
comme une qualite nulle (UNKNOWN pris pour NO). Desormais : fatal -> illisible, avec la ligne F citee ; une note basse
SANS fatal reste un refus, et cite ses premiers messages.
"""
from __future__ import annotations

import types

from nokido_agent.app import forge_quality_gate as qg


def _faux_run(stdout):
    def _run(cmd, *a, **k):
        if "pylint" in cmd:
            return types.SimpleNamespace(returncode=1, stdout=stdout, stderr="")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    return _run


def test_fatal_est_illisible_pas_zero(tmp_path, monkeypatch):
    f = tmp_path / "mod.py"
    f.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(qg.subprocess, "run", _faux_run(
        "mod.py:1:0: F0002: mod.py: Fatal error while checking 'mod.py' (astroid-error)\n"
        "Your code has been rated at 0.00/10\n"))
    r = qg.QualityGate().check(str(f))
    assert r.errors == []
    assert any("F0002" in i for i in r.illisibles)


def test_note_basse_sans_fatal_reste_un_refus(tmp_path, monkeypatch):
    f = tmp_path / "mod.py"
    f.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(qg.subprocess, "run", _faux_run(
        "mod.py:1:0: C0114: Missing module docstring (missing-module-docstring)\n"
        "Your code has been rated at 3.00/10\n"))
    r = qg.QualityGate().check(str(f))
    assert any("3.0/10" in e for e in r.errors)

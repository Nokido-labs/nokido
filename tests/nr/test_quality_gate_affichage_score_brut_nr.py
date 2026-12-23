"""NR 17/12 : le gate pylint affichait « 7.0/10 < 7.0 » pour une note de 6.96 (arrondi a une decimale).
Le message rend la note telle que pylint la donne, pour qu'un refus ne paraisse jamais absurde."""
from __future__ import annotations

import subprocess
import types

from app import forge_quality_gate as qg


def _faux_pylint(note: str):
    def _run(cmd, *a, **k):
        return types.SimpleNamespace(returncode=0, stdout=f"Your code has been rated at {note}/10\n", stderr="")
    return _run


def test_note_juste_sous_le_seuil_affichee_sans_arrondi(tmp_path, monkeypatch):
    f = tmp_path / "m.py"
    f.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", _faux_pylint("6.96"))
    res = qg.QualityGate(min_pylint=7.0).check(str(f))
    assert not res.ok
    assert any("6.96/10 < 7.0" in e for e in res.errors), res.errors


def test_note_au_seuil_acceptee(tmp_path, monkeypatch):
    f = tmp_path / "m.py"
    f.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", _faux_pylint("7.00"))
    assert qg.QualityGate(min_pylint=7.0).check(str(f)).ok

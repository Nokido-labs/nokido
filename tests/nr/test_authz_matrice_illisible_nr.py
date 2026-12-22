"""NR -- matrice() : un journal ILLISIBLE n'est pas un journal ABSENT.

Payé le 2026-12-16 ~20 h 55 : depuis le bac, `forge_authz_shadow.matrice()`
rendait « aucun journal : l'observation n'a pas encore tourne » alors que
`sandbox/authz_shadow.jsonl` existait et venait de recevoir la trace REQUIRED /
SHADOW_DENY de la sonde temps 2. Cause : `Path.exists()` (os.path.exists sous
3.14) avale TOUTE OSError, l'acces refuse compris -> faux « rien observe ».

Constitution : UNKNOWN != NO. Trois etats : ABSENT, ILLISIBLE, LU.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from app import forge_authz_shadow as az


def test_journal_absent_reste_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(az, "JOURNAL", tmp_path / "absent.jsonl")
    m = az.matrice()
    assert m["etat_journal"] == "ABSENT"
    assert m["lues"] == 0
    assert "aucun journal" in m["raison"]


def test_stat_refuse_rend_illisible_pas_absent(monkeypatch, tmp_path):
    cible = tmp_path / "authz_shadow.jsonl"
    cible.write_text('{"route": "/x", "decision": "SHADOW_DENY"}\n', encoding="utf-8")
    monkeypatch.setattr(az, "JOURNAL", cible)
    vrai_stat = os.stat

    def stat_refuse(p, *a, **k):
        if Path(p) == cible:
            raise PermissionError(13, "Acces refuse", str(p))
        return vrai_stat(p, *a, **k)

    monkeypatch.setattr(az.os, "stat", stat_refuse)
    m = az.matrice()
    assert m["etat_journal"] == "ILLISIBLE", m
    assert "aucun journal" not in m.get("raison", "")
    assert "PermissionError" in m["raison"]


def test_ouverture_refusee_rend_illisible(monkeypatch, tmp_path):
    cible = tmp_path / "authz_shadow.jsonl"
    cible.write_text('{"route": "/x", "decision": "SHADOW_DENY"}\n', encoding="utf-8")
    monkeypatch.setattr(az, "JOURNAL", cible)
    vrai_open = Path.open

    def open_refuse(self, *a, **k):
        if self == cible:
            raise PermissionError(13, "Acces refuse", str(self))
        return vrai_open(self, *a, **k)

    monkeypatch.setattr(Path, "open", open_refuse)
    m = az.matrice()
    assert m["etat_journal"] == "ILLISIBLE", m
    assert m["lues"] == 0


def test_journal_lisible_est_lu(monkeypatch, tmp_path):
    cible = tmp_path / "authz_shadow.jsonl"
    cible.write_text('{"route": "/x", "decision": "SHADOW_DENY", "pid": 1}\n', encoding="utf-8")
    monkeypatch.setattr(az, "JOURNAL", cible)
    m = az.matrice()
    assert m["etat_journal"] == "LU"
    assert m["lues"] == 1
    assert m["decisions"] == {"SHADOW_DENY": 1}

# -*- coding: utf-8 -*-
"""NR 18/12 (decision owner) : binaire absent = RESSOURCE_ABSENTE du contrat, pas le code 2 transitoire.

Mesure 17/12 : NokidoOpenAITunnel relance 118 fois (exit 2 en 0 s, binaire introuvable).
Le coffre n'est jamais lu : lire_cle et decider_lancement sont remplaces.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_tunnel_client_launch as lanceur  # noqa: E402

CODE = json.loads((ROOT / "config" / "codes_sortie_organes.json").read_text(encoding="utf-8"))["RESSOURCE_ABSENTE"]


@pytest.fixture
def cle_ok(monkeypatch):
    monkeypatch.setattr(lanceur, "lire_cle", lambda: "cle-factice")
    monkeypatch.setattr(lanceur, "decider_lancement", lambda cle: (True, "test"))


def test_le_contrat_porte_72():
    assert CODE == 72


def test_binaire_absent_rend_ressource_absente(cle_ok, tmp_path):
    profil = tmp_path / "profil.yaml"
    profil.write_text("x", encoding="utf-8")
    rc = lanceur.main(["--binaire", str(tmp_path / "absent.exe"), "--config", str(profil), "--dry-run"])
    assert rc == CODE


def test_profil_absent_reste_2(cle_ok, tmp_path):
    binaire = tmp_path / "tunnel-client.exe"
    binaire.write_bytes(b"MZ")
    rc = lanceur.main(["--binaire", str(binaire), "--config", str(tmp_path / "absent.yaml"), "--dry-run"])
    assert rc == 2


def test_cle_refusee_reste_2(monkeypatch, tmp_path):
    monkeypatch.setattr(lanceur, "lire_cle", lambda: None)
    monkeypatch.setattr(lanceur, "decider_lancement", lambda cle: (False, "refus test"))
    rc = lanceur.main(["--binaire", str(tmp_path / "absent.exe"), "--dry-run"])
    assert rc == 2


def test_binaire_present_lancement_normal(cle_ok, tmp_path):
    binaire = tmp_path / "tunnel-client.exe"
    binaire.write_bytes(b"MZ")
    profil = tmp_path / "profil.yaml"
    profil.write_text("x", encoding="utf-8")
    rc = lanceur.main(["--binaire", str(binaire), "--config", str(profil), "--dry-run"])
    assert rc == 0

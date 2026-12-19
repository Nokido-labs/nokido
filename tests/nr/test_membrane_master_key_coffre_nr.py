"""NR MEM-KEY-001 (16/12) : la cle maitresse de la membrane ne reside plus a cote de membrane.db.

Ordre : env LAFORGE_MEMBRANE_MASTER > fichier HERITE (lu seulement, AVANT le coffre : une cle nee au coffre
ne remplace jamais celle des alias existants ; migration = geste owner) > coffre DPAPI (MEMBRANE_MASTER_KEY)
> premier run : cle generee DANS le coffre, jamais en fichier.
Coffre illisible sans fichier herite : CoffreIndisponible, aucune cle generee (sinon divergence d'alias).
"""
from __future__ import annotations

import types

import pytest

from nokido_agent.app import forge_secrets as fs
from nokido_agent.app.forge_sovereign_membrane import CoffreIndisponible, SovereignMembrane

NOM = "MEMBRANE_MASTER_KEY"


def _charger(tmp_path):
    fake = types.SimpleNamespace(_db=str(tmp_path / "membrane.db"))
    return SovereignMembrane._load_or_create_master(fake)


@pytest.fixture(autouse=True)
def _sans_env(monkeypatch):
    monkeypatch.delenv("LAFORGE_MEMBRANE_MASTER", raising=False)


def _coffre(monkeypatch, contenu=None, lecture_ko=False, ecriture_ok=True):
    ecrits = {}

    def _get(key, required=False):
        if lecture_ko:
            raise RuntimeError("DPAPI hors service")
        return ecrits.get(key, contenu if key == NOM else None)

    def _set(key, value):
        if ecriture_ok:
            ecrits[key] = value
        return ecriture_ok

    monkeypatch.setattr(fs, "get_secret", _get)
    monkeypatch.setattr(fs, "set_secret", _set)
    return ecrits


def test_cle_lue_dans_le_coffre_sans_fichier(tmp_path, monkeypatch):
    _coffre(monkeypatch, contenu="ab" * 32)
    assert _charger(tmp_path) == bytes.fromhex("ab" * 32)
    assert not (tmp_path / ".membrane_master.key").exists()


def test_premier_run_genere_dans_le_coffre_jamais_en_fichier(tmp_path, monkeypatch):
    ecrits = _coffre(monkeypatch)
    cle = _charger(tmp_path)
    assert len(cle) == 32
    assert ecrits[NOM] == cle.hex()
    assert not (tmp_path / ".membrane_master.key").exists()
    assert _charger(tmp_path) == cle  # stable d'un appel a l'autre


def test_coffre_en_ecriture_refuse_fail_closed(tmp_path, monkeypatch):
    _coffre(monkeypatch, ecriture_ok=False)
    with pytest.raises(CoffreIndisponible):
        _charger(tmp_path)
    assert not (tmp_path / ".membrane_master.key").exists()


def test_coffre_illisible_sans_herite_ne_genere_rien(tmp_path, monkeypatch):
    ecrits = _coffre(monkeypatch, lecture_ko=True)
    with pytest.raises(CoffreIndisponible):
        _charger(tmp_path)
    assert ecrits == {}
    assert not (tmp_path / ".membrane_master.key").exists()


def test_fichier_herite_reste_lu_sans_rupture(tmp_path, monkeypatch):
    _coffre(monkeypatch)
    (tmp_path / ".membrane_master.key").write_bytes(b"x" * 32)
    assert _charger(tmp_path) == b"x" * 32


def test_fichier_herite_prime_sur_le_coffre(tmp_path, monkeypatch):
    _coffre(monkeypatch, contenu="ab" * 32)
    (tmp_path / ".membrane_master.key").write_bytes(b"y" * 32)
    assert _charger(tmp_path) == b"y" * 32


def test_env_reste_prioritaire(tmp_path, monkeypatch):
    _coffre(monkeypatch, contenu="ab" * 32)
    monkeypatch.setenv("LAFORGE_MEMBRANE_MASTER", "0x" + "cd" * 32)
    assert _charger(tmp_path) == bytes.fromhex("cd" * 32)

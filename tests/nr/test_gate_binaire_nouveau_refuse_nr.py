# -*- coding: utf-8 -*-
"""NR OSPS-QA-05 : le pre-commit refuse tout nouveau binaire suivi absent de la liste blanche."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(name="gate")
def _gate(tmp_path, monkeypatch):
    """Module forge_git_gate isole sur tmp_path."""
    spec = importlib.util.spec_from_file_location("nr_gate_binaires", ROOT / "tools/forge_git_gate.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    return m


def _avec_ajouts(gate, monkeypatch, ajouts: list[str]):
    stdout = "\n".join(ajouts) + ("\n" if ajouts else "")
    monkeypatch.setattr(gate, "_git", lambda args: SimpleNamespace(stdout=stdout, returncode=0))


def test_nouveau_pkl_refuse(gate, monkeypatch, tmp_path, capsys):
    """Un nouveau .pkl absent de la liste blanche bloque le commit."""
    cible = tmp_path / "data" / "modele.pkl"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_bytes(b"\x80\x04\x95\x00\x00")
    _avec_ajouts(gate, monkeypatch, ["data/modele.pkl"])

    assert gate._binaires_gate(["data/modele.pkl"]) == 1
    sortie = capsys.readouterr().out
    assert "[gate][binaires]" in sortie
    assert "data/modele.pkl" in sortie


def test_binaire_en_liste_blanche_accepte(gate, monkeypatch, tmp_path):
    """Un nouveau binaire declare avec motif dans binaires_liste_blanche.json passe."""
    cible = tmp_path / "data" / "autorise.pkl"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_bytes(b"\x80\x04\x95\x00\x00")

    wl = tmp_path / "docs" / "ci" / "binaires_liste_blanche.json"
    wl.parent.mkdir(parents=True, exist_ok=True)
    wl.write_text(
        json.dumps({"version": 1, "fichiers": {"data/autorise.pkl": "fixture de reference"}}),
        encoding="utf-8",
    )
    _avec_ajouts(gate, monkeypatch, ["data/autorise.pkl"])

    assert gate._binaires_gate(["data/autorise.pkl"]) == 0


def test_fichier_texte_accepte(gate, monkeypatch, tmp_path):
    """Un nouveau fichier texte sans octet NUL passe."""
    cible = tmp_path / "docs" / "note.md"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_text("# Note\nContenu texte.\n", encoding="utf-8")
    _avec_ajouts(gate, monkeypatch, ["docs/note.md"])

    assert gate._binaires_gate(["docs/note.md"]) == 0


def test_binaire_sans_extension_sous_dossier_cache_refuse(gate, monkeypatch, tmp_path):
    """Un binaire sans extension connue sous .github/ est detecte par l'octet NUL.

    Regression 17/12 : lstrip("./") retirait le point de `.github/`, le fichier
    n'etait plus trouve sur disque et passait le verrou.
    """
    cible = tmp_path / ".github" / "outil"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_bytes(b"MZ\x00\x00binaire")
    _avec_ajouts(gate, monkeypatch, [".github/outil"])

    assert gate._binaires_gate([".github/outil"]) == 1


def test_prefixe_point_slash_normalise(gate, monkeypatch, tmp_path):
    """`./data/x.pkl` en liste blanche vaut `data/x.pkl` ajoute."""
    cible = tmp_path / "data" / "x.pkl"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_bytes(b"\x80\x04")
    wl = tmp_path / "docs" / "ci" / "binaires_liste_blanche.json"
    wl.parent.mkdir(parents=True, exist_ok=True)
    wl.write_text(json.dumps({"version": 1, "fichiers": {"./data/x.pkl": "fixture"}}), encoding="utf-8")
    _avec_ajouts(gate, monkeypatch, ["data/x.pkl"])

    assert gate._binaires_gate(["data/x.pkl"]) == 0


def test_binaire_deja_suivi_modifie_accepte(gate, monkeypatch, tmp_path):
    """Un binaire deja suivi (absent de --diff-filter=A) n'est pas bloque."""
    cible = tmp_path / "data" / "existant.pkl"
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_bytes(b"\x80\x04\x95\x00\x00")
    _avec_ajouts(gate, monkeypatch, [])

    assert gate._binaires_gate(["data/existant.pkl"]) == 0

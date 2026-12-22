"""Tests NR pour _refus_brouillon et _pieces de tools/forge_release_chaine.py (REL-PACK-001)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import forge_release_chaine as frc


def _fake_api_factory(pages: list[list[dict]]):
    """Retourne un faux client API GitHub sans reseau ni gh."""
    calls: list[tuple[str, str]] = []

    def _fake_api(methode: str, url: str, jeton: str, *args, **kwargs):
        calls.append((methode, url))
        for page_idx, payload in enumerate(pages, start=1):
            if f"page={page_idx}" in url:
                return 200, payload
        return 200, []

    _fake_api.calls = calls  # type: ignore[attr-defined]
    return _fake_api


def test_brouillon_absent_refuse(tmp_path: Path) -> None:
    lot = tmp_path / "lot"
    (lot / "v0.23.0").mkdir(parents=True)
    api = _fake_api_factory([[]])

    motif = frc._refus_brouillon("v0.23.0", "fake-token", lot=lot, api=api)

    assert motif != ""
    assert "aucun brouillon v0.23.0" in motif
    assert len(api.calls) == 1


def test_brouillon_deja_publie_refuse(tmp_path: Path) -> None:
    lot = tmp_path / "lot"
    (lot / "v0.23.0").mkdir(parents=True)
    api = _fake_api_factory([[{"tag_name": "v0.23.0", "draft": False, "assets": []}]])

    motif = frc._refus_brouillon("v0.23.0", "fake-token", lot=lot, api=api)

    assert motif != ""
    assert "deja publiee" in motif


def test_brouillon_piece_manquante_dont_knowledge_pack_refuse(tmp_path: Path) -> None:
    lot = tmp_path / "lot"
    dossier = lot / "v0.23.0"
    dossier.mkdir(parents=True)
    (dossier / "nokido-0.23.0-py3-none-any.whl").write_bytes(b"whl")
    (dossier / "knowledge-pack-v0.23.0.tar.gz").write_bytes(b"kp")

    api = _fake_api_factory([
        [
            {
                "tag_name": "v0.23.0",
                "draft": True,
                "assets": [
                    {"name": "nokido-0.23.0-py3-none-any.whl", "state": "uploaded"},
                ],
            }
        ]
    ])

    motif = frc._refus_brouillon("v0.23.0", "fake-token", lot=lot, api=api)

    assert motif != ""
    assert "incomplet" in motif
    assert "knowledge-pack-v0.23.0.tar.gz" in motif


def test_brouillon_complet_accepte(tmp_path: Path) -> None:
    lot = tmp_path / "lot"
    dossier = lot / "v0.23.0"
    dossier.mkdir(parents=True)
    (dossier / "nokido-0.23.0-py3-none-any.whl").write_bytes(b"whl")
    (dossier / "knowledge-pack-v0.23.0.tar.gz").write_bytes(b"kp")

    api = _fake_api_factory([
        [
            {
                "tag_name": "v0.23.0",
                "draft": True,
                "assets": [
                    {"name": "nokido-0.23.0-py3-none-any.whl", "state": "uploaded"},
                    {"name": "knowledge-pack-v0.23.0.tar.gz", "state": "uploaded"},
                ],
            }
        ]
    ])

    motif = frc._refus_brouillon("v0.23.0", "fake-token", lot=lot, api=api)

    assert motif == ""

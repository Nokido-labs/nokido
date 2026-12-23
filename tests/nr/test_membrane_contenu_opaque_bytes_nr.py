"""MEM-COVERAGE-001 (matrice membrane) : un contenu opaque passe en OCTETS est detecte comme en texte.

Avant : `contenu_opaque(b"%PDF...")` levait TypeError (bytes.startswith(str)) au lieu de rendre un motif ; un appelant
qui avale l'exception laissait passer le contenu. Octets non decodables en UTF-8 = opaques ; octets de texte sain
= analysables (None)."""
# pylint: disable=wrong-import-position,import-error
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from forge_semantic_firewall import contenu_opaque  # noqa: E402

pytestmark = pytest.mark.timeout(30)


def test_pdf_en_octets_detecte():
    assert contenu_opaque(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj") is not None


def test_octets_non_utf8_opaques():
    motif = contenu_opaque(bytes(range(128, 256)) * 4)
    assert motif is not None and "octets" in motif


def test_bytearray_et_memoryview_couverts():
    assert contenu_opaque(bytearray(b"\x89PNG\r\n\x1a\n....")) is not None
    assert contenu_opaque(memoryview(b"\x89PNG\r\n\x1a\n....")) is not None


def test_octets_de_texte_sain_analysables():
    assert contenu_opaque("Réunion jeudi, rien de secret.".encode("utf-8")) is None


def test_texte_inchange():
    assert contenu_opaque("%PDF-1.4 entete") is not None
    assert contenu_opaque("texte ordinaire") is None
    assert contenu_opaque("") is None and contenu_opaque(b"") is None

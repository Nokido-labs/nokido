"""NR 16/12 : un document cite entre parentheses, crochets ou backticks est servi, pas refuse.

Vecu 16/12 : `task assign` refuse CONTEXTE_NON_SERVI sur « (docs/x.md) » -- controler_documents_cites retirait la
ponctuation en FIN de chemin seulement ; « (docs/x.md » etait introuvable. Contournement par reecriture de la consigne.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.forge_task_executor as fte  # noqa: E402


@pytest.mark.parametrize("consigne", [
    "Lire le dossier (docs/ci/preuves_nr.md) avant de juger.",
    "Lire le dossier [docs/ci/preuves_nr.md] avant de juger.",
    "Lire le dossier `docs/ci/preuves_nr.md` avant de juger.",
    "Lire le dossier « docs/ci/preuves_nr.md » avant de juger.",
])
def test_ponctuation_autour_du_chemin_ignoree(tmp_path, consigne):
    doc = tmp_path / "docs" / "ci" / "preuves_nr.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("dossier de preuves", encoding="utf-8")
    valides, refuses, _ = fte.controler_documents_cites(consigne, tmp_path, [tmp_path])
    assert [p.name for p in valides] == ["preuves_nr.md"], refuses
    assert refuses == []


def test_document_absent_reste_refuse(tmp_path):
    valides, refuses, _ = fte.controler_documents_cites("Lire (docs/absent_nr.md).", tmp_path, [tmp_path])
    assert valides == [] and refuses and "absent_nr.md" in refuses[0] and not refuses[0].startswith("(")

"""NR 07/12 : au STOP, le drapeau rag_fts_migration.wanted doit etre CONSOMME apres un tir reussi.

Faute payee : `Rename-Item $MigFlag "rag_fts_migration.fait"` -- nom FIXE, deja present depuis le 18/11. Le 2e tir
(drapeau rearme le 05/12 = reparation) echouait au renommage : erreur rouge apres un rebuild reussi, drapeau laisse
en place, donc ~48 min de rebuild a CHAQUE arret suivant. La cible du renommage doit etre unique (horodatee).
"""
from __future__ import annotations

import re
from pathlib import Path

STOP = Path(__file__).resolve().parents[2] / "tools" / "nokido_stop.ps1"


def _renommages_du_drapeau() -> list[str]:
    src = STOP.read_text(encoding="utf-8-sig")
    return [m.group(0) for m in re.finditer(r"Rename-Item\s+\$MigFlag\s+[^;}\n]+", src)]


def test_le_drapeau_fts_est_renomme_au_moins_une_fois():
    assert _renommages_du_drapeau(), "nokido_stop.ps1 ne consomme plus rag_fts_migration.wanted"


def test_cible_du_renommage_jamais_fixe():
    for r in _renommages_du_drapeau():
        assert "Get-Date" in r, f"cible fixe -> collision au 2e tir : {r}"
        assert not re.search(r'"rag_fts_migration\.fait"', r), r

"""NR 25/11 : l'interrupteur global suspend l'ingestion de veille dans V: (owner « ne surcharge pas V:, mets sur H: »).

Mesure : la consigne job_b327cf9f finissait par --ingest-only (ecriture V:) ; seule la discipline du delegue l'aurait
evite. L'organe lit l'interrupteur a chaque appel, avant toute ouverture en ecriture de la base.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _c in (ROOT, ROOT / "tools"):
    if str(_c) not in sys.path:
        sys.path.insert(0, str(_c))

import forge_veille_clone_ingest as V  # noqa: E402

pytestmark = pytest.mark.timeout(60)


def test_absent_rien_ne_suspend(tmp_path):
    assert V.ingestion_v_suspendue(tmp_path / "absent") is None


def test_present_donne_son_motif(tmp_path):
    f = tmp_path / "s"
    f.write_text("owner 25/11 motif\n", encoding="utf-8")
    assert V.ingestion_v_suspendue(f) == "owner 25/11 motif"


def test_vide_suspend_quand_meme(tmp_path):
    f = tmp_path / "s"
    f.write_text("", encoding="utf-8")
    assert V.ingestion_v_suspendue(f)


def test_garde_avant_toute_ouverture_de_la_base():
    src = Path(V.__file__).read_text(encoding="utf-8")
    corps = src[src.index("def main()"):]
    assert corps.index("ingestion_v_suspendue()") < corps.index("open_writer()")
    assert corps.index("ingestion_v_suspendue()") < corps.index("Garde disque AVANT toute ouverture")


def test_interrupteur_du_depot_pose():
    assert V.ingestion_v_suspendue() is not None

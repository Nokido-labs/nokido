"""NR 22/11 (gate recidive « chemin muet » a l'integration de 5d02fc5ea) : `_read_raw_from_db` rendait `[]` sur TOUTE
exception -- une source illisible etait lue « aucune entree » et donnait un rejeu vide (UNKNOWN pris pour NO).
Contrat : base illisible -> ReplayError nommee ; base valide sans la table -> [] (vraie absence)."""
import importlib
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
rb = importlib.import_module("forge_replay_bench")


def test_base_illisible_leve_replay_error(tmp_path):
    faux = tmp_path / "pas_une_base.sqlite"
    faux.write_bytes(b"ceci n'est pas une base sqlite" * 50)
    with pytest.raises(rb.ReplayError):
        rb._read_raw_from_db(faux)


def test_base_valide_sans_table_rend_vide(tmp_path):
    db = tmp_path / "vide.sqlite"
    sqlite3.connect(db).close()
    assert rb._read_raw_from_db(db) == []

# -*- coding: utf-8 -*-
"""NR 17/12 : une ligne corrompue du journal de naissance (governed_edit) n'est jamais tue.

Garde recidive au commit C3 (6ae3947d4) : `statut_naissance` sautait une ligne JSON illisible sans trace. Une ligne
corrompue dans un journal de provenance est un signal d'alteration possible : elle est journalisee, et la ligne
valide qui suit reste lue.
"""
import json
import logging
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import forge_governed_edit as ge  # noqa: E402


def test_ligne_corrompue_journalisee_et_suivante_lue(tmp_path, caplog):
    j = tmp_path / "naissance.jsonl"
    j.write_text("{pas du json\n" + json.dumps({"path": "app/x.py", "sha256_apres": "ab"}) + "\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="Nokido.GovernedEdit"):
        res = ge.statut_naissance("app/x.py", "ab", journal_path=j)
    assert any("ligne illisible" in r.getMessage() for r in caplog.records)
    assert res.get("etat") != "INCONNU" or "illisible" not in str(res.get("raison", "")), res


def test_journal_sain_aucun_avertissement(tmp_path, caplog):
    j = tmp_path / "naissance.jsonl"
    j.write_text(json.dumps({"path": "app/x.py", "sha256_apres": "ab"}) + "\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="Nokido.GovernedEdit"):
        ge.statut_naissance("app/x.py", "ab", journal_path=j)
    assert not any("ligne illisible" in r.getMessage() for r in caplog.records)

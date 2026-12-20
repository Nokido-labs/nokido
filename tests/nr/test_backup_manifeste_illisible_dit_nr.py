"""NR : un manifeste de generation illisible est ECARTE (jamais sain) ET journalise (gate recidive « chemin muet »,
commit 7c4c75ae4) ; une generation lisible et attestee reste retenue."""
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_backup_hotswap as M  # noqa: E402


def test_manifeste_illisible_ecarte_et_dit(tmp_path, caplog):
    (tmp_path / "gen_20261219_010000").mkdir()
    (tmp_path / "gen_20261219_010000" / "manifest.json").write_text("{pas du json", encoding="utf-8")
    bonne = tmp_path / "gen_20261218_010000"
    bonne.mkdir()
    (bonne / "manifest.json").write_text(json.dumps({"items": {"rag": {"ok": True}}}), encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        r = M._derniere_generation_verifiee(tmp_path, "rag")
    assert r is not None and r.strftime("%Y%m%d") == "20261218"
    assert any("manifeste illisible" in rec.getMessage() for rec in caplog.records)

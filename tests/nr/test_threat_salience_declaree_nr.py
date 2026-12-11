"""NR: threat_salience declaree dans forge_endocrine avec son recepteur reel."""
from __future__ import annotations

import time
from pathlib import Path

from nokido_agent.app import forge_endocrine as fe


def test_threat_salience_declaree_et_recepteur():
    assert "threat_salience" in fe.DEFAULT_HALF_LIVES
    assert fe.DEFAULT_HALF_LIVES["threat_salience"] > 0
    recs = fe.receptors("threat_salience")
    assert len(recs) >= 1
    assert "app/forge_homeostasis_orchestrator.py" in recs


def test_threat_salience_absente_de_emises_non_declarees_et_sans_recepteur(tmp_path, monkeypatch):
    db_path = tmp_path / "endocrine_test.db"
    monkeypatch.setattr(fe, "DB", Path(db_path))

    fe.release(
        hormone="threat_salience",
        level=0.8,
        ttl_s=120,
        source="test_nr",
        reason="test",
    )

    releve = fe.releve_lecture_seule()
    assert releve["ok"] is True
    assert "threat_salience" not in releve["emises_non_declarees"]
    assert "threat_salience" not in releve["emises_sans_recepteur"]

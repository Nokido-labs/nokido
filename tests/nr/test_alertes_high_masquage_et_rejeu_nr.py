"""NR — Alertes HIGH : fin du masquage R4 (organ_pulse) et rejeu exact R1 (persist)."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from nokido_agent.app import forge_critical_events as ce
from nokido_agent.tools import forge_organ_pulse as op


@pytest.fixture()
def isolated_ce_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "critical_events.db"
    monkeypatch.setattr(ce, "DB_PATH", db_path, raising=False)
    monkeypatch.setattr(ce, "_DB_PATH", db_path, raising=False)
    monkeypatch.setattr(ce, "_INITIALIZED", False, raising=False)
    ce._init_db()
    return db_path


def test_r4_signature_cause_stable() -> None:
    assert op.signature_cause("ram+disk") == "organ_pulse:heartbeat:disk+ram"
    assert op.signature_cause(["ram", "disk"]) == "organ_pulse:heartbeat:disk+ram"


def _pouls(*embolies: str) -> dict:
    return {"verdict": op.EMBOLIE, "embolies": list(embolies), "warns": [], "points": {}}


def test_r4_causes_differentes_deux_emises_meme_cause_silence(isolated_ce_db: Path) -> None:
    # Règle (6e8a0c947, doit_escalader) : ram = traitable, alerte seulement si persistant
    # (même signe au pouls précédent, fenêtre ESCALADE_FENETRE_S) ; disk = non traitable, alerte dès le 1er signal.
    emitted: list[tuple[str, str]] = []
    orig_alerter = ce.alerter_owner

    def _spy(sujet: str, gravite: str, detail: str = "", emetteur: str = "") -> str:
        res = orig_alerter(sujet, gravite, detail, emetteur)
        emitted.append((sujet, res))
        return res

    horloge = {"now": 1000.0}
    with patch.object(ce, "alerter_owner", side_effect=_spy), \
         patch.object(op, "PULSE_LOG", isolated_ce_db.parent / "pulse.jsonl"), \
         patch.object(op, "ESCALADE_ETAT", isolated_ce_db.parent / "escalade.json"), \
         patch("time.time", side_effect=lambda: horloge["now"]):
        op._alert(_pouls("ram"))        # t=1000 : ram 1re occurrence -> traitement, pas d'alerte
        horloge["now"] = 1060.0
        op._alert(_pouls("ram"))        # t=1060 : ram persiste -> alerte ram émise
        horloge["now"] = 1120.0
        op._alert(_pouls("disk"))       # t=1120 : disk non traitable -> alerte disk émise
        horloge["now"] = 1180.0
        op._alert(_pouls("disk"))       # t=1180 : même cause répétée dans la fenêtre -> silence

    assert emitted == [
        ("organ_pulse:heartbeat:ram", "emise"),
        ("organ_pulse:heartbeat:disk", "emise"),
        ("organ_pulse:heartbeat:disk", "silence"),
    ]


def test_r4_transition_ram_premier_signal_silence_puis_persistant_alerte(isolated_ce_db: Path) -> None:
    emitted: list[tuple[str, str]] = []
    orig_alerter = ce.alerter_owner

    def _spy(sujet: str, gravite: str, detail: str = "", emetteur: str = "") -> str:
        res = orig_alerter(sujet, gravite, detail, emetteur)
        emitted.append((sujet, res))
        return res

    horloge = {"now": 1000.0}
    with patch.object(ce, "alerter_owner", side_effect=_spy), \
         patch.object(op, "PULSE_LOG", isolated_ce_db.parent / "pulse.jsonl"), \
         patch.object(op, "ESCALADE_ETAT", isolated_ce_db.parent / "escalade.json"), \
         patch("time.time", side_effect=lambda: horloge["now"]):
        op._alert(_pouls("ram"))        # premier signal ram : aucune alerte owner
        assert emitted == []
        horloge["now"] = 1060.0         # le même signal ram persiste, dans la fenêtre de persistance
        op._alert(_pouls("ram"))        # -> alerte owner émise

    assert emitted == [("organ_pulse:heartbeat:ram", "emise")]


def test_r1_persist_dedup_exact_et_champ_different(isolated_ce_db: Path) -> None:
    with patch.object(ce, "_voie_haute_amygdale") as mock_amyg:
        id1 = ce.persist("test:high", "high", {"a": 1, "b": 2, "trace_id": "t1"})
        id2 = ce.persist("test:high", "high", {"b": 2, "a": 1, "trace_id": "t1"})
        id3 = ce.persist("test:high", "high", {"a": 1, "b": 3, "trace_id": "t1"})

    assert id1 > 0
    assert id2 == id1
    assert id3 != id1
    assert mock_amyg.call_count == 2

    with sqlite3.connect(isolated_ce_db) as conn:
        count = conn.execute("SELECT COUNT(*) FROM forge_critical_events").fetchone()[0]
        plan = conn.execute(
            "EXPLAIN QUERY PLAN "
            "SELECT id FROM forge_critical_events "
            "WHERE kind = ? AND severity = ? AND processed_at IS NULL AND payload = ? LIMIT 1",
            ("test:high", "high", "{}"),
        ).fetchall()

    assert count == 2
    plan_text = " ".join(str(row) for row in plan)
    assert "INDEX" in plan_text.upper()
    assert "SCAN forge_critical_events" not in plan_text


def test_doctrine_high_sans_habituation() -> None:
    assert ce._cle_habituation("test:high", "high", 1) is None

"""NR : une proposition deja appliquee peut etre REPROPOSEE malgre UNIQUE(param, pattern_code, suggested_value).

Vecu 13-14/11 (boucle L1 du RSI muette depuis le 19/10) : `l1_calibration` reproposait embed.batch_size 32 -> 40,
triplet deja present (applique le 15/10, puis retour a 32 par decision owner du 18/10). L'INSERT levait
IntegrityError (55 fois), l'issue WRITE_ERROR etait rangee sous un passage « ok » et l'applicateur ne voyait jamais
rien. Regle (docstring de _proposer) : une proposition deja appliquee n'empeche pas d'en reproposer une. La ligne
existante est ROUVERTE (en attente, date fraiche, nouvelle preuve) ; son passe est garde dans evidence.precedente.
Rien n'est supprime. La deduplication 24 h des propositions EN ATTENTE est inchangee.
"""
import json
import sqlite3

import pytest

from nokido_agent.app import forge_autonomous_loops as L
from nokido_agent.app import forge_db_path

SCHEMA = """CREATE TABLE orchestrator_recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, param TEXT NOT NULL, current_value TEXT, suggested_value TEXT,
    reason TEXT, confidence REAL, source_module TEXT, evidence TEXT, pattern_code TEXT,
    created_at TEXT DEFAULT (datetime('now')), applied_at TEXT, applied_by TEXT, rolled_back_at TEXT,
    UNIQUE(param, pattern_code, suggested_value))"""


@pytest.fixture()
def base(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.execute(SCHEMA)
    monkeypatch.setattr(forge_db_path, "write_retry", lambda op, **_: op(conn))
    monkeypatch.setattr(L, "record_evolution_experience", lambda rec: "exp-test")
    return conn


def _proposer(valeur="40", exp="l1cal-embed.batch_size-2"):
    issues = []
    ok = L._proposer("l1:embed.batch_size", "32", valeur, "calibration", 0.8,
                     evidence={"action": {"type": "set_param", "valeur": int(valeur), "exp_id": exp}}, issues=issues)
    return ok, issues


def test_triplet_deja_applique_est_rouvert(base):
    base.execute("INSERT INTO orchestrator_recommendations (param, current_value, suggested_value, evidence, "
                 "pattern_code, created_at, applied_at) VALUES ('l1:embed.batch_size', '32', '40', "
                 "'{\"action\": {\"exp_id\": \"l1cal-embed.batch_size-1\"}}', 'self_improvement_watch', "
                 "'2026-10-15 00:49:21', '2026-10-15 02:08:10')")
    ok, issues = _proposer()
    assert ok is True and issues == ["WRITTEN"]
    rows = base.execute("SELECT applied_at, created_at, evidence FROM orchestrator_recommendations").fetchall()
    assert len(rows) == 1
    applied_at, created_at, evidence = rows[0]
    assert applied_at is None and created_at > "2026-10-15 00:49:21"
    ev = json.loads(evidence)
    assert ev["action"]["exp_id"] == "l1cal-embed.batch_size-2"
    assert ev["precedente"]["applied_at"] == "2026-10-15 02:08:10"
    assert ev["precedente"]["evidence"]["action"]["exp_id"] == "l1cal-embed.batch_size-1"


def test_proposition_en_attente_recente_reste_dedupliquee(base):
    base.execute("INSERT INTO orchestrator_recommendations (param, current_value, suggested_value, pattern_code, "
                 "created_at) VALUES ('l1:embed.batch_size', '32', '40', 'self_improvement_watch', datetime('now'))")
    ok, issues = _proposer()
    assert ok is False and issues == ["DEDUPLICATED"]


def test_proposition_neuve_inseree(base):
    ok, issues = _proposer("24")
    assert ok is True and issues == ["WRITTEN"]
    assert base.execute("SELECT count(*) FROM orchestrator_recommendations").fetchone()[0] == 1

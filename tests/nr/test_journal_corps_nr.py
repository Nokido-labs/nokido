"""NR E-004 (matrice bus du corps, 16/12) -- journal d'evenements du corps `journal_corps`.

Decision : table append-only DANS forge_critical_events (meme organe, meme base), distincte de la file d'incidents :
SANS dedup (deux faits identiques = deux lignes), SANS amygdale, `seq` = id autoincrement durable, jamais purgee
par la routine des incidents. Un incident persiste y ajoute aussi sa ligne (un incident EST un evenement).
"""
from __future__ import annotations

import sys
import uuid
from datetime import datetime
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_critical_events as fce  # noqa: E402


@pytest.fixture()
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical_events.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False)
    monkeypatch.setattr(fce, "_voie_haute_amygdale", lambda *a, **k: None)
    return tmp_path


def test_deux_faits_identiques_deux_lignes_seq_croissant(base):
    a = fce.journaliser("LEDGER_SHA_CHANGED", "forge_context_ledger", {"uri": "x", "avant": "1", "apres": "2"})
    b = fce.journaliser("LEDGER_SHA_CHANGED", "forge_context_ledger", {"uri": "x", "avant": "1", "apres": "2"})
    assert a > 0 and b > a
    lignes = fce.lire_journal()
    assert [l["seq"] for l in lignes] == [a, b]


def test_journaliser_ne_sollicite_jamais_l_amygdale(base, monkeypatch):
    def _interdit(*_a, **_k):
        raise AssertionError("amygdale sollicitee par un evenement ordinaire")

    monkeypatch.setattr(fce, "_voie_haute_amygdale", _interdit)
    assert fce.journaliser("TACHE_TRANSITION", "forge_task_executor", {"de": "running", "vers": "done"}) > 0


def test_enveloppe_complete_et_epistemic_en_liste_blanche(base):
    seq = fce.journaliser("GROUND_RESULT", "forge_merge_gate", {"tests": 9}, execution_id="job_1",
                          parent_execution_id="job_0", target_id="tests/nr/x.py", spec_sha="abc",
                          epistemic="PROOF")
    (ev,) = fce.lire_journal(apres_seq=seq - 1)
    assert ev["seq"] == seq and ev["kind"] == "GROUND_RESULT" and ev["producer"] == "forge_merge_gate"
    uuid.UUID(ev["event_id"])
    assert datetime.fromisoformat(ev["ts"]).tzinfo is not None  # RFC 3339 avec fuseau
    assert ev["execution_id"] == "job_1" and ev["parent_execution_id"] == "job_0"
    assert ev["target_id"] == "tests/nr/x.py" and ev["spec_sha"] == "abc" and ev["epistemic"] == "PROOF"
    assert ev["payload"] == {"tests": 9}
    with pytest.raises(ValueError):
        fce.journaliser("X", "p", {}, epistemic="CERTAIN")
    with pytest.raises(ValueError):
        fce.journaliser("", "p", {})


def test_resultat_llm_par_defaut_observation_jamais_preuve(base):
    seq = fce.journaliser("AVIS", "agy", {"texte": "ok"})
    (ev,) = fce.lire_journal(apres_seq=seq - 1)
    assert ev["epistemic"] == "OBSERVATION"


def test_incident_repete_un_incident_deux_evenements(base):
    i1 = fce.persist("quarantine", "critical", {"cible": "x"})
    i2 = fce.persist("quarantine", "critical", {"cible": "x"})
    assert i1 == i2  # file d'incidents : dedup conserve
    evs = [e for e in fce.lire_journal() if e["kind"] == "quarantine"]
    assert len(evs) == 2  # journal : la repetition est un fait
    assert all(e["producer"] == "forge_critical_events" and e["payload"]["incident_id"] == i1 for e in evs)


def test_purge_des_incidents_ne_touche_pas_le_journal(base):
    fce.journaliser("TACHE_TRANSITION", "forge_task_executor", {"vers": "done"})
    with fce._conn() as c:
        c.execute("UPDATE journal_corps SET ts_unix = ts_unix - 400 * 86400")
    fce.purge_older_than(days=7)
    assert len(fce.lire_journal()) == 1


def test_retention_propre_au_journal_90_jours(base, monkeypatch):
    import types
    from nokido_agent.app import forge_critical_events as nce
    from nokido_agent.app import forge_glymphatic_gc as gc

    vieux = fce.journaliser("A", "p", {})
    recent = fce.journaliser("B", "p", {})
    with fce._conn() as c:
        c.execute("UPDATE journal_corps SET ts_unix = ts_unix - 91 * 86400 WHERE seq = ?", (vieux,))

    appels = []
    monkeypatch.setattr(nce, "DB_PATH", fce.DB_PATH)
    monkeypatch.setattr(nce, "_INITIALIZED", False)
    monkeypatch.setattr(nce, "backup", lambda: {"ok": True})
    monkeypatch.setattr(nce, "rotate_backups", lambda keep_last=7: 0)
    monkeypatch.setattr(nce, "purge_older_than", lambda days=7: 0)
    monkeypatch.setattr(nce, "purger_alertes", lambda jours=30: 0)
    monkeypatch.setattr(nce, "purger_etats", lambda jours=90: 0)
    orig_purger = nce.purger_journal
    monkeypatch.setattr(nce, "purger_journal", lambda jours=90: (appels.append(jours), orig_purger(jours=jours))[1])
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_hormones", types.SimpleNamespace(cleanup=lambda: 0))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_ast_index", types.SimpleNamespace(get_index=lambda **_k: None))
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_audit_log", types.SimpleNamespace(purge_older_than=lambda **_k: 0))

    res = gc.run_gc(vacuum=False, rotate=False, caches=True, hormone=False)
    assert res["ok"] is True
    assert appels == [90]
    assert [e["seq"] for e in fce.lire_journal()] == [recent]


def test_lire_journal_apres_seq_et_kind(base):
    a = fce.journaliser("A", "p", {})
    b = fce.journaliser("B", "p", {})
    c = fce.journaliser("A", "p", {})
    assert [e["seq"] for e in fce.lire_journal(apres_seq=a)] == [b, c]
    assert [e["seq"] for e in fce.lire_journal(kind="A")] == [a, c]

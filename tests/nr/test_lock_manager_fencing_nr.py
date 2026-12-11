"""NR fencing token du LockManager (reapplique 91e84c36e, Lot T1b)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_lock_manager as LM  # noqa: E402


def test_lock_manager_fencing_token_strictement_monotone(tmp_path):
    lm = LM.LockManager(db_path=tmp_path / "locks.db", default_timeout=2.0)

    tok1, f1 = lm.acquerir_avec_fencing("res:alpha", "AGENT_A", timeout=1.0)
    assert tok1 is not None
    assert f1 == 1
    assert lm.fencing_token_pour(tok1) == 1
    assert lm.get_state("res:alpha").fencing_token == 1

    assert lm.liberer(tok1) is True
    assert lm.dernier_fencing_token("res:alpha") == 1

    tok2, f2 = lm.acquerir_avec_fencing("res:alpha", "AGENT_B", timeout=1.0)
    assert tok2 is not None
    assert f2 == 2

    lm._forcer_holder("res:alpha", 999_999_999, 1.0)
    bilan = lm.recover_from_db()
    assert bilan["reclames"] == 1

    tok3, f3 = lm.acquerir_avec_fencing("res:alpha", "AGENT_C", timeout=1.0)
    assert tok3 is not None
    assert f3 == 3
    lm.liberer(tok3)


def test_lock_manager_reglement_jeton_perime_refuse(tmp_path):
    lm = LM.LockManager(db_path=tmp_path / "locks.db", default_timeout=2.0)

    tok1, f1 = lm.acquerir_avec_fencing("res:beta", "WORKER_1", timeout=1.0)
    assert f1 == 1
    lm._forcer_holder("res:beta", 999_999_998, 1.0)
    tok2, f2 = lm.acquerir_avec_fencing("res:beta", "WORKER_2", timeout=1.0)
    assert f2 == 2

    ok_stale, motif_stale = lm.valider_reglement("res:beta", f1)
    assert ok_stale is False
    assert "perime" in motif_stale.lower() or "fencing" in motif_stale.lower()

    assert lm.valider_reglement("res:beta", 999)[0] is False
    assert lm.valider_reglement("res:beta", 0)[0] is False
    assert lm.valider_reglement("res:beta", True)[0] is False

    ok_cur, _ = lm.valider_reglement("res:beta", f2)
    assert ok_cur is True
    lm.liberer(tok2)

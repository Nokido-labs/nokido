"""NR 09/12 (owner : « Oui, appliquer ») : `refus_contexte_a_l_assignation` est CABLE dans `handle_task_assign`.
Par le chemin reel : une consigne pointee citant un document qui ne sera pas servi est refusee a l'assignation,
avant toute tache creee ; une consigne sans document problematique passe (preuve negative)."""
from __future__ import annotations

import asyncio
import json
import sqlite3

import pytest

from tests.nr.test_contexte_par_pointeur_nr import _setup_assign_env, _sha12

pytestmark = pytest.mark.timeout(60)


def _assigner(tmp_path, monkeypatch, corps):
    reg, cons_dir, _jobs, _m2m = _setup_assign_env(tmp_path, monkeypatch)
    (cons_dir / "lot_nr.md").write_text(corps, encoding="utf-8")
    desc = "consigne:lot_nr.md@%s -- executer" % _sha12(corps)
    return json.loads(asyncio.run(reg.handle_task_assign({"agent": "CLAUDE_HEADLESS", "description": desc},
                                                          "CLAUDE", 1)))


def _taches(tmp_path):
    db = tmp_path / "sandbox" / "tasks.db"
    if not db.exists():
        return 0
    c = sqlite3.connect(str(db))
    try:
        return c.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    except sqlite3.OperationalError:
        return 0
    finally:
        c.close()


def test_document_introuvable_refuse_a_l_assignation(tmp_path, monkeypatch):
    res = _assigner(tmp_path, monkeypatch, "# Lot\nLire `docs/audits/INEXISTANT_NR_refus_tot_0912.md` d'abord.\n")
    assert res["ok"] is False
    assert "CONTEXTE_NON_SERVI" in res["error"] and "INEXISTANT_NR_refus_tot_0912.md" in res["error"]
    assert _taches(tmp_path) == 0


def test_consigne_sans_document_problematique_acceptee(tmp_path, monkeypatch):
    res = _assigner(tmp_path, monkeypatch, "# Lot\nCorriger la fonction, NR d'abord.\n")
    assert res["ok"] is True, res

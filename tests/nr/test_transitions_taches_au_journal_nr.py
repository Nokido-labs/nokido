"""NR E-006 (matrice bus, 16/12) -- toute transition de statut d'une tache atteint le journal du corps.

Choix : emission A LA SOURCE (fuseau neuromusculaire) -- un trigger SQLite dans tasks.db ecrit chaque transition dans
`task_transitions`, quel que soit l'ecrivain (hub, executeurs, outils : 56 sites `UPDATE tasks SET` au 16/12, un futur
site serait couvert sans rien faire). Un relais afferent idempotent la conduit au journal du corps (`journal_corps`),
cle unique (source, source_seq) : deux relais concurrents ne dupliquent rien. Retention : purge des transitions DEJA
conduites et vieilles de 30 j.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app"), str(RACINE / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_critical_events as fce  # noqa: E402
import forge_task_executor as fte  # noqa: E402

SRC = "tasks.db:task_transitions"


@pytest.fixture()
def bases(tmp_path, monkeypatch):
    monkeypatch.setattr(fce, "DB_PATH", tmp_path / "critical_events.db")
    monkeypatch.setattr(fce, "_INITIALIZED", False)
    tdb = tmp_path / "tasks.db"
    c = sqlite3.connect(str(tdb))
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, result TEXT)")
    c.commit()
    c.close()
    monkeypatch.setattr(fte, "TASKS_DB", tdb)
    c = fte._db()
    fte.ensure_transitions_schema(c)
    c.commit()
    c.close()
    return tdb


def _ecrire(tdb, sql, args):
    c = sqlite3.connect(str(tdb))
    c.execute(sql, args)
    c.commit()
    c.close()


def _transitions(tdb):
    c = sqlite3.connect(str(tdb))
    rows = c.execute("SELECT task_id, agent, de, vers FROM task_transitions ORDER BY seq").fetchall()
    c.close()
    return rows


def test_tout_ecrivain_est_couvert_par_le_trigger(bases):
    _ecrire(bases, "INSERT INTO tasks (id, agent, status) VALUES (?, ?, ?)", ("t1", "AGY", "pending"))
    _ecrire(bases, "UPDATE tasks SET status='running' WHERE id=?", ("t1",))
    _ecrire(bases, "UPDATE tasks SET result='x' WHERE id=?", ("t1",))  # statut inchange : pas une transition
    _ecrire(bases, "UPDATE tasks SET status='done', result='y' WHERE id=?", ("t1",))
    assert _transitions(bases) == [("t1", "AGY", None, "pending"), ("t1", "AGY", "pending", "running"),
                                   ("t1", "AGY", "running", "done")]


def test_relais_conduit_au_journal_dans_l_ordre(bases):
    _ecrire(bases, "INSERT INTO tasks (id, agent, status) VALUES (?, ?, ?)", ("t2", "OPENCODE_GLM", "pending"))
    _ecrire(bases, "UPDATE tasks SET status='done' WHERE id=?", ("t2",))
    assert fte.conduire_transitions() == 2
    evs = fce.lire_journal(kind="TACHE_TRANSITION")
    assert [(e["execution_id"], e["payload"]["de"], e["payload"]["vers"]) for e in evs] == [
        ("t2", None, "pending"), ("t2", "pending", "done")]
    assert all(e["payload"]["agent"] == "OPENCODE_GLM" and e["epistemic"] == "OBSERVATION" for e in evs)


def test_relais_idempotent_et_concurrent_sans_doublon(bases, monkeypatch):
    _ecrire(bases, "INSERT INTO tasks (id, agent, status) VALUES (?, ?, ?)", ("t3", "CLAUDE", "pending"))
    assert fte.conduire_transitions() == 1
    assert fte.conduire_transitions() == 0
    # relais concurrent qui lit un curseur perime : la cle (source, source_seq) refuse le doublon
    monkeypatch.setattr(fce, "curseur_source", lambda _s: 0)
    fte.conduire_transitions()
    assert len(fce.lire_journal(kind="TACHE_TRANSITION")) == 1


def test_purge_seulement_les_transitions_deja_conduites(bases):
    _ecrire(bases, "INSERT INTO tasks (id, agent, status) VALUES (?, ?, ?)", ("t4", "AGY", "pending"))
    fte.conduire_transitions()
    _ecrire(bases, "INSERT INTO tasks (id, agent, status) VALUES (?, ?, ?)", ("t5", "AGY", "pending"))
    _ecrire(bases, "UPDATE task_transitions SET ts = '2000-01-01T00:00:00Z'", ())
    fte.conduire_transitions(limite=0)  # rien conduit de plus : t5 doit survivre a la purge
    restantes = [r[0] for r in _transitions(bases)]
    assert restantes == ["t5"]


def test_relais_branche_dans_la_boucle_et_purge_declaree(bases, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from tools import forge_log_retention as flr

    _ecrire(bases, "INSERT INTO tasks (id, agent, status) VALUES (?, ?, ?)", ("t_loop", "AGY", "pending"))

    etapes_fond = []
    monkeypatch.setattr(fte, "_load_token", lambda: "tok-nr")
    monkeypatch.setattr(fte, "_peut_lancer_agy", lambda: (False, "nr"))
    monkeypatch.setattr(fte, "_hb_file", lambda _a=None: tmp_path / "hb.json")
    monkeypatch.setattr(fte, "_identite_executeur", lambda _a=None: {"sub": "nr", "prouve": False, "pourquoi": "nr"})
    monkeypatch.setattr(fte, "_claim_enforce", lambda: False)
    monkeypatch.setattr(fte, "_wt_tache_arme", lambda: False)
    monkeypatch.setattr(fte, "_empreinte_code", lambda _p: "emp1")
    monkeypatch.setattr(fte, "_etape_bornee", lambda nom, fn=None, **_kw: {"reprises": 0, "abandonnees": 0, "refilees": []}
                        if nom == "reclaim_expired" else ("NORMAL" if nom == "palier_pression" else None))

    def _spy_fond(nom, fn, *_a, **_kw):
        etapes_fond.append((nom, fn))
        if nom == "conduire_transitions":
            fn()

    monkeypatch.setattr(fte, "_etape_de_fond", _spy_fond)
    monkeypatch.setattr(fte, "_reclamation_permise", lambda _p: True)
    monkeypatch.setattr(fte, "_reveiller_enfants_depends", lambda _c: None)
    monkeypatch.setattr(fte, "_fetch_batch", lambda _c, _a=None: [])
    monkeypatch.setattr(fte, "_pouls_tour", lambda *_a, **_kw: None)
    monkeypatch.setattr(fte, "_pool_delegations", SimpleNamespace(shutdown=lambda wait=True: None))
    monkeypatch.setattr(fte, "_stop", False)

    fte.run_loop(agent_filter=None, once=True)

    assert ("conduire_transitions", fte.conduire_transitions) in etapes_fond
    assert [e["execution_id"] for e in fce.lire_journal(kind="TACHE_TRANSITION")] == ["t_loop"]
    assert "task_transitions" in flr.PURGEES_AILLEURS

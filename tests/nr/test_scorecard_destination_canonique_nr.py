"""NR 28/11 : la Scorecard d'une tache se persiste dans sandbox/tasks.db par DEFAUT, jamais dans RAG/embeddings.db.

Mesure (revue d'architecture externe, verifiee) : store_for_task(db_path="") visait RAG/embeddings.db (~45 Go,
base vivante) avec un ALTER TABLE ; les deux appelants (forge_mcp_registry, forge_scorecard_judge_job) passaient le
chemin a la main. Un appelant de plus sans chemin aurait ecrit dans la base RAG. Une seule destination canonique.
"""
import sqlite3

import nokido_agent.app.forge_scorecard as SC


def test_defaut_est_sandbox_tasks_db(monkeypatch):
    vus = []

    def faux_connect(chemin, *a, **k):
        vus.append(str(chemin).replace("\\", "/"))
        raise sqlite3.OperationalError("arret volontaire du test")
    monkeypatch.setattr(sqlite3, "connect", faux_connect)
    SC.store_for_task(SC.Scorecard.__new__(SC.Scorecard), "t0")
    assert vus, "aucune connexion tentee"
    assert vus[0].endswith("sandbox/tasks.db"), vus[0]
    assert "embeddings.db" not in vus[0]

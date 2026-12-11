"""NR 28/11 (F1/F2, P0 a, choix owner) : un livrable de delegation reussie est indexe au Context Ledger PAR POINTEUR
(sha, task_id, agent, provenance), pour que les taches aval le recoivent sans copie ni acces au worktree d'autrui.

Constat : forge_context_ledger servait les documents CITES dans les consignes, mais aucune livraison n'y entrait
(analyse externe 28/11, verifiee sur le code : aucun appel d'indexation a la cloture des delegations).
"""
import inspect
import sqlite3

import nokido_agent.app.forge_context_ledger as CL
import nokido_agent.tools.forge_task_executor as TE


def _base(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, description TEXT)")
    c.execute("INSERT INTO tasks VALUES ('T1', 'AGX', 'consigne factice')")
    c.commit()
    c.close()
    return db


def test_livrable_de_la_sauvegarde_est_indexe(tmp_path, monkeypatch):
    db = _base(tmp_path)
    monkeypatch.setattr(TE, "_db", lambda: sqlite3.connect(db))
    monkeypatch.setattr(TE, "_contrat_livrable", lambda d: {"type": "fichier", "chemins": ["e5/X.md"]})
    monkeypatch.setattr(TE, "ROOT", tmp_path)
    f = tmp_path / "sandbox" / "sauvegardes_executeurs" / "AGX" / "T1" / "e5" / "X.md"
    f.parent.mkdir(parents=True)
    f.write_text("livrable", encoding="utf-8")
    vus = []
    monkeypatch.setattr(CL, "observer", lambda uri, **k: vus.append((uri, k)) or {"sha256": "s"})
    assert TE._manifester_livraison("T1") == ["s"]
    uri, k = vus[0]
    assert uri.replace("\\", "/").endswith("sauvegardes_executeurs/AGX/T1/e5/X.md")
    assert k["task_id"] == "T1" and k["agent"] == "AGX" and k["meta"]["chemin_contrat"] == "e5/X.md"


def test_sans_contrat_rien_n_est_indexe(tmp_path, monkeypatch):
    db = _base(tmp_path)
    monkeypatch.setattr(TE, "_db", lambda: sqlite3.connect(db))
    monkeypatch.setattr(TE, "_contrat_livrable", lambda d: None)
    monkeypatch.setattr(CL, "observer", lambda uri, **k: (_ for _ in ()).throw(AssertionError("ne doit pas indexer")))
    assert TE._manifester_livraison("T1") == []


def test_la_cloture_reussie_manifeste_apres_mark_done():
    src = inspect.getsource(TE._clore_delegation)
    assert "_manifester_livraison(" in src
    assert src.index("_mark_done(") < src.index("_manifester_livraison(")

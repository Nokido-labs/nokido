"""NR 25/11 nuit (reprise, geste 2) : la lourdeur etait FIGEE a l'affectation. Le claim reestimait le candidat, mais
compter_taches_lourdes_en_vol faisait confiance a la colonne tasks.lourdeur : un rapport en lecture seule classe
« lourde » avant la regle par nature (aaa98dc70) gardait sa place parmi les lourdes en vol (« 3/3 »)."""
import sqlite3

from nokido_agent.app import forge_lane_admission as la

HIST_LOURD = {"duree_moy_s": 900.0, "rss_moy_mo": 1500.0}


def _base(rows):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE tasks (id TEXT, description TEXT, agent TEXT, status TEXT, lourdeur TEXT, taille TEXT)")
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,NULL)", rows)
    return c


def test_lourdeur_stockee_perimee_est_recalculee(monkeypatch):
    monkeypatch.setattr(la, "_historique_agent", lambda *a, **k: dict(HIST_LOURD))
    c = _base([
        ("t1", "consigne:x.md@abc -- mesure, lecture seule, rapport seul", "OPENCODE_GLM", "running", "lourde"),
        ("t2", "consigne:y.md@abc -- corriger le module, NR verts", "ANTIGRAVITY", "running", "lourde"),
    ])
    assert la.compter_taches_lourdes_en_vol(c) == 1


def test_estimation_en_echec_garde_la_valeur_stockee(monkeypatch):
    def _boom(*a, **k):
        raise RuntimeError("historique illisible")
    monkeypatch.setattr(la, "estimer_lourdeur", _boom)
    c = _base([
        ("t1", "consigne:x.md@abc -- mesure, lecture seule", "OPENCODE_GLM", "running", "lourde"),
        ("t2", "consigne:y.md@abc -- sans valeur", "ANTIGRAVITY", "claimed", None),
    ])
    # fail-closed : la valeur stockee tient ; sans valeur, la tache compte comme lourde
    assert la.compter_taches_lourdes_en_vol(c) == 2

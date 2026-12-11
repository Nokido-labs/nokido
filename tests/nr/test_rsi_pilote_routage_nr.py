"""NR pilote RSI routage (diagnostic owner 02/12, P1) : le noyau RSI + AdaptateurRoutage n'etaient appeles QUE par leurs
tests. Le pilote `piloter_campagne` fait tourner `forge_autonomous_loops.campagne` sur une tasks.db, en OBSERVATION :
exploration sur les taches ANCIENNES, validation sur les RECENTES (jamais vues), rien d'ecrit hors du dossier de sortie
(et du registre du noyau), aucun routeur touche, UNKNOWN jamais compte comme echec.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_autonomous_loops as AL  # noqa: E402
import forge_rsi_adaptateur_routage as RA  # noqa: E402

OUVERTE = lambda: {"autorisee": True, "etat": "ARME", "motif": "test"}  # noqa: E731


@pytest.fixture
def registre(monkeypatch):
    lignes = []
    monkeypatch.setattr(AL, "record_evolution_experience", lambda rec: lignes.append(rec) or f"e{len(lignes)}")
    monkeypatch.setattr(RA, "_registre_executeurs", lambda: {"A": "t", "B": "t", "C": "t"})
    return lignes


@pytest.fixture
def tasks_db(tmp_path):
    """Anciennes (janvier) : A domine en lourde. Recentes (fevrier) : A echoue -- la validation doit le voir."""
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (job_id TEXT, created_at TEXT, agent TEXT, status TEXT, cause_echec TEXT, lourdeur TEXT)")
    rows = []
    for i in range(30):
        rows.append((f"a{i}", f"2026-01-{1 + i % 28:02d}T10:00:{i:02d}", "A", "done", None, "lourde"))
    for i in range(10):
        rows.append((f"b{i}", f"2026-01-{1 + i:02d}T11:00:00", "B", "done", None, "lourde"))
    for i in range(20):
        rows.append((f"l{i}", f"2026-01-{1 + i:02d}T12:00:00", "C", "done", None, "legere"))
    for i in range(30):
        rows.append((f"ra{i}", f"2026-02-{1 + i % 28:02d}T10:00:{i:02d}", "A", "failed", "X", "lourde"))
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,?)", rows)
    c.commit()
    c.close()
    return db


def test_estimateur_stratifie_corrige_le_melange_de_cohortes():
    """Relecture externe 02/12 : l'ancien taux global notait chaque politique sur SA cohorte. Ici B est meilleur que
    A en lourde (60 % vs 50 %) mais a 80 taches lourdes contre 20 : l'ancien calcul preferait P1 (0,833 vs 0,733)."""
    rows = [("A", "done", None, "legere")] * 40
    rows += [("A", "done", None, "lourde")] * 10 + [("A", "failed", "X", "lourde")] * 10
    rows += [("B", "done", None, "lourde")] * 48 + [("B", "failed", "X", "lourde")] * 32
    ad = RA.AdaptateurRoutage(min_echantillons=5, lignes=rows)
    p1 = ad.evaluer({"legere": "A", "lourde": "A"})
    p2 = ad.evaluer({"legere": "A", "lourde": "B"})
    assert p1["statut"] == p2["statut"] == "PASS"
    assert p2["metriques"]["taux_succes"][0] > p1["metriques"]["taux_succes"][0]
    assert p2["support"] == {"legere": 40, "lourde": 80}


def test_support_minimal_par_classe_rend_unknown():
    rows = [("A", "done", None, "legere")] * 40 + [("A", "done", None, "lourde")] * 3
    ev = RA.AdaptateurRoutage(min_echantillons=5, lignes=rows).evaluer({"legere": "A", "lourde": "A"})
    assert ev["statut"] == "UNKNOWN" and "lourde=3" in ev["motif"]


def test_faux_executeurs_exclus_et_nommes(tasks_db, tmp_path, registre, monkeypatch):
    monkeypatch.setattr(RA, "_registre_executeurs", lambda: {"A": "t", "C": "t"})
    r = RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=4, min_echantillons=5, porte=OUVERTE, seed=8)
    assert r["identites_refusees"]["effectifs"] == {"B": 10}
    assert all("B" not in a for a in r["agents"].values())


def test_registre_illisible_n_admet_personne(tasks_db, tmp_path, registre, monkeypatch):
    monkeypatch.setattr(RA, "_registre_executeurs", lambda: None)
    r = RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=3, min_echantillons=5, porte=OUVERTE, seed=9)
    assert r["decision"].startswith("REGISTRE_ILLISIBLE") and r["agents"] == {}


def test_verdict_gagnant_dit_hypothese_a_tester_pas_promouvable():
    """Relecture externe 02/12 : « PROMOUVABLE » se lisait comme un feu vert ; le verdict dit une hypothese a tester."""
    import inspect
    src = inspect.getsource(RA)
    assert 'f"HYPOTHESE_A_TESTER' in src and 'f"PROMOUVABLE' not in src


def test_suspendus_et_escalade_hors_candidats(monkeypatch):
    """Campagne 02/12 : ANTIGRAVITY (suspendu par l'owner) et CLAUDE_HEADLESS (escalade seule) restaient candidats."""
    try:
        from nokido_agent.tools import forge_task_executor as te
    except ImportError:
        import forge_task_executor as te
    monkeypatch.setattr(te, "agents_executables",
                        lambda: {"ANTIGRAVITY": "agy", "CLAUDE_HEADLESS": "c", "OPENCODE_X": "opencode"})
    monkeypatch.setattr(te, "_JAMAIS_EN_REPLI", {"CLAUDE_HEADLESS"})
    monkeypatch.setattr(te, "_executeur_suspendu", lambda a, maintenant=None: "test" if a == "ANTIGRAVITY" else None)
    assert RA._registre_executeurs() == {"OPENCODE_X": "opencode"}


def test_agents_executables_vient_de_l_executeur():
    import forge_task_executor as TE
    ex = TE.agents_executables()
    assert "MAMMOUTH_HEADLESS" in ex and "ANTIGRAVITY_GCP" in ex
    assert not any(a.startswith("OAUTH_") or a == "WORKER" for a in ex)


def test_campagne_explore_plusieurs_genotypes_et_trace(tasks_db, tmp_path, registre):
    r = RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=12, min_echantillons=5, porte=OUVERTE, seed=1)
    genos = {json.dumps(c["genotype"], sort_keys=True) for c in r["candidats"]}
    assert len(genos) >= 2, r["candidats"]
    assert r["candidats"][0]["genotype"] == r["politique_initiale"], "c0 = politique observee, evaluee comme base"
    assert any(e.get("kind") == "candidate_eval" for e in registre), "chaque evaluation passe par le registre du noyau"
    assert (tmp_path / "sortie" / "rapport.json").is_file()


def test_validation_sur_taches_non_vues(tasks_db, tmp_path, registre):
    r = RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=8, min_echantillons=5, porte=OUVERTE, seed=2,
                            part_validation=0.3)
    s = r["scission"]
    assert s["exploration_fin"] < s["validation_debut"], s
    assert s["n_exploration"] + s["n_validation"] == 90 and s["n_validation"] == 27, s
    vb = r["validation"]["base"]
    # base observee sur l'exploration (janvier) : lourde -> A ; en validation (fevrier) A echoue toujours.
    assert r["politique_initiale"]["lourde"] == "A"
    assert vb["statut"] == "PASS" and vb["metriques"]["taux_succes"][0] == 0.0, vb


def test_observation_seule_rien_hors_sortie_ni_routeur(tasks_db, tmp_path, registre):
    avant_db = tasks_db.read_bytes()
    avant_mods = set(sys.modules)
    r = RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=6, min_echantillons=5, porte=OUVERTE, seed=3)
    assert tasks_db.read_bytes() == avant_db, "tasks.db en lecture seule"
    hors = {p.name for p in tmp_path.iterdir()} - {"tasks.db", "sortie"}
    assert not hors, hors
    nouveaux = {m for m in set(sys.modules) - avant_mods if "rout" in m.lower()}
    assert not nouveaux, f"routeur importe : {nouveaux}"
    assert "non appliqu" in r["decision"].lower() or not r["decision"].startswith("PROMOUVABLE"), r["decision"]


def test_taches_sans_lourdeur_hors_scission(tasks_db, tmp_path, registre):
    """Campagne reelle 02/12 (job_a0dd6d4f30fa) : avant le 23/11 tasks.db n'a pas de lourdeur ; ces taches remplissaient
    toute l'exploration -> politique initiale VIDE. Une tache sans classe ne sert ni a explorer ni a valider."""
    c = sqlite3.connect(tasks_db)
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,?)",
                  [(f"x{i}", f"2025-06-{1 + i % 28:02d}T09:00:{i:02d}", "A", "done", None, None) for i in range(40)])
    c.commit()
    c.close()
    r = RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=4, min_echantillons=5, porte=OUVERTE, seed=5)
    s = r["scission"]
    assert s["sans_lourdeur"] == 40 and s["n_exploration"] + s["n_validation"] == 90, s
    assert r["politique_initiale"] == {"legere": "C", "lourde": "A"}, r["politique_initiale"]


def test_porte_fermee_dit_halted(tasks_db, tmp_path, registre):
    fermee = lambda: {"autorisee": False, "etat": "DESARMEE", "motif": "test"}  # noqa: E731
    r = RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=4, min_echantillons=5, porte=fermee, seed=6)
    assert r["decision"].startswith("HALTED"), r["decision"]


def test_porte_par_defaut_portee_reglage_l1(tasks_db, tmp_path, registre, monkeypatch):
    """Une politique de routage est un REGLAGE (portee L1 de evolution_autorisee), pas une mutation de code (TOUT)."""
    vues = []

    class Juge:
        @staticmethod
        def evolution_autorisee(portee="TOUT"):
            vues.append(portee)
            return {"autorisee": True, "etat": "ARMEE", "motif": "test"}

    monkeypatch.setattr(RA, "_juge", lambda: Juge)
    RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=3, min_echantillons=5, seed=7)
    assert vues and set(vues) == {"L1"}, vues


def test_unknown_jamais_compte_comme_echec(tasks_db, tmp_path, registre):
    r = RA.piloter_campagne(tasks_db, tmp_path / "sortie", plafond_eval=4, min_echantillons=500, porte=OUVERTE, seed=4)
    assert all(c["statut"] == "UNKNOWN" for c in r["candidats"]), r["candidats"]
    assert r["decision"].startswith(("AUCUNE_ELITE", "INDECIDABLE")), r["decision"]

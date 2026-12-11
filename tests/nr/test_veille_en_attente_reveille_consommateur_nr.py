"""NR 26/11 (owner « câble ça ») : c'est le TRAVAIL en attente qui porte l'intention de réveil du consommateur.

Mesure du 26/11 : 3 veilles reprises par un passage direct `suspendu_owner -> pending` (hors create_job) sont restées
`pending keywords` de 15 h 15 à 17 h 30 : NokidoWatchAgent ne tournait pas, et seul create_job (cf2c53cdf) le
réveillait. Le cycle d'homéostasie appelle désormais `reveiller_si_travail_en_attente` quel que soit le chemin
d'entrée. Constitution : file illisible = ILLISIBLE sans réveil ; réveil en échec = nommé.
"""
import importlib
import inspect
import sqlite3


def _wa():
    return importlib.import_module("forge_watch_agent")


def _file(statuts):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE agent_chain_nodes (chain_id TEXT, step TEXT, status TEXT)")
    conn.executemany("INSERT INTO agent_chain_nodes VALUES (?,?,?)", statuts)
    return conn


def test_veille_pending_reveille_le_consommateur():
    appels = []
    conn = _file([("wj_a", "keywords", "pending"), ("wj_a", "search", "pending"), ("wj_b", "keywords", "pending"),
                  ("wj_c", "store", "done")])
    r = _wa().reveiller_si_travail_en_attente(conn=conn, reveil=lambda: appels.append(1) or "DEMANDE")
    assert appels == [1]
    assert r == {"etat": "DEMANDE", "chaines_en_attente": 2}


def test_veille_pending_pose_l_intention_docker_avant_le_reveil():
    """Interblocage :8080 : seul le worker posait docker.wanted ; arrete, il ne demarrait pas (dependance sans
    intention). Le travail en attente reclame Docker (par chaine, relache en fin de chaine) AVANT le reveil."""
    ordre = []
    conn = _file([("wj_a", "keywords", "pending"), ("wj_a", "search", "pending"), ("wj_b", "keywords", "pending")])
    r = _wa().reveiller_si_travail_en_attente(
        conn=conn, reveil=lambda: ordre.append("reveil") or "DEMANDE", reclamer=lambda c: ordre.append(c))
    assert ordre == ["wj_a", "wj_b", "reveil"]
    assert r["chaines_en_attente"] == 2


def test_rien_en_attente_ne_reclame_pas_docker():
    ordre = []
    conn = _file([("wj_c", "store", "done")])
    _wa().reveiller_si_travail_en_attente(conn=conn, reveil=lambda: "X", reclamer=lambda c: ordre.append(c))
    assert ordre == []


def test_rien_en_attente_ne_reveille_personne():
    appels = []
    conn = _file([("wj_c", "store", "done"), ("wj_d", "keywords", "suspendu_owner")])
    r = _wa().reveiller_si_travail_en_attente(conn=conn, reveil=lambda: appels.append(1) or "DEMANDE")
    assert appels == [] and r == {"etat": "RIEN_EN_ATTENTE", "chaines_en_attente": 0}


def test_file_illisible_ne_reveille_pas_et_le_dit():
    appels = []
    conn = sqlite3.connect(":memory:")  # pas de table : file ILLISIBLE, ni « vide » ni « pleine »
    r = _wa().reveiller_si_travail_en_attente(conn=conn, reveil=lambda: appels.append(1) or "DEMANDE")
    assert appels == [] and r["etat"] == "ILLISIBLE" and r["chaines_en_attente"] is None and r["motif"]


def test_reveil_en_echec_est_nomme():
    def boom():
        raise OSError("superviseur injoignable")

    conn = _file([("wj_a", "keywords", "pending")])
    r = _wa().reveiller_si_travail_en_attente(conn=conn, reveil=boom)
    assert r["etat"] == "REVEIL_ECHOUE" and r["chaines_en_attente"] == 1 and "superviseur injoignable" in r["motif"]


def test_sous_pytest_aucune_reclamation_docker_reelle(monkeypatch):
    """Revue 26/11 : sans `reclamer=`, la fonction ne doit pas atteindre le vrai claim_docker sous test."""
    import sys
    import types

    appels = []
    faux = types.ModuleType("forge_docker_keeper")
    faux.claim_docker = lambda cid: appels.append(cid)
    monkeypatch.setitem(sys.modules, "nokido_agent.tools.forge_docker_keeper", faux)
    conn = _file([("wj_a", "keywords", "pending")])
    _wa().reveiller_si_travail_en_attente(conn=conn, reveil=lambda: "DEMANDE")
    assert appels == []


def test_le_cycle_d_homeostasie_porte_ce_reveil():
    src = inspect.getsource(importlib.import_module("forge_homeostasis_orchestrator"))
    assert "reveiller_si_travail_en_attente" in src

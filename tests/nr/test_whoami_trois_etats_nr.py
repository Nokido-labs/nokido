# -*- coding: utf-8 -*-
"""NR (2026-11-06) : Defauts mesures whoami eval_agents et eval_executor.

1. whoami_eval_agents : 0 ligne dans la fenetre != FAUX -> ILLISIBLE ("aucun message dans la fenetre, absence non prouvee").
2. whoami_eval_agents : un seul actif ne donne pas un etat global VRAI couvrant les autres ; etat PAR agent,
   et si un attendu est muet, ce muet est ILLISIBLE (jamais couvert par un autre).
3. whoami_eval_executor : stopped, disabled et sleeping ont une nature distincte (POLITIQUE pour disabled,
   A_LA_DEMANDE pour sleeping, ARRETE pour stopped, PANNE pour etats durs).
4. whoami_eval_executor : running ne rend pas un age_s: 0.0 invente -> age reel ou None avec preuve="DECLARE".
   Si heartbeat present, l'utiliser.
5. whoami_eval_executor : ne code pas un seul executeur en dur, liste tous les NokidoTaskExecutor*,
   sortie bornee et ce qui est coupe se compte.
"""
import pytest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_mcp_registry as M  # noqa: E402


def test_eval_agents_zero_ligne_donne_illisible():
    # Cas 1 : 0 ligne dans la fenetre != FAUX. Doit donner ILLISIBLE
    res = M.whoami_eval_agents([], attendus=["RSS_WATCHER", "ANTIGRAVITY"])
    assert res["etat"] == "ILLISIBLE"
    assert "absence non prouvee" in res["raison"]
    assert res["agents"]["RSS_WATCHER"]["etat"] == "ILLISIBLE"
    assert res["agents"]["ANTIGRAVITY"]["etat"] == "ILLISIBLE"


def test_eval_agents_un_seul_actif_ne_couvre_pas_le_muet():
    # Cas 2 : RSS_WATCHER actif seul alors que AGY est attendu
    online = [{"agent": "RSS_WATCHER", "last": "11:30:00", "msgs": 4}]
    res = M.whoami_eval_agents(online, attendus=["RSS_WATCHER", "ANTIGRAVITY"])
    # AGY muet doit etre ILLISIBLE, jamais couvert par RSS_WATCHER
    assert res["agents"]["RSS_WATCHER"]["etat"] == "VRAI"
    assert res["agents"]["ANTIGRAVITY"]["etat"] == "ILLISIBLE"
    assert "absence non prouvee" in res["agents"]["ANTIGRAVITY"]["raison"]
    # L'etat global ne doit pas etre un VRAI trompeur
    assert res["etat"] == "ILLISIBLE"


def test_eval_agents_tous_actifs_donne_vrai():
    online = [
        {"agent": "RSS_WATCHER", "last": "11:30:00", "msgs": 4},
        {"agent": "ANTIGRAVITY", "last": "11:32:00", "msgs": 2},
    ]
    res = M.whoami_eval_agents(online, attendus=["RSS_WATCHER", "ANTIGRAVITY"])
    assert res["etat"] == "VRAI"
    assert res["agents"]["RSS_WATCHER"]["etat"] == "VRAI"
    assert res["agents"]["ANTIGRAVITY"]["etat"] == "VRAI"


def test_eval_executor_distingue_natures():
    # Cas 3 : disabled -> POLITIQUE, sleeping -> A_LA_DEMANDE, stopped -> ARRETE, crashed -> PANNE
    services = {
        "NokidoTaskExecutor1": {"status": "disabled", "restarts": 0},
        "NokidoTaskExecutor2": {"status": "sleeping", "restarts": 0},
        "NokidoTaskExecutor3": {"status": "stopped", "restarts": 0},
        "NokidoTaskExecutor4": {"status": "crashed", "restarts": 3},
    }
    res = M.whoami_eval_executor(services)
    execs = res["executeurs"]
    assert execs["NokidoTaskExecutor1"]["nature"] == "POLITIQUE"
    assert execs["NokidoTaskExecutor1"]["etat"] == "FAUX"
    assert execs["NokidoTaskExecutor2"]["nature"] == "A_LA_DEMANDE"
    assert execs["NokidoTaskExecutor2"]["etat"] == "FAUX"
    assert execs["NokidoTaskExecutor3"]["nature"] == "ARRETE"
    assert execs["NokidoTaskExecutor3"]["etat"] == "FAUX"
    assert execs["NokidoTaskExecutor4"]["nature"] == "PANNE"
    assert execs["NokidoTaskExecutor4"]["etat"] == "FAUX"


def test_eval_executor_aucun_age_invente():
    # Cas 4 : sans mesure, age_s doit etre None avec preuve "DECLARE" (aucun 0.0 invente)
    services = {
        "NokidoTaskExecutor": {"status": "running", "restarts": 0},
    }
    res = M.whoami_eval_executor(services, superviseur_lu_a=None)
    ex = res["executeurs"]["NokidoTaskExecutor"]
    assert ex["etat"] == "VRAI"
    assert ex["nature"] == "ACTIF"
    assert ex["age_s"] is None
    assert ex["preuve"] == "DECLARE"


def test_eval_executor_croise_heartbeat():
    # Cas 4 bis : avec heartbeat
    services = {
        "NokidoTaskExecutor": {"status": "running", "restarts": 0, "heartbeat": 1000.0},
    }
    res = M.whoami_eval_executor(services, superviseur_lu_a=1005.0)
    ex = res["executeurs"]["NokidoTaskExecutor"]
    assert ex["age_s"] == 5.0
    assert ex["preuve"] == "HEARTBEAT"


def test_eval_executor_liste_tous_et_borne():
    # Cas 5 : lister tous les executeurs NokidoTaskExecutor*, borner et compter les coupes
    services = {f"NokidoTaskExecutor_{i:02d}": {"status": "running"} for i in range(15)}
    res = M.whoami_eval_executor(services, limite=5)
    assert res["total"] == 15
    assert res["limite"] == 5
    assert res["coupes"] == 10
    assert len(res["executeurs"]) == 5

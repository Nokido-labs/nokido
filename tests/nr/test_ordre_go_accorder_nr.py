"""NR R0-b : la zone `go_owner` ne recoit les GO de l'owner que par le tray (ordre `go-accorder`).

(a) demander_ordre go-accorder depose une decision a_valider et n'ecrit RIEN ;
(b) seul le decideur, apres le Oui, ecrit go_owner/<cle> avec la provenance (ordre, horodatage) ;
(c) un agent qui ecrit la zone go_owner par le write-funnel est REFUSE, quel que soit son ring ;
(d) une cible hors motif [\\w\\-.]+ est refusee ;
(e) le PUCT (_percevoir_corps) relit ce GO.
"""
from __future__ import annotations

import asyncio
import json

import pytest

from nokido_agent.app import forge_ordres_bureau as ob
from nokido_agent.app import forge_swarm_blackboard as bb


@pytest.fixture(autouse=True)
def _isole(tmp_path, monkeypatch):
    monkeypatch.setattr(bb, "_DB", tmp_path / "swarm.db")
    monkeypatch.setattr(bb, "_writer_conn", None)
    bb.init_db()
    with ob._VERROU:
        ob._ORDRES.clear()
        ob._A_DECIDER.clear()
        ob._DECIDEURS.clear()
    ob.enregistrer_decideur("go-accord", ob.decideur_go_accorder)
    yield
    if bb._writer_conn is not None:
        bb._writer_conn.close()
    with ob._VERROU:
        ob._ORDRES.clear()
        ob._A_DECIDER.clear()
        ob._DECIDEURS.clear()


def _deposer(cible="item-42.v1"):
    return asyncio.run(ob.demander_ordre("agt_test", "go-accorder", cible=cible, raison="test"))


def test_a_depot_a_valider_sans_ecriture():
    res = _deposer()
    assert res.get("etat") == ob.DEPOSE and res.get("a_valider") is True and res.get("ordre")
    assert bb.read_zone("go_owner") == []


def test_b_decideur_ecrit_avec_provenance():
    ordre_id = _deposer()["ordre"]
    assert ob.prendre("TRAY").get("etat") == ob.ORDRE
    res = ob.decider("TRAY", ordre_id, True)
    assert res.get("etat") == "DECIDE" and res.get("oui") is True
    lignes = bb.read_zone("go_owner", key="item-42.v1")
    assert len(lignes) == 1
    prov = json.loads(lignes[0]["value"])
    assert prov["ordre"] == ordre_id and prov["horodatage"]


def test_b_non_n_ecrit_rien():
    ordre_id = _deposer()["ordre"]
    ob.prendre("TRAY")
    res = ob.decider("TRAY", ordre_id, False)
    assert res.get("oui") is False
    assert bb.read_zone("go_owner") == []


def test_b_agent_ne_peut_pas_decider():
    ordre_id = _deposer()["ordre"]
    ob.prendre("TRAY")
    res = asyncio.run(ob.demander_ordre("agt_test", "decision-oui", cible=ordre_id))
    assert res.get("etat") == ob.REFUSE
    assert bb.read_zone("go_owner") == []


@pytest.mark.parametrize("ring", [0, 1, 2, 3, 4])
def test_c_agent_refuse_quel_que_soit_le_ring(ring):
    res = asyncio.run(bb.apply_fact("go_owner", "GO forge", key="item-42.v1", source="agt", ring=ring))
    assert "error" in res
    assert bb.read_zone("go_owner") == []


@pytest.mark.parametrize("cible", ["", "a b", "a/b", "a;b", "x\n", "../x", "a@b"])
def test_d_cible_hors_motif_refusee(cible):
    res = asyncio.run(ob.demander_ordre("agt_test", "go-accorder", cible=cible))
    assert res.get("etat") == ob.REFUSE
    assert not ob._ORDRES


def test_e_puct_relit_le_go():
    from nokido_agent.tools import forge_roadmap_keeper as rk
    ordre_id = _deposer("item-42.v1")["ordre"]
    ob.prendre("TRAY")
    ob.decider("TRAY", ordre_id, True)
    go = rk._percevoir_corps()["go_owner"]
    assert go != "UNKNOWN"
    assert any("item-42.v1" in str(x) for x in go)

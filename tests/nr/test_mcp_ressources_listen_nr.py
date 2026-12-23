"""NR 03/12 (choix owner « Ajouter au hub ») : le hub sert des ressources MCP (2026-07-28) et `subscriptions/listen`.
Decision [[decision_roadmap_nod_portes_g0_g7]] : registre = verite, notification = signal « a change » (le client RELIT
l'etat versionne), autorisation PAR URI, jamais une source muette lue comme « rien ». Forme filaire alignee sur le SDK
TS v2 (listenRouter) contre lequel Nod est teste.
"""
from __future__ import annotations

import asyncio
import json
import os
import time

from nokido_agent.app import forge_mcp_ressources as res

SUB = "io.modelcontextprotocol/subscriptionId"


def _diag(tmp_path, **champs):
    p = tmp_path / "health_diagnostic.json"
    d = {"ts": "2026-12-03T22:49:09", "score": 93, "confiance": 0.95, "gaps": ["lacune A"]}
    d.update(champs)
    p.write_text(json.dumps(d), encoding="utf-8")
    return p


def test_projection_dit_absent_illisible_perime(tmp_path):
    assert res.projeter_besoins(tmp_path / "absent.json")["etat"] == "ABSENT"
    (tmp_path / "x.json").write_text("{pas du json", encoding="utf-8")
    assert res.projeter_besoins(tmp_path / "x.json")["etat"] == "ILLISIBLE"
    p = _diag(tmp_path)
    assert res.projeter_besoins(p)["etat"] == "FRAIS"
    vieux = time.time() - 7200
    os.utime(p, (vieux, vieux))
    assert res.projeter_besoins(p, perime_apres_s=3600)["etat"] == "PERIME"


def test_version_suit_le_contenu_pas_l_age(tmp_path):
    p = _diag(tmp_path)
    v1 = res.version_besoins(res.projeter_besoins(p))
    assert v1 == res.version_besoins(res.projeter_besoins(p))
    _diag(tmp_path, gaps=["lacune A", "lacune B"])
    assert res.version_besoins(res.projeter_besoins(p)) != v1


def test_autorisation_par_uri():
    uris = [r["uri"] for r in res.lister(ring=1)["resources"]]
    assert "nokido://body/delegation-context" in uris  # 17/12 DLG-010 (lot 2 Claude API)
    assert [u for u in uris if u != "nokido://body/delegation-context"] == [
        "nokido://besoins", "nokido://moltbook/reponses", "nokido://taches", "nokido://jobs",
        "nokido://abonnements", "nokido://corps"]
    assert res.lister(ring=3)["resources"] == []
    assert res.lire("nokido://besoins", ring=3) is None
    assert res.lire("nokido://inconnue", ring=0) is None


def test_filtre_obligatoire_et_honore_par_ring():
    assert res.analyser_filtre({}) is None
    f = res.analyser_filtre({"notifications": {"resourceSubscriptions": ["nokido://besoins", "nokido://x"],
                                               "resourcesListChanged": True}})
    assert res.filtre_honore(f, ring=1) == {"resourceSubscriptions": ["nokido://besoins"]}
    assert res.filtre_honore(f, ring=3) == {}


def _trames(gen, n):
    async def _prendre():
        out = []
        async for t in gen:
            out.append(t)
            if len(out) >= n:
                break
        await gen.aclose()
        return out
    return asyncio.run(_prendre())


def _json_de(trame):
    return json.loads(trame.split("data: ", 1)[1])


def test_flux_accuse_puis_signale_seulement_un_changement():
    versions = iter(["v1", "v1", "v2", "v2"])

    async def attendre():
        return None

    gen = res.flux_listen(7, {"resourceSubscriptions": ["nokido://besoins"]}, ring=1, server_info={"name": "t"},
                          attendre=attendre, version_de=lambda uri: next(versions))
    trames = [t for t in _trames(gen, 2) if t.startswith("event: message")]
    ack, maj = _json_de(trames[0]), _json_de(trames[1])
    assert ack["method"] == "notifications/subscriptions/acknowledged"
    assert ack["params"]["notifications"] == {"resourceSubscriptions": ["nokido://besoins"]}
    assert ack["params"]["_meta"][SUB] == 7
    assert maj["method"] == "notifications/resources/updated"
    assert maj["params"]["uri"] == "nokido://besoins" and maj["params"]["_meta"][SUB] == 7


def test_flux_rien_d_honore_se_termine_proprement():
    trames = _trames(res.flux_listen(9, {}, ring=3, server_info={"name": "t"}), 5)
    assert len(trames) == 2
    fin = _json_de(trames[1])
    assert fin["id"] == 9 and fin["result"]["resultType"] == "complete"
    assert fin["result"]["_meta"][SUB] == 9

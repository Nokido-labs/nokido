"""NR 08/12 (preuve push hub reel) : le hub sait COMBIEN de flux `subscriptions/listen` sont ouverts.

Defaut trouve : aucun compteur n'existait, la liberation d'un flux a la fermeture du client n'etait pas observable.
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_mcp_ressources as res  # noqa: E402

FILTRE = {"resourceSubscriptions": ["nokido://taches"]}


def _flux(filtre=FILTRE):
    async def attendre():
        await asyncio.sleep(3600)

    return res.flux_listen(1, filtre, ring=1, server_info={}, attendre=attendre, version_de=lambda u: "v")


def test_ouvert_puis_ferme_revient_a_l_etat_initial():
    async def scenario():
        initial = res.flux_ouverts()
        a, b = _flux(), _flux()
        await a.__anext__()
        await b.__anext__()
        assert res.flux_ouverts() == initial + 2
        await a.aclose()
        await b.aclose()
        assert res.flux_ouverts() == initial

    asyncio.run(scenario())


def test_annulation_pendant_l_attente_libere_le_flux():
    async def scenario():
        initial = res.flux_ouverts()
        gen = _flux()
        await gen.__anext__()
        suite = asyncio.ensure_future(gen.__anext__())
        await asyncio.sleep(0.05)
        suite.cancel()
        try:
            await suite
        except asyncio.CancelledError:
            pass
        assert res.flux_ouverts() == initial

    asyncio.run(scenario())


def test_la_ressource_abonnements_publie_le_compteur_sans_changer_sa_version():
    async def scenario():
        avant = json.loads(res.lire("nokido://abonnements", 1)["contents"][0]["text"])
        gen = _flux()
        await gen.__anext__()
        pendant = json.loads(res.lire("nokido://abonnements", 1)["contents"][0]["text"])
        await gen.aclose()
        assert pendant["flux_listen_ouverts"] == avant["flux_listen_ouverts"] + 1
        assert res.version_abonnements(avant) == res.version_abonnements(pendant)

    asyncio.run(scenario())

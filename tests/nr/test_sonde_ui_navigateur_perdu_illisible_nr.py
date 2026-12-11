"""NR 30/11 : la sonde d'interface transformait la mort de SON navigateur en 10 pannes de pages.

Mesure (alertes owner 30/11 ~22 h 20) : /rag, /swarm, /acp, /dashboard/diag, /forge/journal... toutes
`ERREUR_NAVIGATION (HTTP None) : BrowserContext.new_page: Connection closed` -> 10 alertes `error`. Aucun statut HTTP
n'a ete recu : c'est l'instrument (Playwright) qui ne regardait plus. Constitution : UNKNOWN != NO, TRANSPORT !=
APPLICATIF. Contrat : page jamais ouverte / navigateur perdu = SONDE_ILLISIBLE (jamais rouge) ; toutes illisibles =
INDISPONIBLE ; une vraie erreur de navigation sur une page ouverte reste ROUGE."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "tools", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import forge_ui_campaign as ui  # noqa: E402


class _Rep:
    status = 200


class _Page:
    def __init__(self, echec_goto=None):
        self.url = "http://127.0.0.1:7400/x"
        self._echec = echec_goto

    def on(self, *_a):
        pass

    async def goto(self, url, wait_until=None):
        if self._echec:
            raise RuntimeError(self._echec)
        return _Rep()

    async def wait_for_timeout(self, _ms):
        pass

    async def evaluate(self, _js):
        return 1

    async def close(self):
        pass


def _navigateur_mort(_path):
    async def _o():
        raise RuntimeError("BrowserContext.new_page: Connection closed while reading from the driver")
    return _o()


def test_navigateur_perdu_toutes_pages_indisponible():
    r = asyncio.run(ui.sonder(["/rag", "/swarm", "/acp"], _navigateur_mort, delai_s=5))
    assert r["rouges"] == [], "la mort du navigateur de la sonde fabrique des pages rouges"
    assert r["verdict"] == "INDISPONIBLE"
    assert {p["verdict"] for p in r["pages"]} == {"SONDE_ILLISIBLE"}


def test_vraie_erreur_de_navigation_reste_rouge():
    async def ouvrir(_path):
        return _Page(echec_goto="net::ERR_CONNECTION_REFUSED at http://127.0.0.1:7400/rag")
    r = asyncio.run(ui.sonder(["/rag"], ouvrir, delai_s=5))
    assert r["verdict"] == "ROUGE" and r["rouges"] == ["/rag"]


def test_mixte_saine_puis_navigateur_perdu_indetermine():
    etat = {"n": 0}

    def ouvrir(path):
        etat["n"] += 1
        if etat["n"] == 1:
            async def _ok():
                return _Page()
            return _ok()
        return _navigateur_mort(path)

    r = asyncio.run(ui.sonder(["/a", "/b"], ouvrir, delai_s=5))
    assert r["rouges"] == []
    assert r["verdict"] == "INDETERMINE", "une passe a moitie aveugle n'est ni saine ni malade"

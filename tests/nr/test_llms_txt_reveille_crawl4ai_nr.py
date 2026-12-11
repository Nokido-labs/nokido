"""NR 16/11 : l'ingesteur llms.txt REVEILLE crawl4ai a la demande au lieu de refuser.

Mesure du 16/11 (job_dcaa131e4fc5, Docker endormi par la regulation) : `--urls` sur la doc SearXNG ->
« REFUS : crawl4ai injoignable » (rc 4), remede MANUEL dans le message. Consigne owner permanente n°5
(CLAUDE.md) : Docker est DYNAMIQUE, il se reveille a la demande ; le defaut a corriger est toujours un reveil
trop lent. Les primitives existaient (forge_docker_agent.demander_crawl4ai, forge_chain_executor.attendre_crawl4ai,
deja branchees sur la chaine de veille) ; l'ingesteur ne les appelait pas.
Contrat : injoignable -> UNE reclamation, attente bornee ; venu -> pas de refus ; jamais venu -> refus qui le dit.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_ingest_llms_txt as fil  # noqa: E402

pytestmark = pytest.mark.timeout(60)


@pytest.fixture
def reveil(monkeypatch):
    etat = {"present": False, "demandes": 0, "vient": True}

    def faux_demander(par="inconnu", lancer=True):
        etat["demandes"] += 1
        if etat["vient"]:
            etat["present"] = True
        return True

    for nom in ("nokido_agent.app.forge_docker_agent", "forge_docker_agent"):
        try:
            monkeypatch.setattr(importlib.import_module(nom), "demander_crawl4ai", faux_demander)
        except Exception:  # noqa: BLE001 - alias absent : l'autre suffit
            pass
    monkeypatch.setattr(fil, "_crawl4ai_joignable", lambda *a, **k: etat["present"])
    monkeypatch.setattr(fil.time, "sleep", lambda _s: None)
    return etat


def test_injoignable_puis_reveille_ne_refuse_pas(reveil):
    assert fil._refus_sans_navigateur(False) is None
    assert reveil["demandes"] == 1


def test_jamais_venu_refuse_et_le_dit(reveil, monkeypatch):
    reveil["vient"] = False
    horloge = {"t": 0.0}

    def faux_maintenant():
        horloge["t"] += 50.0
        return horloge["t"]

    monkeypatch.setattr(fil.time, "monotonic", faux_maintenant)
    motif = fil._refus_sans_navigateur(False)
    assert motif and "REFUS" in motif and "reclame" in motif.lower(), motif
    assert reveil["demandes"] == 1


def test_present_aucune_demande(reveil):
    reveil["present"] = True
    assert fil._refus_sans_navigateur(False) is None
    assert reveil["demandes"] == 0


def test_sans_navigateur_explicite_ni_demande_ni_refus(reveil):
    assert fil._refus_sans_navigateur(True) is None
    assert reveil["demandes"] == 0

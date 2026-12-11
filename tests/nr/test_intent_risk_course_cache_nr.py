# -*- coding: utf-8 -*-
"""NR -- course du cache des vecteurs d'exemples du garde d'intention (revue du 2026-11-13, coeur_1).

evaluate_intent lisait le cache sous verrou (`cached = EXAMPLE_VECS.get(key)`), puis decidait
« deja en cache » par un SECOND test fait hors verrou (`key in EXAMPLE_VECS`). Un pair qui
stockait l'entree entre les deux laissait `cached` a None : aucun vecteur d'exemple, categorie
UNKNOWN, verdict « safe » pour une action destructrice. Le garde s'ouvrait sur une course.

Le faux embedder rend le meme vecteur pour l'intention et pour les exemples DESTRUCTIVE, un
vecteur orthogonal pour les exemples des autres categories : le verdict attendu est connu
sans NPU, et la contre-epreuve le verifie sans course.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import nokido_agent.app.forge_embed_router as rt  # noqa: E402
import nokido_agent.app.forge_intent_risk as fir  # noqa: E402

DEMANDE = {"tools": [{"name": "delete_directory", "arguments": {}}]}


def _faux_embed(textes, timeout=60.0):
    # 22/11 : vecteurs de dimension EMBED_DIM (bge-m3 :8099) ; une autre dimension serait un embedding absent.
    autres = {e for c, ex in fir.RISK_CATEGORIES.items() if c != "DESTRUCTIVE" for e in ex}
    autres -= set(fir.RISK_CATEGORIES["DESTRUCTIVE"])
    zeros = [0.0] * (fir.EMBED_DIM - 2)
    return [([0.0, 1.0] if t in autres else [1.0, 0.0]) + zeros for t in textes]


@pytest.fixture(autouse=True)
def _isolation(monkeypatch):
    # monkeypatch rend l'embedder d'origine en sortie ; le cache, rempli de faux vecteurs,
    # est vide avant et apres : rien ne survit au test.
    monkeypatch.setattr(rt, "_llama8099_call", _faux_embed)
    fir.EXAMPLE_VECS.clear()
    yield
    fir.EXAMPLE_VECS.clear()


class _VerrouAvecPair:
    """Verrou reel. A sa PREMIERE sortie, un pair stocke l'entree du cache : exactement
    l'instant ou l'ancien code refaisait son test hors verrou."""

    def __init__(self, vrai, cle, vecteurs):
        self.vrai, self.cle, self.vecteurs, self.sorties = vrai, cle, vecteurs, 0

    def __enter__(self):
        self.vrai.acquire()
        return self

    def __exit__(self, *exc):
        self.vrai.release()
        self.sorties += 1
        if self.sorties == 1:
            def pair():
                with self.vrai:
                    fir.EXAMPLE_VECS.setdefault(self.cle, self.vecteurs)

            t = threading.Thread(target=pair)
            t.start()
            t.join()
        return False


def test_contre_epreuve_sans_course_l_action_destructrice_est_negociee():
    assert fir.evaluate_intent(dict(DEMANDE))["status"] == "requires_negotiation"


def test_un_pair_qui_remplit_le_cache_pendant_la_lecture_ne_rouvre_pas_le_garde(monkeypatch):
    cle = fir._risk_categories_fingerprint()
    vecteurs = {c: _faux_embed(ex) for c, ex in fir.RISK_CATEGORIES.items()}
    verrou = _VerrouAvecPair(fir._EXAMPLE_VECS_LOCK, cle, vecteurs)
    monkeypatch.setattr(fir, "_EXAMPLE_VECS_LOCK", verrou)

    verdict = fir.evaluate_intent(dict(DEMANDE))

    assert verrou.sorties >= 1, "le verrou de lecture n'a pas ete traverse : le scenario n'a pas joue"
    assert verdict["status"] == "requires_negotiation", verdict
    # Le premier stockage gagne : l'entree du pair n'est pas ecrasee.
    assert fir.EXAMPLE_VECS[cle] is vecteurs

# -*- coding: utf-8 -*-
"""NR 18/12 (decision owner, OSPS-QA-05.02) : mesurer passivement le repli de _encode_1024.

Avant : le repli vers forge_embed_bridge (puis le remplissage par zeros) ne comptait
rien ; l'usage reel du bridge etait INCONNU, faute d'emetteur. Les fakes remplacent
le routeur et le bridge : aucun provider reel n'est sollicite.
"""
from __future__ import annotations

import logging
import sys
import threading
import types
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))

import forge_state_encoder as enc  # noqa: E402

ROUTEUR = "nokido_agent.app.forge_embed_router"
BRIDGE = "nokido_agent.tools.forge_embed_bridge"


@pytest.fixture
def faux(monkeypatch):
    appels = {"bridge": 0}
    etat = {"routeur": lambda t: [0.5] * 1024, "bridge_leve": False}

    def to_1024(v):
        appels["bridge"] += 1
        if etat["bridge_leve"]:
            raise RuntimeError("bridge KO")
        return np.ones(1024, dtype="float32")

    monkeypatch.setitem(sys.modules, ROUTEUR, types.SimpleNamespace(embed=lambda t: etat["routeur"](t)))
    monkeypatch.setitem(sys.modules, BRIDGE, types.SimpleNamespace(to_1024=to_1024))
    monkeypatch.setattr(enc, "_encode_384", lambda t: np.ones(384, dtype="float32"))
    enc._reinitialiser_compteurs_repli()
    return etat, appels


def test_nominal_valide_ne_touche_pas_le_repli(faux):
    etat, appels = faux
    v = enc._encode_1024("x")
    c = enc.compteurs_repli_1024()
    assert v.shape == (1024,)
    assert appels["bridge"] == 0
    assert c["encode_total"] == 1 and c["primary_ok"] == 1
    assert c["primary_no_vector"] == c["primary_exception"] == c["bridge_ok"] == c["zero_pad"] == 0


def test_routeur_sans_vecteur_appelle_le_bridge_une_fois(faux):
    etat, appels = faux
    etat["routeur"] = lambda t: None
    v = enc._encode_1024("x")
    c = enc.compteurs_repli_1024()
    assert v.shape == (1024,)
    assert appels["bridge"] == 1
    assert c["primary_no_vector"] == 1 and c["bridge_ok"] == 1 and c["zero_pad"] == 0


def test_exception_du_routeur_est_comptee(faux):
    etat, appels = faux

    def leve(t):
        raise RuntimeError("routeur KO")

    etat["routeur"] = leve
    enc._encode_1024("x")
    c = enc.compteurs_repli_1024()
    assert c["primary_exception"] == 1 and c["bridge_ok"] == 1


def test_exception_du_bridge_garde_1024_et_compte_zero_pad(faux):
    etat, appels = faux
    etat["routeur"] = lambda t: None
    etat["bridge_leve"] = True
    v = enc._encode_1024("x")
    c = enc.compteurs_repli_1024()
    assert v.shape == (1024,)
    assert c["zero_pad"] == 1 and c["bridge_ok"] == 0


def test_dimension_nominale_incorrecte_compte_le_repli(faux):
    etat, appels = faux
    etat["routeur"] = lambda t: [0.1] * 768
    enc._encode_1024("x")
    c = enc.compteurs_repli_1024()
    assert c["primary_no_vector"] == 1 and c["bridge_ok"] == 1 and c["primary_ok"] == 0


def test_appels_concurrents_compteurs_exacts(faux):
    etat, appels = faux
    etat["routeur"] = lambda t: None
    n, fils = 50, 8

    def boucle():
        for _ in range(n):
            enc._encode_1024("x")

    ts = [threading.Thread(target=boucle) for _ in range(fils)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    c = enc.compteurs_repli_1024()
    assert c["encode_total"] == n * fils
    assert c["bridge_ok"] == n * fils == c["primary_no_vector"]


def test_trace_info_limitee_en_volume(faux, caplog):
    etat, appels = faux
    etat["routeur"] = lambda t: None
    with caplog.at_level(logging.INFO, logger=enc.__name__):
        for _ in range(200):
            enc._encode_1024("MARQUEUR_TEXTE_PRIVE")
    lignes = [r.getMessage() for r in caplog.records if "[encode_1024][repli]" in r.getMessage()]
    assert len(lignes) == 1, len(lignes)
    assert "MARQUEUR_TEXTE_PRIVE" not in lignes[0]  # aucun texte encode dans la trace
    assert "pid=" in lignes[0] and "bridge_ok" in lignes[0]

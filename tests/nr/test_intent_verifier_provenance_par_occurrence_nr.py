# -*- coding: utf-8 -*-
"""NR 06/12 (2e lecture ChatGPT du vivant, verifiee) : _enregistrer_entree ne gardait que la PREMIERE
origine/session/extrait ; les occurrences suivantes etaient seulement COMPTEES. Impossible alors de prouver
qu'une veille vient d'une demande precise dans une conversation precise (phase 5 : intention -> veille)."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for p in (RACINE / "tools", RACINE / "app", RACINE):
    sys.path.insert(0, str(p))

import forge_intent_verifier as V  # noqa: E402


def _deux_occurrences():
    vus = {}
    V._enregistrer_entree(vus, "lance une veille sur les superoptimiseurs", 1_780_000_000.0, surface="claude",
                          origine="conv_claude_m/aaa/12", session="aaa", extrait="lance une veille sur ...")
    V._enregistrer_entree(vus, "lance une veille sur les superoptimiseurs", 1_781_000_000.0, surface="chatgpt",
                          origine="conv_chatgpt/bbb/3", session="bbb", extrait="relance la veille ...")
    assert len(vus) == 1
    return next(iter(vus.values()))


def test_chaque_occurrence_garde_sa_provenance():
    e = _deux_occurrences()
    assert e["occurrences"] == 2
    prov = e["provenances"]
    assert [p["origine"] for p in prov] == ["conv_claude_m/aaa/12", "conv_chatgpt/bbb/3"]
    assert [p["session"] for p in prov] == ["aaa", "bbb"]
    assert [p["surface"] for p in prov] == ["claude", "chatgpt"]
    assert all(p["horodatage"] for p in prov)
    assert prov[1]["extrait"] == "relance la veille ..."


def test_les_champs_historiques_restent_ceux_de_la_premiere_occurrence():
    e = _deux_occurrences()
    assert e["origine"] == "conv_claude_m/aaa/12"
    assert e["session"] == "aaa"
    assert e["vu_le"] == 1_780_000_000.0 and e["revu_le"] == 1_781_000_000.0

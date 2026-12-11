# -*- coding: utf-8 -*-
"""NR canari 06/12 (job_3ef4bbf59c9f) : gemini ne rendait que la question 6 sur 6 -> 5 questions ILLISIBLE pour tout
le jury. UNE relance bornee par juge, sur les SEULES questions omises (numeros d'origine gardes) ; toujours omise
apres la relance -> ILLISIBLE, jamais devinee."""
import json
import re

from nokido_agent.app import forge_watch_agent as W

Q = ["q un", "q deux", "q trois"]
A = ["a un", "a deux"]


def _juge_paresseux(appels):
    def j(p):
        appels.append(p)
        qs = json.loads(p[p.rindex("\n{") + 1:])["questions"]
        if len(appels) == 1:  # premier appel : seulement la derniere question
            qs = {k: v for k, v in qs.items() if k == max(qs, key=int)}
        return json.dumps([{"q": int(k), "statut": "PARTIELLE", "affirmations": [1], "raison": "r"} for k in qs])
    return j


def test_relance_sur_les_seules_omises():
    appels = []
    r = W.evaluer_couverture(Q, A, [_juge_paresseux(appels)])
    assert len(appels) == 2, appels
    assert set(json.loads(appels[1][appels[1].rindex("\n{") + 1:])["questions"]) == {"1", "2"}
    assert [x["statut"] for x in r] == ["PARTIELLE"] * 3, r


def test_toujours_omise_reste_illisible():
    appels = []

    def j(p):
        appels.append(p)
        return '[{"q": 3, "statut": "COUVERTE", "affirmations": [1], "raison": "r"}]'
    r = W.evaluer_couverture(Q, A, [j])
    assert len(appels) == 2 and [x["statut"] for x in r] == ["ILLISIBLE", "ILLISIBLE", "COUVERTE"], r

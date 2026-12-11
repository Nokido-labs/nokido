# -*- coding: utf-8 -*-
"""NR 05/12 soir (fiche colonies v3c, 668a1cdb0) : 25 verdicts « (secours) » -- les DEUX jures omettaient la meme fin
de liste (E21-E28). Cause : un seul prompt pour 37 affirmations x ~110 jetons ~ 4 070 > _NUM_PREDICT_JUGE_GRAND (4096,
plafond de sortie) -> la fin de la reponse est coupee, ses affirmations « absentes du jugement » partent au secours
lexical (jamais certifiant). Le jury juge par LOTS bornes : un juge qui ne rend que 12 verdicts par reponse juge
quand meme les 30 affirmations, dans l'ordre, et la trace dit le nombre de lots."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402

N = 30
AFF = [{"n": i, "affirmation": "affirmation sans chiffre numero %s" % chr(65 + i % 26), "ids": ["E%d" % i]}
       for i in range(1, N + 1)]
PREUVES = {"E%d" % i: "preuve textuelle %d" % i for i in range(1, N + 1)}


def _prompt(lot, preuves):
    return json.dumps([a["n"] for a in lot])


def _juge_coupe_a_12(prompt, **_k):
    ns = json.loads(prompt)[:12]  # plafond de sortie : au-dela, la reponse est coupee
    return json.dumps([{"n": n, "verdict": "SUPPORTED", "raison": "lu", "preuves": ["E%d" % n]} for n in ns])


def test_trente_affirmations_jugees_sans_secours(monkeypatch):
    monkeypatch.setenv("LAFORGE_JURY_LOT", "10")
    meta = {}
    out = W.juger_par_preuves(AFF, PREUVES, juge_fn=_juge_coupe_a_12, meta=meta, prompt_fn=_prompt)
    assert [v["n"] for v in out] == list(range(1, N + 1))
    secours = [v["n"] for v in out if "secours" in str(v.get("voie"))]
    assert secours == [], secours
    assert meta.get("lots") == 3


def test_sans_lots_la_coupure_part_au_secours(monkeypatch):
    """Temoin : lot plus grand que le plafond du juge -> la fin part au secours (le symptome du 05/12)."""
    monkeypatch.setenv("LAFORGE_JURY_LOT", "100")
    out = W.juger_par_preuves(AFF, PREUVES, juge_fn=_juge_coupe_a_12, meta={}, prompt_fn=_prompt)
    assert len([v for v in out if "secours" in str(v.get("voie"))]) == N - 12

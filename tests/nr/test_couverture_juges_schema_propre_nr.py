# -*- coding: utf-8 -*-
"""NR 05/12 soir (veille MCP wj_9c4ae5cb11 : couverture 6/6 ILLISIBLE) : les juges de couverture etaient ceux du jury
de preuves, dont le validateur exige le schema {n, verdict} ; la couverture repond {q, statut} -> les 6 grands modeles
rejetes « inexploitable », toutes les questions illisibles PAR CONSTRUCTION. Chaque usage valide SON schema."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from nokido_agent.app import forge_watch_agent as W  # noqa: E402

_COUV = '[{"q": 1, "statut": "COUVERTE", "affirmations": [1], "raison": "r"}]'
_PREUVES = '[{"n": 1, "verdict": "SUPPORTED"}]'


def _faux_grand(reponse):
    def _f(prompt, *, valide=None, **k):
        return reponse if (valide is None or valide(reponse)) else ""
    return _f


def test_couverture_par_defaut_accepte_son_schema(monkeypatch):
    monkeypatch.delenv("NOKIDO_JURY_LOCAL", raising=False)
    monkeypatch.setattr(W, "_llm_grand_modele", _faux_grand(_COUV))
    c = W.evaluer_couverture(["question ?"], ["affirmation certifiee"], W.jury_couverture_par_defaut())
    assert [x["statut"] for x in c] == ["COUVERTE"]


def test_jury_de_preuves_garde_son_schema(monkeypatch):
    monkeypatch.setattr(W, "_llm_grand_modele", _faux_grand(_COUV))
    assert W._juge_grand_modele("p", fournisseurs=("x",)) == ""  # {q, statut} n'est pas un verdict de preuve
    monkeypatch.setattr(W, "_llm_grand_modele", _faux_grand(_PREUVES))
    assert W._juge_grand_modele("p", fournisseurs=("x",)) == _PREUVES

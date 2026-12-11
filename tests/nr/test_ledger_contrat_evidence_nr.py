"""NR lot R3 -- contrat Evidence du Context Ledger (apports REA, docs/R_NOYAU_RSI_CONCEPTION.md).

observation != evaluation != interpretation != decision ; confiance OBSERVED/DERIVED/INFERRED ; autorite
juge_officiel > mesure_reproduite > observation_agent > hypothese_llm. Construction FAIL-CLOSED : valeur inconnue,
hypothese LLM « OBSERVED », ou conclusion sans parent = refus. La plus haute autorite tranche, jamais une moyenne.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "app"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import forge_context_ledger as CL  # noqa: E402


def test_observation_valide_sans_parent():
    e = CL.contrat_evidence("observation", "OBSERVED", "mesure_reproduite", limitations=["1 graine"])
    assert e["nature"] == "observation" and e["parents"] == [] and e["limitations"] == ["1 graine"]


@pytest.mark.parametrize("args", [
    ("rumeur", "OBSERVED", "juge_officiel"),          # nature inconnue
    ("observation", "SUR", "juge_officiel"),          # confiance inconnue
    ("observation", "OBSERVED", "chef"),              # autorite inconnue
    ("observation", "OBSERVED", "hypothese_llm"),     # un LLM n'observe pas
])
def test_construction_fail_closed(args):
    with pytest.raises(ValueError):
        CL.contrat_evidence(*args)


@pytest.mark.parametrize("nature", ["evaluation", "interpretation", "decision"])
def test_conclusion_exige_un_parent(nature):
    with pytest.raises(ValueError):
        CL.contrat_evidence(nature, "DERIVED", "observation_agent")
    assert CL.contrat_evidence(nature, "DERIVED", "observation_agent", parents=["ab12"])["parents"] == ["ab12"]


def test_plus_haute_autorite_tranche():
    h = CL.contrat_evidence("evaluation", "INFERRED", "hypothese_llm", parents=["p"])
    j = CL.contrat_evidence("evaluation", "OBSERVED", "juge_officiel", parents=["p"])
    m = CL.contrat_evidence("evaluation", "DERIVED", "mesure_reproduite", parents=["p"])
    assert CL.trancher_evidences([h, m, j]) is j
    assert CL.trancher_evidences([]) is None


def test_observer_evidence_porte_le_contrat_dans_meta(monkeypatch):
    vu = {}
    monkeypatch.setattr(CL, "observer", lambda uri, essence="", **kw: vu.update(uri=uri, **kw) or {"sha256": "x"})
    r = CL.observer_evidence("f.json", "verdict", "evaluation", "OBSERVED", "juge_officiel", parents=["p"], agent="A")
    assert r == {"sha256": "x"} and vu["meta"]["evidence"]["autorite"] == "juge_officiel" and vu["agent"] == "A"

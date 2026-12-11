"""NR C3a : garde de sortie bornee (2 reessais puis escalade) + conditions d'arret composables."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pytest  # noqa: E402

from app import forge_handoff as fh  # noqa: E402


@pytest.fixture
def scenario(monkeypatch):
    """LLM scripte : rend les reponses dans l'ordre (la derniere se repete) et note les messages recus."""
    vus: list[list[dict]] = []
    reponses: list = []

    def _faux_tour(agent, messages, with_tools):
        vus.append([dict(m) for m in messages])
        r = reponses[min(len(vus), len(reponses)) - 1]
        if isinstance(r, dict):
            return r
        return {"message": {"role": "assistant", "content": r}, "tool_calls": []}

    monkeypatch.setattr(fh, "_llm_round", _faux_tour)
    monkeypatch.setattr(fh, "_augment_with_dynamic_tools", lambda a: a)
    return reponses, vus


def _lancer(**kw):
    ag = fh.Agent(name="a", instructions="i")
    kw.setdefault("max_rounds", 8)
    return fh.run_swarm(ag, "go", {"a": ag}, throttle_check=False, **kw)


def _exige_ok(sortie):
    return (sortie == "OK", "reponds exactement OK")


def _outil_ping():
    def ping() -> str:
        return "pong"

    appel = {"message": {"role": "assistant", "content": "x"},
             "tool_calls": [{"function": {"name": "ping", "arguments": {}}}]}
    return ping, appel


def test_sans_garde_ni_arret_comportement_inchange(scenario):
    reponses, vus = scenario
    reponses.append("salut")
    r = _lancer()
    assert (r.final_agent, r.n_rounds, len(vus)) == ("a", 1, 1)
    assert r.escalade is False and r.arret is None


def test_refus_reinjecte_le_feedback_puis_accepte(scenario):
    reponses, vus = scenario
    reponses.extend(["non", "OK"])
    r = _lancer(garde=_exige_ok)
    assert len(vus) == 2
    assert any("reponds exactement OK" in m["content"] for m in vus[1])
    assert r.messages[-1]["content"] == "OK"
    assert r.escalade is False


@pytest.mark.parametrize("demande, appels", [(2, 3), (10, 3), (0, 1)])
def test_reessais_bornes_a_deux_puis_escalade(scenario, demande, appels):
    reponses, vus = scenario
    reponses.append("non")
    r = _lancer(garde=_exige_ok, max_reessais=demande)
    assert len(vus) == appels
    assert r.escalade is True
    assert r.arret.startswith("garde")


def test_garde_en_erreur_vaut_refus(scenario):
    reponses, vus = scenario
    reponses.append("OK")

    def _casse(sortie):
        raise ValueError("boum")

    r = _lancer(garde=_casse)
    assert len(vus) == 3 and r.escalade is True


def test_panne_transport_pendant_un_reessai_garde_l_escalade(scenario):
    reponses, vus = scenario
    panne = {"message": {"content": ""}, "tool_calls": [],
             "_router_meta": {"tools": True, "ok": False, "provider": "p", "error": "boum"}}
    reponses.extend(["non", panne])
    r = _lancer(garde=_exige_ok)
    assert len(vus) == 2
    assert r.escalade is True


def test_refus_pendant_max_rounds_n_est_jamais_rendu_comme_accepte(scenario):
    reponses, vus = scenario
    reponses.append("non")
    r = _lancer(garde=_exige_ok, max_rounds=1)
    assert len(vus) == 1
    assert r.escalade is True and r.arret == "max_rounds"


def test_arret_prime_sur_les_reessais_de_la_garde(scenario):
    reponses, vus = scenario
    reponses.append("non FIN")
    r = _lancer(garde=_exige_ok, arret=fh.TexteMentionne("FIN"))
    assert len(vus) == 1
    assert r.escalade is True and r.arret == "texte:FIN"


def test_ou_arrete_sur_la_premiere_condition_et_la_nomme(scenario):
    reponses, vus = scenario
    ping, appel = _outil_ping()
    reponses.append(appel)
    ag = fh.Agent(name="a", instructions="i", tools=[ping])
    r = fh.run_swarm(ag, "go", {"a": ag}, throttle_check=False,
                     arret=fh.MaxTours(2) | fh.TexteMentionne("FIN"))
    assert len(vus) == 2 and r.n_rounds == 2
    assert r.arret == "max_tours:2"
    assert r.escalade is False


def test_et_exige_les_deux_conditions(scenario):
    reponses, vus = scenario
    ping, appel = _outil_ping()
    fin = {"message": {"role": "assistant", "content": "FIN"}, "tool_calls": appel["tool_calls"]}
    reponses.extend([fin, appel, fin])
    ag = fh.Agent(name="a", instructions="i", tools=[ping])
    r = fh.run_swarm(ag, "go", {"a": ag}, throttle_check=False,
                     arret=fh.MaxTours(2) & fh.TexteMentionne("FIN"))
    assert len(vus) == 3
    assert r.arret == "max_tours:2&texte:FIN"


@pytest.mark.parametrize("max_rounds", [8, 3])
def test_budget_cumule(scenario, max_rounds):
    reponses, vus = scenario
    ping, appel = _outil_ping()
    appel["message"]["content"] = "x" * 40
    reponses.append(appel)
    ag = fh.Agent(name="a", instructions="i", tools=[ping])
    r = fh.run_swarm(ag, "go", {"a": ag}, throttle_check=False, max_rounds=max_rounds,
                     arret=fh.Budget(100))
    assert len(vus) == 3
    assert r.arret == "budget:100"

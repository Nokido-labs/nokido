"""NR -- GOAP couple au conseiller et a la delegation, en trois points (owner 27/11, choix « Trois points »).

(a) `plan_relu` : le conseiller relit un plan A* avant envoi ; une OBJECTION nommant une action du plan fait
    replanifier sans elle, et l'original reste si aucune alternative n'existe. Un conseiller muet donne
    SANS_AVIS, jamais OK (UNKNOWN n'est pas NO).
(b) Sur un refus A*, le conseiller peut proposer un SOUS-BUT fait de faits CONNUS du catalogue : le planificateur
    rend un plan PARTIEL_CONSEIL vers lui. Un fait inconnu est ecarte : le LLM n'invente ni action ni fait.
(c) `poursuivre` : execution pas a pas, avec un nouveau plan quand une action echoue OU quand son capteur dit que
    l'effet n'est pas atteint (REQUESTED n'est pas ACHIEVED). `action_deleguee` = action `task assign`.
Aucun appel hub, LLM ni reseau : conseiller et _hub_call factices.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.tools import forge_goap_hub_bridge as gb
except ImportError:  # pragma: no cover - selon la racine d'import
    from tools import forge_goap_hub_bridge as gb

import pytest

Action, Goal, GOAPPlanner = gb.Action, gb.Goal, gb.GOAPPlanner
KW = {"intuition": False, "doubt_reflex": False}


@pytest.fixture(autouse=True)
def _conseiller_allume(monkeypatch):
    # l'environnement des jobs porte LAFORGE_CONSEILLER=0 (mesure job_4644f5b73750) : le NR fixe son interrupteur
    monkeypatch.setenv("LAFORGE_CONSEILLER", "1")


def _planner(conseil, *actions):
    p = GOAPPlanner()
    for a in actions:
        p.add_action(a)
    appels = []

    def fn(phase, capsule):
        appels.append((phase, capsule))
        return conseil(phase, capsule) if callable(conseil) else conseil
    p.conseiller_fn = fn
    return p, appels


def _noms(plan):
    return [a.name for a in plan]


def _but(**effets):
    return Goal("G", 1, {}, effets or {"g": True})


DEUX_VOIES = (Action("court", 1, {}, {"g": True}, "t"), Action("long", 5, {}, {"g": True}, "t"))


def test_a_objection_fait_replanifier_sans_l_action_contestee():
    avis = json.dumps({"verdict": "OBJECTION", "action": "court", "motif": "efface la reference"})
    p, appels = _planner(avis, *DEUX_VOIES)
    r = p.plan_relu({}, _but(), **KW)
    assert _noms(r) == ["long"] and r.ok
    assert r.details["conseil_plan"]["objection"] == "court"
    assert r.details["conseil_plan"]["remplace"] is True
    assert appels and appels[0][0] == "plan" and "court" in appels[0][1]


def test_a_objection_sans_alternative_garde_l_original_et_le_dit():
    avis = json.dumps({"verdict": "OBJECTION", "action": "seule"})
    p, _ = _planner(avis, Action("seule", 1, {}, {"g": True}, "t"))
    r = p.plan_relu({}, _but(), **KW)
    assert _noms(r) == ["seule"] and r.ok
    assert r.details["conseil_plan"]["remplace"] is False


def test_a_conseiller_muet_donne_sans_avis_jamais_ok():
    p, _ = _planner("", *DEUX_VOIES)
    r = p.plan_relu({}, _but(), **KW)
    assert _noms(r) == ["court"]
    assert r.details["conseil_plan"]["verdict"] == "SANS_AVIS"


def test_a_interrupteur_global_coupe_tout_appel(monkeypatch):
    monkeypatch.setenv("LAFORGE_CONSEILLER", "0")
    p, appels = _planner(json.dumps({"verdict": "OBJECTION", "action": "court"}), *DEUX_VOIES)
    r = p.plan_relu({}, _but(), **KW)
    assert _noms(r) == ["court"] and appels == []
    assert r.details["conseil_plan"]["verdict"] == "DESACTIVE"


def test_b_refus_puis_sous_but_connu_donne_un_plan_partiel():
    # g exige k, que rien ne produit : A* refuse ; le conseiller propose le palier x (fait connu)
    p, appels = _planner(lambda ph, c: json.dumps({"sous_but": {"x": True}}) if ph == "refus" else "",
                         Action("prepare", 1, {}, {"x": True}, "t"),
                         Action("finit", 1, {"x": True, "k": True}, {"g": True}, "t"))
    r = p.plan_relu({}, _but(), **KW)
    assert r.refus == gb.REFUS_PARTIEL_CONSEIL and not r.ok
    assert _noms(r) == ["prepare"]
    assert r.details["sous_but"] == {"x": True}
    assert any(ph == "refus" for ph, _ in appels)


def test_b_fait_inconnu_ecarte_le_refus_reste():
    p, _ = _planner(lambda ph, c: json.dumps({"sous_but": {"invente": True}}) if ph == "refus" else "",
                    Action("finit", 1, {"k": True}, {"g": True}, "t"))
    r = p.plan_relu({}, _but(), **KW)
    assert r.refus not in (None, gb.REFUS_PARTIEL_CONSEIL)
    assert r.details["conseil_refus"]["ecartes"] == ["invente"]


def test_c_echec_d_action_fait_replanifier_vers_l_alternative():
    p, _ = _planner("", *DEUX_VOIES)
    p._hub_call = lambda a: {"ok": a.name != "court", "error": "panne" if a.name == "court" else None}
    b = p.poursuivre({}, _but(), max_replans=2, **KW)
    assert b["atteint"] is True and b["replans"] == 1
    assert [j["action"] for j in b["journal"]] == ["court", "long"]


def test_c_capteur_contredit_l_effet_requested_n_est_pas_achieved():
    mesure = {"g": False}
    a1 = Action("demande", 1, {}, {"g": True}, "t", capteur=lambda: dict(mesure))
    a2 = Action("refait", 4, {}, {"g": True}, "t")
    p, _ = _planner("", a1, a2)
    p._hub_call = lambda a: {"ok": True}
    b = p.poursuivre({}, _but(), max_replans=2, **KW)
    assert b["journal"][0]["atteint"] is False  # rc ok, effet non mesure : pas atteint
    assert b["atteint"] is True and b["journal"][-1]["action"] == "refait"


def test_c_borne_de_replanification_dite():
    p, _ = _planner("", Action("toujours_ko", 1, {}, {"g": True}, "t"))
    p._hub_call = lambda a: {"ok": False, "error": "panne"}
    b = p.poursuivre({}, _but(), max_replans=2, **KW)
    assert b["atteint"] is False and b["motif"] == "BORNE_REPLANS"


def test_c_action_deleguee_est_un_task_assign():
    a = gb.action_deleguee("nr_rouge", 3, {}, {"nr_rouge_ecrit": True}, agent="ANTIGRAVITY",
                           consigne="consigne:x.md@abc", contrat={"type": "fichier", "chemins": ["t.py"]})
    assert a.hub_tool == "task" and a.hub_args["action"] == "assign"
    assert a.hub_args["agent"] == "ANTIGRAVITY" and a.hub_args["contrat"]["chemins"] == ["t.py"]

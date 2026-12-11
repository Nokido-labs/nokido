"""NR -- anomalie de Sussman (owner 27/11, STRIPS) sur le GOAP A* de tools/forge_goap_hub_bridge.py.

Monde des blocs : C sur A, A et B sur la table ; but A sur B ET B sur C. Un solveur qui traite les sous-buts l'un apres
l'autre echoue (poser A sur B d'abord interdit B sur C sans defaire). A* sur l'etat COMPLET doit trouver l'optimum en
3 coups (C -> table, B -> C, A -> B), et tout plan rendu doit etre EXECUTABLE pas a pas (preconditions vraies a chaque
pas, but atteint a la fin). Aucun appel hub ni LLM.
"""
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.tools import forge_goap_hub_bridge as gb
except ImportError:  # pragma: no cover
    from tools import forge_goap_hub_bridge as gb

BLOCS = "ABC"


def _actions():
    acts = []
    for x, y in itertools.permutations(BLOCS, 2):
        # poser x (sur la table) sur y
        acts.append(gb.Action("empiler_%s_%s" % (x, y), 1,
                              {"libre_%s" % x: True, "libre_%s" % y: True, "table_%s" % x: True},
                              {"sur_%s_%s" % (x, y): True, "libre_%s" % y: False, "table_%s" % x: False}, "t"))
        # poser x (pris sur y) sur la table
        acts.append(gb.Action("depiler_%s_%s" % (x, y), 1,
                              {"libre_%s" % x: True, "sur_%s_%s" % (x, y): True},
                              {"sur_%s_%s" % (x, y): False, "libre_%s" % y: True, "table_%s" % x: True}, "t"))
    return acts


def _etat_initial():
    e = {"sur_%s_%s" % (x, y): False for x, y in itertools.permutations(BLOCS, 2)}
    e.update({"table_%s" % b: True for b in BLOCS})
    e.update({"libre_%s" % b: True for b in BLOCS})
    e.update({"sur_C_A": True, "table_C": False, "libre_A": False})
    return e


def _executer(plan, etat):
    s = dict(etat)
    for a in plan:
        manque = {k: v for k, v in a.preconditions.items() if s.get(k) != v}
        assert not manque, "precondition fausse pour %s : %s" % (a.name, manque)
        s.update(a.effects)  # S' = (S \ Del) u Add
    return s


def test_sussman_plan_optimal_et_executable():
    p = gb.GOAPPlanner()
    for a in _actions():
        p.add_action(a)
    but = gb.Goal("tour_ABC", 1, {}, {"sur_A_B": True, "sur_B_C": True})
    r = p.plan(_etat_initial(), but, intuition=False, doubt_reflex=False)
    assert r.ok, r.as_dict()
    assert [a.name for a in r] == ["depiler_C_A", "empiler_B_C", "empiler_A_B"]
    fin = _executer(r, _etat_initial())
    assert fin["sur_A_B"] and fin["sur_B_C"]


def _executer_primitives(plan, etat):
    """Execute SEULEMENT les actions primitives : une composite pure (sous_but, sans outil) ne change rien au
    monde, son sous-plan inline l'a deja fait. Ses effets DECLARES ne doivent pas masquer l'etat reel."""
    s = dict(etat)
    for a in plan:
        if a.sous_but is not None and not a.hub_tool:
            continue
        manque = {k: v for k, v in a.preconditions.items() if s.get(k) != v}
        assert not manque, "precondition fausse pour %s : %s" % (a.name, manque)
        s.update(a.effects)
    return s


def test_sussman_par_sous_buts_hierarchiques_jamais_de_plan_mensonger():
    # deux composites, chacune resout son sous-but par sous-GOAP : l'ordre « A sur B d'abord » oblige le second
    # sous-plan a DEFAIRE A sur B. Tout plan rendu doit laisser le monde REEL au but ; sinon un refus nomme.
    p = gb.GOAPPlanner()
    for a in _actions():
        p.add_action(a)
    for x, y in (("A", "B"), ("B", "C")):
        p.add_action(gb.Action("faire_%s_sur_%s" % (x, y), 1, {}, {"sur_%s_%s" % (x, y): True}, "",
                               sous_but=gb.Goal("sb_%s%s" % (x, y), 1, {}, {"sur_%s_%s" % (x, y): True})))
    but = gb.Goal("tour_ABC", 1, {}, {"sur_A_B": True, "sur_B_C": True})
    r = p.plan(_etat_initial(), but, intuition=False, doubt_reflex=False)
    if not r.ok:
        assert r.refus, "refus muet"
        return
    fin = _executer_primitives(r, _etat_initial())
    assert fin["sur_A_B"] and fin["sur_B_C"], ("plan mensonger : le monde reel n'est pas au but",
                                              [a.name for a in r])


def test_sussman_par_poursuivre_atteint_le_but_en_mesurant():
    p = gb.GOAPPlanner()
    for a in _actions():
        p.add_action(a)
    p.conseiller_fn = lambda phase, capsule: ""
    p._hub_call = lambda a: {"ok": True}
    but = gb.Goal("tour_ABC", 1, {}, {"sur_A_B": True, "sur_B_C": True})
    b = p.poursuivre(_etat_initial(), but, intuition=False, doubt_reflex=False)
    assert b["atteint"] is True and b["replans"] == 0
    assert [j["action"] for j in b["journal"]] == ["depiler_C_A", "empiler_B_C", "empiler_A_B"]

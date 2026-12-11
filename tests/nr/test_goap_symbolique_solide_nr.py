"""NR — GOAP symbolique solide, lot A (consigne goap_symbolique_solide.md).

Rouge sur l'ancien `_bfs` (cout ignore, profondeur 6, `[]` muet, pas de sous-but,
egalite `state.get(k) == v`) ; vert sur l'A* optimal a refus nommes de
tools/forge_goap_hub_bridge.py. Aucun appel hub, LLM ni reseau : intuition=False.
Livre par AGY (tache/antigravity/b2455a1c708f, 46894684e) ; test de profondeur reecrit par Claude le 26/11.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.tools import forge_goap_hub_bridge as gb
except ImportError:  # pragma: no cover - selon la racine d'import
    from tools import forge_goap_hub_bridge as gb

Action, Goal, GOAPPlanner = gb.Action, gb.Goal, gb.GOAPPlanner


def _planner(*actions):
    p = GOAPPlanner()
    for a in actions:
        p.add_action(a)
    return p


def _plan(p, etat, but, **kw):
    return p.plan(etat, but, intuition=False, doubt_reflex=False, **kw)


def _but(name="G", **effets):
    return Goal(name, 1, {}, effets or {"g": True})


def _noms(plan):
    return [a.name for a in plan]


def test_optimalite_chemin_moins_cher_prefere_au_plus_court():
    p = _planner(
        Action("direct_cher", 10, {}, {"g": True}, "t"),
        Action("etape_a", 1, {}, {"x": True}, "t"),
        Action("etape_b", 1, {"x": True}, {"g": True}, "t"),
    )
    r = _plan(p, {}, _but())
    assert _noms(r) == ["etape_a", "etape_b"]
    assert r.refus is None and r.ok
    assert r.cout == 2


def test_heuristique_admissible_action_multi_effets():
    # une action produit les 2 faits du but : h ne doit pas surestimer (optimum = 3)
    p = _planner(
        Action("double", 3, {}, {"g": True, "h": True}, "t"),
        Action("seul_g", 2, {}, {"g": True}, "t"),
        Action("seul_h", 2, {}, {"h": True}, "t"),
    )
    r = _plan(p, {}, _but(g=True, h=True))
    assert _noms(r) == ["double"] and r.cout == 3


def test_determinisme_egalite_departagee_par_nom():
    a1 = Action("beta", 1, {}, {"g": True}, "t")
    a2 = Action("alpha", 1, {}, {"g": True}, "t")
    r1 = _plan(_planner(a1, a2), {}, _but())
    r2 = _plan(_planner(a2, a1), {}, _but())
    assert _noms(r1) == _noms(r2) == ["alpha"]


def test_refus_deja_satisfait():
    p = _planner(Action("a", 1, {}, {"g": True}, "t"))
    r = _plan(p, {"g": True}, _but())
    assert r == [] and r.refus == gb.REFUS_DEJA_SATISFAIT == "DEJA_SATISFAIT"


def test_refus_inatteignable_nomme_avec_faits_manquants():
    p = _planner(Action("a", 1, {}, {"x": True}, "t"))
    r = _plan(p, {}, _but(g=True, x=True))
    assert r == []
    assert r.refus == gb.REFUS_INATTEIGNABLE == "INATTEIGNABLE"
    assert r.details["faits_manquants"] == ["g"]
    assert r.details["jamais_produits"] == ["g"]


def test_refus_borne_atteinte_nommee_et_chiffree():
    p = _planner(
        Action("a", 1, {}, {"x": True}, "t"),
        Action("b", 1, {"x": True}, {"y": True}, "t"),
        Action("c", 1, {"y": True}, {"g": True}, "t"),
    )
    r = _plan(p, {}, _but(), max_expansions=1)
    assert r == [] and r.refus == gb.REFUS_BORNE_ATTEINTE == "BORNE_ATTEINTE"
    assert r.details["borne_expansions"] == 1
    # sans borne serree, le meme probleme se resout (plus de coupure muette a 6)
    assert _noms(_plan(p, {}, _but())) == ["a", "b", "c"]


def test_plus_de_coupure_muette_a_profondeur_6():
    chaine = [Action(f"s{i:02d}", 1, ({f"f{i - 1}": True} if i else {}), {f"f{i}": True}, "t")
              for i in range(10)]
    r = _plan(_planner(*chaine), {}, _but(f9=True))
    assert r.ok and len(r) == 10


def test_sous_but_planifie_recursivement():
    sous = Goal("preparer", 1, {}, {"pret": True})
    p = _planner(
        Action("monter", 2, {}, {"pret": True}, "t"),
        Action("livrer", 1, {}, {"g": True}, "", sous_but=sous),
    )
    r = _plan(p, {}, _but())
    assert _noms(r) == ["monter", "livrer"]
    assert r.cout == 3
    sp = r.details["sous_plans"]
    assert sp == [{"action": "livrer", "sous_but": "preparer", "plan": ["monter"]}]


def test_sous_but_cycle_refuse():
    but = _but("G")
    p = _planner(Action("boucle", 1, {}, {"g": True}, "", sous_but=but))
    r = _plan(p, {}, but)
    assert r == [] and r.refus == gb.REFUS_INATTEIGNABLE
    assert [s["refus"] for s in r.details["sous_refus"]] == [gb.REFUS_CYCLE_SOUS_BUT]


def test_profondeur_hierarchique_bornee_nommee():
    # 26/11 : une chaine d'actions sans precondition se resout TOUJOURS a plat (le sous-but est deja
    # satisfait quand on l'atteint), donc un plan de bout en bout ne peut pas forcer l'imbrication.
    # La borne se prouve sur le resolveur de sous-but : a la limite -> refus NOMME, juste dessous -> plan.
    feuille = Action("feuille", 1, {}, {"b1": True}, "t")
    niv = Action("niv0", 1, {}, {"b0": True}, "", sous_but=Goal("B1", 1, {}, {"b1": True}))
    p = _planner(feuille, niv)
    ordre = [feuille, niv]
    hors = p._resoudre_sous_but({}, niv, ordre, (), gb.PROFONDEUR_HIERARCHIQUE_MAX, 1000, {})
    assert hors.refus == gb.REFUS_PROFONDEUR_ATTEINTE == "PROFONDEUR_HIERARCHIQUE_ATTEINTE"
    assert hors.details["profondeur_max"] == gb.PROFONDEUR_HIERARCHIQUE_MAX
    dedans = p._resoudre_sous_but({}, niv, ordre, (), gb.PROFONDEUR_HIERARCHIQUE_MAX - 1, 1000, {})
    assert dedans.refus is None and _noms(dedans) == ["feuille"]


@pytest.mark.parametrize("valeur", [gb.UNKNOWN if hasattr(gb, "UNKNOWN") else "UNKNOWN",
                                    None, 1, "True"])
def test_unknown_ne_debloque_rien(valeur):
    p = _planner(Action("ouvre", 1, {"prouve": True}, {"g": True}, "t"))
    r = _plan(p, {"prouve": valeur}, _but())
    assert r == [] and r.refus == gb.REFUS_INATTEIGNABLE
    # et un but n'est jamais tenu pour satisfait par un fait non prouve
    r2 = _plan(_planner(), {"g": valeur}, _but())
    assert r2.refus == gb.REFUS_INATTEIGNABLE


def test_true_prouve_ouvre():
    p = _planner(Action("ouvre", 1, {"prouve": True}, {"g": True}, "t"))
    assert _noms(_plan(p, {"prouve": True}, _but())) == ["ouvre"]

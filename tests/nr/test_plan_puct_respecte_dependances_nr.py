"""NR : le planificateur PUCT des roadmaps n'attribue que ce que les dependances permettent (owner 14/11).

`vagues` calculait deja prerequis (`cite`, `apres:`, liens deduits), cycles, prets et priorite heritee, mais
`plan_puct` attribuait sur TOUS les jouables : un item dont le prerequis est encore ouvert pouvait partir chez un
repondeur avant lui. Regle : seuls les items PRETS (prerequis clos, hors cycle, sans motif d'attente) sont attribues ;
le prior PUCT prend la priorite HERITEE (un prerequis d'un P0 vaut P0) et favorise ce qui debloque le plus d'aval ;
les items retenus sont dits avec leurs motifs (`bloques`).
"""
import os
import sys

import pytest

_TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

keeper = pytest.importorskip("forge_roadmap_keeper", reason="planificateur non importable")


def _it(cle, prio="P2", etat="OUVERT", cite=()):
    return {"cle": cle, "etat": etat, "priorite": prio, "reste": "x", "cite": list(cite)}


def _plan(items, libres=("R1", "R2", "R3", "R4")):
    return keeper.plan_puct(items, list(libres), [], duel=False)


def _attribues(plan):
    return {a["cle"] for a in plan["attributions"]}


def test_item_au_prerequis_ouvert_n_est_pas_attribue():
    plan = _plan([_it("base", "P2"), _it("dessus", "P0", cite=["base"])])
    assert "dessus" not in _attribues(plan)
    assert "base" in _attribues(plan)
    assert any(m.startswith("cause:base") for m in plan["bloques"]["dessus"])


def test_prerequis_clos_libere_l_item():
    plan = _plan([_it("base", etat="CLOS"), _it("dessus", "P0", cite=["base"])])
    assert "dessus" in _attribues(plan)


def test_le_prerequis_d_un_p0_passe_devant_un_p1_isole():
    plan = _plan([_it("isole", "P1"), _it("base", "P2"), _it("dessus", "P0", cite=["base"])], libres=("R1",))
    assert [a["cle"] for a in plan["attributions"]] == ["base"]


def test_un_cycle_n_est_pas_joue_et_se_dit():
    plan = _plan([_it("a", cite=["b"]), _it("b", cite=["a"]), _it("libre")])
    assert _attribues(plan) == {"libre"}
    assert plan["chronologie"]["cycles"]

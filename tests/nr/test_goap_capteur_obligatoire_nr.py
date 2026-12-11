"""NR -- GOAP lot 1 : une DELEGATION sans capteur ne suppose aucun effet (REQUESTED != ACHIEVED, UNKNOWN != NO).

`task assign` accepte = tache demandee, pas faite : sans capteur, rien n'entre dans l'etat et le journal marque UNKNOWN.
Avec capteur, seul le fait mesure entre dans l'etat.
Action SYNCHRONE sans capteur : son capteur est la LECTURE DU RECU du hub, tri-etat (`ok` booleen True et aucune erreur
dans le recu = mesure ; erreur = echec ; recu muet ou illisible = UNKNOWN). Une composite pure n'ajoute aucun fait.
LIMITE : un recu n'est pas une relecture d'artefact ; seul un capteur propre a l'action la fait.
Aucun appel hub, LLM ni reseau.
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

KW = {"intuition": False, "doubt_reflex": False}
BUT = gb.Goal("G", 1, {}, {"g": True})


def _poursuivre(capteur):
    p = gb.GOAPPlanner()
    p.add_action(gb.action_deleguee("agit", 1, {}, {"g": True}, agent="ANTIGRAVITY",
                                    consigne="consigne:x.md@abc", capteur=capteur))
    p.conseiller_fn = lambda phase, capsule: ""
    p._hub_call = lambda a: {"ok": True}
    return p.poursuivre({}, BUT, max_replans=0, **KW)


def test_sans_capteur_l_effet_n_est_pas_acquis_et_le_resultat_est_inconnu():
    b = _poursuivre(None)
    assert "g" not in b["etat"]
    assert b["atteint"] is False
    assert b["journal"][0]["atteint"] is False
    assert b["journal"][0]["mesure"] == gb.UNKNOWN


def test_capteur_qui_mesure_l_effet_l_etat_l_acquiert():
    b = _poursuivre(lambda: {"g": True})
    assert b["etat"]["g"] is True and b["atteint"] is True


def test_capteur_qui_mesure_l_absence_l_etat_ne_l_acquiert_pas():
    b = _poursuivre(lambda: {"g": False})
    assert b["etat"]["g"] is False and b["atteint"] is False


def _synchrone(recu):
    p = gb.GOAPPlanner()
    p.add_action(gb.Action("agit", 1, {}, {"g": True}, "t"))
    p.conseiller_fn = lambda phase, capsule: ""
    p._hub_call = lambda a: recu
    return p.poursuivre({}, BUT, max_replans=0, **KW)


def test_synchrone_recu_ok_l_effet_est_acquis():
    b = _synchrone({"ok": True, "text": "fait", "raw": {"result": {"content": []}}})
    assert b["etat"]["g"] is True and b["atteint"] is True


@pytest.mark.parametrize("recu", [{"ok": "yes"}, {"ok": True, "raw": {}}])
def test_synchrone_recu_illisible_reste_inconnu(recu):
    b = _synchrone(recu)
    assert "g" not in b["etat"] and b["atteint"] is False
    assert b["journal"][0]["mesure"] == gb.UNKNOWN


@pytest.mark.parametrize("recu", [
    {"ok": True, "raw": {"error": {"code": -32000, "message": "refus"}}},
    {"ok": True, "raw": {"result": {"isError": True, "content": []}}},
    {"ok": True, "text": '{"ok": false, "error": "refus"}'},
    {"ok": True, "error": "panne"},
])
def test_synchrone_recu_en_erreur_l_effet_n_est_pas_acquis(recu):
    b = _synchrone(recu)
    assert "g" not in b["etat"] and b["atteint"] is False


def test_composite_pure_n_injecte_pas_ses_effets_declares():
    p = gb.GOAPPlanner()
    bloc = gb.Action("bloc", 1, {}, {"g": True}, "", sous_but=gb.Goal("sb", 1, {}, {"x": True}))
    p.add_action(bloc)
    p.plan_relu = lambda etat, goal, **kw: gb.PlanResult([bloc], cout=1)  # sous-plan absent : rien de mesure
    b = p.poursuivre({}, BUT, max_replans=0, **KW)
    assert "g" not in b["etat"] and b["atteint"] is False

"""NR -- delegation ASYNCHRONE dans la boucle GOAP (owner 27/11) : une tache deleguee (`task assign`) n'est pas
atteinte a l'instant ou elle est demandee (REQUESTED n'est pas ACHIEVED). Capteur {"__en_cours__": True} ->
`poursuivre` rend EN_ATTENTE (action + task_id), sans penalite ni nouveau plan ; reprise par en_attente= : on MESURE
d'abord l'action en attente, jamais de seconde delegation ; {"__echec__": True} -> penalite et nouveau plan."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from nokido_agent.tools import forge_goap_hub_bridge as gb
except ImportError:  # pragma: no cover
    from tools import forge_goap_hub_bridge as gb

KW = {"intuition": False, "doubt_reflex": False}


@pytest.fixture
def monde():
    etat_tache = {"v": {"__en_cours__": True}}
    deleg = gb.action_deleguee("deleguer", 1, {}, {"g": True}, agent="ANTIGRAVITY", consigne="consigne:x.md@abc",
                               capteur=lambda: dict(etat_tache["v"]))
    secours = gb.Action("secours", 5, {}, {"g": True}, "t")  # > 1 (deleguer d'abord), < 1 + PENALITE_ECHEC
    p = gb.GOAPPlanner()
    p.add_action(deleg)
    p.add_action(secours)
    p.conseiller_fn = lambda phase, capsule: ""
    appels = []

    def hub(a):
        appels.append(a.name)
        return {"ok": True, "text": '{"ok": true, "task_id": "t_42"}'}
    p._hub_call = hub
    return p, etat_tache, appels, gb.Goal("G", 1, {}, {"g": True})


def test_delegation_en_cours_rend_en_attente_sans_penalite(monde):
    p, _, appels, but = monde
    b = p.poursuivre({}, but, **KW)
    assert b["atteint"] is False and b["motif"] == "EN_ATTENTE"
    assert b["en_attente"] == {"action": "deleguer", "task_id": "t_42"}
    assert appels == ["deleguer"] and b["replans"] == 0
    assert b["journal"][-1]["en_cours"] is True


def test_reprise_encore_en_cours_ne_redelegue_pas(monde):
    p, _, appels, but = monde
    b = p.poursuivre({}, but, **KW)
    b2 = p.poursuivre(b["etat"], but, en_attente=b["en_attente"], **KW)
    assert b2["motif"] == "EN_ATTENTE" and appels == ["deleguer"]


def test_reprise_effet_mesure_atteint_sans_redeleguer(monde):
    p, etat_tache, appels, but = monde
    b = p.poursuivre({}, but, **KW)
    etat_tache["v"] = {"g": True}
    b2 = p.poursuivre(b["etat"], but, en_attente=b["en_attente"], **KW)
    assert b2["atteint"] is True and appels == ["deleguer"]
    assert b2["journal"][0].get("reprise") is True


def test_reprise_echec_penalise_et_replanifie_vers_le_secours(monde):
    p, etat_tache, appels, but = monde
    b = p.poursuivre({}, but, **KW)
    etat_tache["v"] = {"__echec__": True}
    b2 = p.poursuivre(b["etat"], but, en_attente=b["en_attente"], **KW)
    assert b2["atteint"] is True and appels == ["deleguer", "secours"]

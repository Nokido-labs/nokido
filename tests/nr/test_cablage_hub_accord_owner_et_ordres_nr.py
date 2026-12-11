"""NR — cablage ACTUEL du hub : accord owner (`confirmer_owner`, MRTR depuis ad3608cbd) et ordres bureau.

Remplace (option 1 owner, 09/12) les NR des migrations ponctuelles du 26/09 (71e2e50e1) :
`tests/nr/test_patch_hub_elicitation_nr.py` et `tests/nr/test_patch_hub_ordres_bureau_nr.py`. Ils annulaient le
patch sur les fichiers VIVANTS pour le rejouer, ce qui est impossible depuis ad3608cbd (07/12) : l'ancrage H4
« flux SSE porteur des requetes » a disparu, et le module est cite hors des points du patch. On garde la GARANTIE
(l'appel au hub atteint l'organe, la decision de l'owner est respectee), pas la forme du texte.

Chaque verification a sa PREUVE NEGATIVE : elle echoue sur un cablage rompu (le hub repond sans consulter l'organe)
et sur un cablage absent (l'organe n'est plus la).
"""
from __future__ import annotations

import asyncio
import importlib
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from forge_mcp_registry import ToolRegistry  # noqa: E402

pytestmark = pytest.mark.timeout(30)

# Les modules tels que le REGISTRE les importe (memes objets que ceux qu'il consulte a l'appel).
ELI = "nokido_agent.app.forge_mcp_elicitation"
OB = "nokido_agent.app.forge_ordres_bureau"
KB = "nokido_agent.app.forge_kaggle_bridge"


def _hub(reg):
    def appeler(args, agent="agt_test"):
        return json.loads(asyncio.run(reg.dispatch("hub", args, agent=agent, ring=1)))
    return appeler


@pytest.fixture
def espions(monkeypatch):
    e = {"accord": [], "etat": "ACCEPTE", "ecritures": [], "ordres": []}

    async def _confirmer(message, detail=""):
        e["accord"].append((message, detail))
        return {"etat": e["etat"], "raison": "espion"}

    def _ecrire(self, outil, champs=None, confirme=False, **_k):
        e["ecritures"].append((outil, confirme))
        return {"ok": True, "ecrit": outil}

    async def _demander(demandeur, ordre, raison="", cible="", texte="", pointeur="", confirmer=None,
                        demandeur_prouve=False):
        e["ordres"].append(("demander", demandeur, ordre, cible, texte, pointeur))
        return {"ok": True, "depose": ordre}

    async def _redemarrer(demandeur, raison="", confirmer=None, demandeur_prouve=False, action="restart"):
        e["ordres"].append(("redemarrer", demandeur, raison))
        return {"ok": True, "espion": "redemarrer"}

    def _prendre(agent):
        e["ordres"].append(("prendre", agent))
        return {"ok": True, "ordres": ["o1"]}

    monkeypatch.setattr(importlib.import_module(ELI), "confirmer_owner", _confirmer)
    monkeypatch.setattr(importlib.import_module(KB).KaggleBridge, "appel_ecriture", _ecrire)
    ob = importlib.import_module(OB)
    monkeypatch.setattr(ob, "demander_ordre", _demander)
    monkeypatch.setattr(ob, "redemarrer_stack", _redemarrer)
    monkeypatch.setattr(ob, "prendre", _prendre)
    return e


def verifier_accord_owner(hub, e):
    """`hub confirmer_owner` transmet message et detail a l'organe et rend SON verdict ; une ecriture qui exige
    l'accord (Kaggle) ne part que sur ACCEPTE, jamais sur REFUSE."""
    e["etat"] = "ACCEPTE"
    r = hub({"action": "confirmer_owner", "message": "m-123", "detail": "d-456"})
    assert e["accord"] == [("m-123", "d-456")], "le hub n'a pas consulte confirmer_owner"
    assert r.get("etat") == "ACCEPTE" and r.get("raison") == "espion", "le hub ne rend pas le verdict de l'organe"

    e["accord"].clear()
    e["etat"] = "REFUSE"
    r = hub({"action": "kaggle_mcp", "outil": "create_dataset_nr", "champs": {"x": 1}})
    assert len(e["accord"]) == 1 and "create_dataset_nr" in e["accord"][0][0], "ecriture sans question a l'owner"
    assert e["ecritures"] == [], "ecriture partie sur REFUSE"
    assert r.get("ok") is False and r.get("etat") == "REFUSE", r

    e["accord"].clear()
    e["etat"] = "ACCEPTE"
    r = hub({"action": "kaggle_mcp", "outil": "create_dataset_nr", "champs": {"x": 1}})
    assert e["ecritures"] == [("create_dataset_nr", True)], "ACCEPTE n'a pas declenche l'ecriture confirmee"
    assert r.get("ok") is True, r


def verifier_ordres_bureau(hub, e):
    """Chaque action d'ordre atteint SA fonction du bureau, avec ses arguments, et le hub rend son resultat."""
    r = hub({"action": "demander_ordre", "ordre": "commande-faite", "cible": "cmd-1", "texte": "sortie",
             "pointeur": "p"}, agent="agt_x")
    assert ("demander", "agt_x", "commande-faite", "cmd-1", "sortie", "p") in e["ordres"], e["ordres"]
    assert r.get("depose") == "commande-faite", r
    r = hub({"action": "redemarrer_stack", "message": "raison-1"}, agent="agt_x")
    assert ("redemarrer", "agt_x", "raison-1") in e["ordres"] and r.get("espion") == "redemarrer", r
    r = hub({"action": "ordre_bureau"}, agent="agt_x")
    assert ("prendre", "agt_x") in e["ordres"] and r.get("ordres") == ["o1"], r


def test_accord_owner_passe_par_l_organe_et_la_decision_est_respectee(espions):
    verifier_accord_owner(_hub(ToolRegistry(root_dir=RACINE)), espions)


def test_ordres_bureau_atteignent_le_bureau_et_rendent_son_resultat(espions):
    verifier_ordres_bureau(_hub(ToolRegistry(root_dir=RACINE)), espions)


class _RegistreRompu:
    """Cablage ROMPU : le hub repond la bonne forme SANS consulter l'organe (le faux vert type)."""

    async def dispatch(self, outil, args, agent="", ring=1):
        return json.dumps({"ok": True, "etat": "ACCEPTE", "raison": "espion", "depose": args.get("ordre"),
                           "espion": "redemarrer", "ordres": ["o1"]})


def test_preuve_negative_cablage_rompu(espions):
    hub = _hub(_RegistreRompu())
    with pytest.raises(AssertionError):
        verifier_accord_owner(hub, espions)
    with pytest.raises(AssertionError):
        verifier_ordres_bureau(hub, espions)


def test_preuve_negative_organe_absent(espions, monkeypatch):
    monkeypatch.delattr(importlib.import_module(ELI), "confirmer_owner")
    ob = importlib.import_module(OB)
    for nom in ("demander_ordre", "redemarrer_stack", "prendre"):
        monkeypatch.delattr(ob, nom)
    hub = _hub(ToolRegistry(root_dir=RACINE))
    with pytest.raises(Exception):  # noqa: B017 — AssertionError (erreur rendue) ou ImportError (propagee) : les deux disent « absent »
        verifier_accord_owner(hub, espions)
    with pytest.raises(Exception):  # noqa: B017
        verifier_ordres_bureau(hub, espions)

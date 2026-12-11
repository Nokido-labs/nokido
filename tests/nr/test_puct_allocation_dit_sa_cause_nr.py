"""NR PUCT-ERR : l'allocation PUCT doit DIRE la cause de son echec (jamais un JSONDecodeError muet).

Mesure : 7 cycles, 0 tache, `{"error": "JSONDecodeError: Expecting value..."}` -- `HubClient.tool()` rend None
et la cause (timeout, 401, 5xx, transport) etait avalee deux fois. HubClient SIMULE : jamais le vrai hub.
"""
import sys
import types
import urllib.error
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "app"))

from tools import forge_roadmap_keeper as K  # noqa: E402

ITEM = {"cle": "item_x", "reste": "lire"}


def _simule(monkeypatch, retour, derniere_erreur=""):
    class FauxHub:
        def __init__(self, *a, **k):
            self.derniere_erreur = derniere_erreur

        def tool(self, name, args):
            return retour

    for nom in ("nokido_agent", "nokido_agent.app"):
        monkeypatch.setitem(sys.modules, nom, types.ModuleType(nom))
    mod = types.ModuleType("nokido_agent.app.forge_hub_client")
    mod.HubClient = FauxHub
    monkeypatch.setitem(sys.modules, "nokido_agent.app.forge_hub_client", mod)
    sys.modules["nokido_agent"].app = sys.modules["nokido_agent.app"]
    sys.modules["nokido_agent.app"].forge_hub_client = mod


def test_a_none_dit_hub_sans_reponse_et_la_cause_transport(monkeypatch):
    _simule(monkeypatch, None, "HTTP 401 : identite/jeton refuses")
    err = K._creer_tache_hub(ITEM, "AGENT")["error"]
    assert "HUB_SANS_REPONSE" in err and "HTTP 401" in err
    assert "JSONDecodeError" not in err


def test_a_none_sans_cause_lisible_reste_nomme(monkeypatch):
    _simule(monkeypatch, None, "")
    err = K._creer_tache_hub(ITEM, "AGENT")["error"]
    assert "HUB_SANS_REPONSE" in err and "JSONDecodeError" not in err


def test_b_erreur_hub_dit_hub_erreur_avec_extrait(monkeypatch):
    _simule(monkeypatch, "[Hub] Erreur: {'code': -32000, 'message': 'refuse'}")
    err = K._creer_tache_hub(ITEM, "AGENT")["error"]
    assert "HUB_ERREUR" in err and "refuse" in err and "JSONDecodeError" not in err


def test_c_texte_non_json_dit_reponse_non_json_extrait_borne(monkeypatch):
    _simule(monkeypatch, "Z" * 500)
    err = K._creer_tache_hub(ITEM, "AGENT")["error"]
    assert "REPONSE_NON_JSON" in err and "JSONDecodeError" not in err
    assert err.count("Z") <= 120


def test_d_json_sans_task_id_comportement_conserve(monkeypatch):
    _simule(monkeypatch, '{"ok": false}')
    assert K._creer_tache_hub(ITEM, "AGENT")["error"].startswith("pas de task_id")


def test_d_json_avec_task_id(monkeypatch):
    _simule(monkeypatch, '{"task_id": "t1"}')
    assert K._creer_tache_hub(ITEM, "AGENT") == {"task_id": "t1"}


def test_hubclient_expose_derniere_erreur_sans_changer_tool(monkeypatch):
    import forge_hub_client as hc

    cl = hc.HubClient.__new__(hc.HubClient)
    cl.agent, cl.base_url, cl.timeout, cl.token_src = "X", "http://127.0.0.1:1", 1.0, "t"
    cl._derniere_panne = ""
    cl._echange_job = False
    monkeypatch.setattr(cl, "_jeton_courant", lambda: ("", "FORGE_MCP_TOKEN"), raising=False)
    monkeypatch.setattr(cl, "_dire_provenance", lambda s: None, raising=False)

    def boum(*a, **k):
        raise urllib.error.HTTPError("u", 401, "no", {}, None)

    monkeypatch.setattr(hc.urllib.request, "urlopen", boum)
    assert cl.tool("task", {}) is None
    assert "HTTP 401" in cl.derniere_erreur
    # une panne REPETEE (dedupliquee dans le journal) garde sa cause lisible
    assert cl.tool("task", {}) is None
    assert "HTTP 401" in cl.derniere_erreur

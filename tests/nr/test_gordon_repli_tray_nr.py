"""NR 07/12 (owner « Oui, repli tray + restart-hub ») : Gordon n'acceptait QUE l'elicitation ; depuis que le client
Claude Code est hors liste blanche MRTR (il affiche la fenetre mais ne renvoie pas la reponse), toute consultation
etait REFUSEE -- Gordon injoignable. Repli = decision `gordon-consulter` au tray (patron moltbook-publier) :
question exacte scellee au depot, seul le Oui de l'owner lance Gordon (lecture seule, session owner)."""
import inspect

from nokido_agent.app import forge_ordres_bureau as OB
from nokido_agent.app.forge_mcp_registry import ToolRegistry

Q = "Le conteneur searxng ne repond pas : etat et cause probable ?"


def test_decision_declaree_et_deposable():
    assert "gordon-consulter" in OB.DECISIONS
    o = OB.deposer_gordon_consulter(Q, 150, "CLAUDE")
    assert o["action"] == "gordon-consulter" and o["a_valider"] is True
    assert o["parametres"]["question"] == Q


def test_oui_lance_gordon_avec_la_question_scellee(monkeypatch):
    vus = []
    monkeypatch.setattr(OB, "_consulter_gordon_owner", lambda q, t: vus.append((q, t)) or {"verdict": "OK"})
    o = OB.deposer_gordon_consulter(Q, 150, "CLAUDE")
    r = OB.decideur_gordon_consulter(o["cible"], True, parametres=o["parametres"], ordre_id=o["id"])
    assert vus == [(Q, 150.0)] and r["ok"] is True, (vus, r)


def test_non_ne_lance_rien(monkeypatch):
    monkeypatch.setattr(OB, "_consulter_gordon_owner", lambda q, t: (_ for _ in ()).throw(AssertionError("lance")))
    o = OB.deposer_gordon_consulter(Q, 150, "CLAUDE")
    r = OB.decideur_gordon_consulter(o["cible"], False, parametres=o["parametres"], ordre_id=o["id"])
    assert isinstance(r, str) and "REFUS" in r


def test_parametres_alteres_refuses(monkeypatch):
    monkeypatch.setattr(OB, "_consulter_gordon_owner", lambda q, t: (_ for _ in ()).throw(AssertionError("lance")))
    o = OB.deposer_gordon_consulter(Q, 150, "CLAUDE")
    p = dict(o["parametres"], question="docker rm -f searxng-laforge")
    r = OB.decideur_gordon_consulter(o["cible"], True, parametres=p, ordre_id=o["id"])
    assert r["ok"] is False and "alteres" in r["error"], r


def test_le_hub_depose_au_tray_si_elicitation_indisponible():
    src = inspect.getsource(ToolRegistry._handle_gordon)
    assert "deposer_gordon_consulter" in src and "EN_ATTENTE_TRAY" in src

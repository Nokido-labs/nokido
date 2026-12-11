"""NR decision owner 07/12 « Liste blanche + tray en repli » (decision_mcp2026_mrtr_ressource_moltbook_heartbeat).
MCP 2026-07-28 : l'elicitation passe par MRTR (resultType input_required + requestState ; le client relance le meme
tools/call avec inputResponses). Mesure 07/12 (sandbox/logs/mcp_clients.jsonl) : claude-code, agy, opencode, copilot
parlent 2026-07-28 sans session et declarent l'elicitation, que le hub ne servait pas (INDISPONIBLE -> tray).
Contrat : MRTR accepte SEULEMENT pour un agent de la liste blanche owner ; tout autre client -> INDISPONIBLE (tray) ;
requestState = entree hostile : HMAC, lie a l'agent, a l'outil, aux arguments, a l'action, expire (5 min), usage
unique ; inputResponses/requestState dans `arguments` (que le MODELE controle) = jamais une confirmation."""
from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path

import pytest

from nokido_agent.app import forge_mcp_elicitation as eli

RACINE = Path(__file__).resolve().parents[2]
OWNER = "OAUTH_owner_interactif"
PARAMS = {"name": "run", "arguments": {"action": "moltbook", "operation": "publier", "brouillon": "mb_1", "sha": "a"}}


@pytest.fixture(autouse=True)
def _liste(monkeypatch, tmp_path):
    monkeypatch.setattr(eli, "liste_blanche_mrtr", lambda: {OWNER.upper()})
    if hasattr(eli, "JOURNAL_MRTR"):  # 07/12 : les tests ecrivaient dans le VRAI journal (essai reel pollue)
        monkeypatch.setattr(eli, "JOURNAL_MRTR", tmp_path / "mrtr_test.jsonl")
    eli._NONCES_MRTR.clear()
    if hasattr(eli, "_DEMANDES_MRTR"):
        eli._DEMANDES_MRTR.clear()
    yield


def _passer(agent, params, est26=True, action="publier sur Moltbook", detail="texte exact"):
    """Un tools/call : ouvre le contexte comme le hub, appelle confirmer_owner, rend (etat, input_required)."""
    ctx = eli.ouvrir_mrtr(agent, params.get("name"), params, est26)
    try:
        r = asyncio.run(eli.confirmer_owner(action, detail))
    finally:
        eli.fermer_mrtr(ctx)
    return r, eli.resultat_mrtr(ctx)


def _relance(ir, reponse, **surcharge):
    p = json.loads(json.dumps(PARAMS))
    p.update({"inputResponses": {"confirmer_owner": reponse}, "requestState": ir["requestState"]})
    p.update(surcharge)
    return p


ACCEPT = {"action": "accept", "content": {"confirmer": True}}


def test_hors_liste_blanche_indisponible_donc_tray():
    r, ir = _passer("OPENCODE_GLM", PARAMS)
    assert r["etat"] == eli.INDISPONIBLE and "liste blanche" in r["raison"] and ir is None


def test_client_2025_pas_de_mrtr():
    assert eli.ouvrir_mrtr(OWNER, "run", PARAMS, False) is None


def test_premier_passage_demande_l_accord_par_mrtr():
    r, ir = _passer(OWNER, PARAMS)
    assert r["etat"] == eli.ENTREE_REQUISE
    assert ir["resultType"] == "input_required" and isinstance(ir["requestState"], str)
    req = ir["inputRequests"]["confirmer_owner"]
    assert req["method"] == "elicitation/create" and req["params"]["mode"] == "form"
    assert "texte exact" in req["params"]["message"] and req["params"]["requestedSchema"] == eli.SCHEMA_CONFIRMATION


def test_relance_acceptee_une_seule_fois():
    _, ir = _passer(OWNER, PARAMS)
    p = _relance(ir, ACCEPT)
    r, ir2 = _passer(OWNER, p)
    assert r["etat"] == eli.ACCEPTE and ir2 is None
    r_bis, _ = _passer(OWNER, p)
    assert r_bis["etat"] == eli.REFUSE and "deja" in r_bis["raison"], "requestState a usage unique"


@pytest.mark.parametrize("cas", ["autre_agent", "autres_arguments", "autre_action", "altere", "expire"])
def test_requeststate_lie_et_protege(cas, monkeypatch):
    _, ir = _passer(OWNER, PARAMS)
    p = _relance(ir, ACCEPT)
    agent, action = OWNER, "publier sur Moltbook"
    if cas == "autre_agent":
        monkeypatch.setattr(eli, "liste_blanche_mrtr", lambda: {OWNER.upper(), "OAUTH_AUTRE"})
        agent = "OAUTH_AUTRE"
    elif cas == "autres_arguments":
        p["arguments"]["sha"] = "b"
    elif cas == "autre_action":
        action = "restart-hub"
    elif cas == "altere":
        corps, sig = p["requestState"].split(".")
        d = json.loads(base64.urlsafe_b64decode(corps + "=="))
        d["exp"] += 3600
        p["requestState"] = base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=") + "." + sig
    elif cas == "expire":
        monkeypatch.setattr(eli.time, "time", lambda: 10 ** 12)
    r, _ = _passer(agent, p, action=action)
    assert r["etat"] == eli.REFUSE, (cas, r)


def test_decline_refuse_et_case_non_cochee_refuse():
    _, ir = _passer(OWNER, PARAMS)
    r, _ = _passer(OWNER, _relance(ir, {"action": "decline"}))
    assert r["etat"] == eli.REFUSE
    _, ir = _passer(OWNER, PARAMS)
    r, _ = _passer(OWNER, _relance(ir, {"action": "accept", "content": {"confirmer": False}}))
    assert r["etat"] == eli.REFUSE


def test_reponse_glissee_dans_arguments_jamais_une_confirmation():
    _, ir = _passer(OWNER, PARAMS)
    p = json.loads(json.dumps(PARAMS))
    p["arguments"].update({"inputResponses": {"confirmer_owner": ACCEPT}, "requestState": ir["requestState"]})
    r, ir2 = _passer(OWNER, p)
    assert r["etat"] == eli.INDISPONIBLE and ir2 is None


def test_relance_sans_reponse_lisible_une_seule_fenetre():
    """Essai reel 07/12 : l'owner a vu la fenetre 10 fois (le hub ne lisait pas la reponse et redemandait). Une
    relance du MEME appel sans reponse lisible, dans la minute, ne redemande plus : INDISPONIBLE (tray)."""
    eli._DEMANDES_MRTR.clear()
    r1, ir1 = _passer(OWNER, PARAMS)
    assert r1["etat"] == eli.ENTREE_REQUISE and ir1
    r2, ir2 = _passer(OWNER, PARAMS)
    assert r2["etat"] == eli.INDISPONIBLE and ir2 is None and "relance" in r2["raison"]


def test_journal_mrtr_noms_de_cles_seuls(tmp_path, monkeypatch):
    """Essai reel 07/12 : Claude Code a relance 10 fois (maxRounds) sans que le hub voie inputResponses : le journal
    dit OU le client place ses champs (noms de cles params/_meta), jamais une valeur."""
    monkeypatch.setattr(eli, "JOURNAL_MRTR", tmp_path / "mrtr.jsonl")
    p = dict(PARAMS, requestState="SECRET_ETAT", _meta={"io.modelcontextprotocol/inputResponses": {"x": "VALEUR"}})
    eli.fermer_mrtr(eli.ouvrir_mrtr(OWNER, "run", p, True))
    texte = (tmp_path / "mrtr.jsonl").read_text(encoding="utf-8")
    d = json.loads(texte.splitlines()[-1])
    assert "requestState" in d["cles_params"] and "io.modelcontextprotocol/inputResponses" in d["cles_meta"]
    assert d["etat"] is True and d["reponses"] is False
    assert "SECRET_ETAT" not in texte and "VALEUR" not in texte


def test_liste_blanche_livree_vide_tant_que_le_client_ne_transmet_pas():
    """Mesure 07/12 : Claude Code 2.1.337 relance sans inputResponses ; liste livree vide = tray seul."""
    d = json.loads((RACINE / "config" / "mrtr_liste_blanche.json").read_text(encoding="utf-8"))
    assert d["agents"] == [] or d.get("_reprise_prouvee"), "remplir seulement apres un essai reel ACCEPTE"


def test_cablage_hub_et_registre():
    hub = (RACINE / "tools" / "nokido_hub.py").read_text(encoding="utf-8")
    assert hub.count("ouvrir_mrtr(") >= 2 and hub.count("resultat_mrtr(") >= 2, "les deux chemins (SSE et direct)"
    reg = (RACINE / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8")
    assert "_eli.ENTREE_REQUISE" in reg, "publier ne doit pas deposer au tray quand MRTR demande l'accord"

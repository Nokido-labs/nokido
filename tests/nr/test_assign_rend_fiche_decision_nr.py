"""NR DLG-013 (16/12) : la reponse de task assign porte la fiche de decision. Point d'entree reel : handle_task_assign."""
from __future__ import annotations

from tests.nr import test_couture_essai_rsi_dispatcher_nr as C
from app import forge_mcp_registry as R
from app import forge_mcp_ressources as RES


def _tire(desc, args):
    return None, None, "essai non applicable"


def test_assignation_rend_la_fiche(tmp_path, monkeypatch):
    reg, db, appels = C._reg(tmp_path, monkeypatch, _tire)
    monkeypatch.setattr(R, "_previol_destination", lambda a: {"etat": "DISPONIBLE", "motif": "ok"})
    monkeypatch.setattr(RES, "_previol_de", lambda a: {"etat": "DISPONIBLE", "motif": "ok"})
    try:  # 17/12 : le registre importe d'abord nokido_agent.app.* -- autre objet module, a patcher aussi
        from nokido_agent.app import forge_mcp_ressources as RES2
        monkeypatch.setattr(RES2, "_previol_de", lambda a: {"etat": "DISPONIBLE", "motif": "ok"})
    except ImportError:
        pass
    r = C._assign(reg, {"agent": "ANTIGRAVITY", "task": "x", "mode": "OWNER_DIRECTED"})
    f = r["fiche_decision"]
    assert f["mode"] == "OWNER_DIRECTED" and f["agent_demande"] == "ANTIGRAVITY"
    assert f["essai_rsi"]["applicable"] is False
    assert f["candidats"][0]["etat"] == "DISPONIBLE" and f["candidats"][0]["provenance"]

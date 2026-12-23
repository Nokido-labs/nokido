"""NR -- ACP WebSocket : l'identite vient du CREDENTIAL, jamais de l'en-tete X-Agent-Name (analyse owner 16/12, P1).

Constat verifie (tools/forge_acp_server.py::_acp_admission) : FORGE_ACP_TOKEN est un secret PARTAGE ; une fois le
jeton valide, le nom d'agent etait pris dans `X-Agent-Name` -> tout detenteur du jeton se declarait sous n'importe
quel nom (usurpation). Desormais : identite = celle que le credential prouve (detenteur du jeton ACP) ; le nom
declare n'est que JOURNALISE, marque DECLARE, jamais retenu comme identite.
"""
from __future__ import annotations

import importlib
import pathlib
import sys

RACINE = pathlib.Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))
acp = importlib.import_module("forge_acp_server")


class _Req:
    def __init__(self, headers):
        self.headers = headers


def _admis(monkeypatch, **headers):
    monkeypatch.setattr(acp, "_acp_secret_attendu", lambda: ("jeton-de-test", "coffre:FORGE_ACP_TOKEN"))
    return acp._acp_admission(_Req(headers))


def test_nom_declare_n_est_pas_l_identite(monkeypatch):
    ok, agent, motif = _admis(monkeypatch, Authorization="Bearer jeton-de-test", **{"X-Agent-Name": "CLAUDE"})
    assert ok is True
    assert agent != "CLAUDE" and "CLAUDE" not in agent, agent
    assert agent == acp.IDENTITE_JETON_ACP_PARTAGE
    assert "DECLARE" in motif and "CLAUDE" in motif, motif  # le nom declare reste trace, comme declaration


def test_sans_en_tete_meme_identite(monkeypatch):
    ok, agent, _ = _admis(monkeypatch, Authorization="Bearer jeton-de-test")
    assert ok is True and agent == acp.IDENTITE_JETON_ACP_PARTAGE


def test_jeton_invalide_toujours_refuse(monkeypatch):
    ok, agent, _ = _admis(monkeypatch, Authorization="Bearer faux", **{"X-Agent-Name": "OWNER"})
    assert ok is False and agent is None

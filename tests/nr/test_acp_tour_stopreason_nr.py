"""NR -- ACP session/prompt : stopReason apres annulation, delai et panne (inventaire ACP 16/12, d2d76d610).

Spec ACP v1 : apres `session/cancel`, l'agent DOIT repondre stopReason `cancelled`, meme si son cerveau rend un
resultat ensuite. Le delai depasse se dit `max_turn_requests` (il etait ecrase en `cancelled` car le delai pose le
meme drapeau). Une panne interne n'est pas un refus du modele : erreur JSON-RPC -32603, pas `refusal`.
"""
from __future__ import annotations

import importlib
import pathlib
import sys
import threading
import time

RACINE = pathlib.Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))
acp = importlib.import_module("forge_acp_server")


class _Cerveau:
    def __init__(self, fn):
        self.fn = fn

    def respond(self, ctx):
        return self.fn(ctx)


def _serveur(fn):
    srv = object.__new__(acp.ACPServer)
    srv._sessions, srv._sid_seq, srv._turns, sorties = {}, 0, [], []
    srv.brain = _Cerveau(fn)
    srv._reply = lambda rid, result=None, error=None: sorties.append({"id": rid, "result": result, "error": error})
    srv._log = lambda *a, **k: None
    srv._sessions["s1"] = acp._Session("s1", "")
    return srv, sorties


def _tour(srv, attente=5.0):
    srv._start_turn(1, {"sessionId": "s1", "prompt": [{"type": "text", "text": "x"}]})
    srv._turns[-1].join(attente)


def test_annulation_rend_cancelled_meme_si_le_cerveau_repond():
    vu = threading.Event()

    def cerveau(ctx):
        vu.set()
        time.sleep(0.3)
        return acp.STOP_END_TURN

    srv, out = _serveur(cerveau)
    srv._start_turn(1, {"sessionId": "s1", "prompt": [{"type": "text", "text": "x"}]})
    assert vu.wait(2)
    srv._sessions["s1"].cancel.set()  # session/cancel du client
    srv._turns[-1].join(5)
    assert out[-1]["result"] == {"stopReason": acp.STOP_CANCELLED}, out


def test_delai_depasse_rend_max_turn_requests(monkeypatch):
    monkeypatch.setattr(acp, "TURN_TIMEOUT_S", 0.2)
    srv, out = _serveur(lambda ctx: time.sleep(1.5) or acp.STOP_END_TURN)
    _tour(srv)
    assert out[-1]["result"] == {"stopReason": acp.STOP_MAX_TURN_REQUESTS}, out


def test_panne_interne_est_une_erreur_pas_un_refus():
    def cerveau(ctx):
        raise RuntimeError("panne")

    srv, out = _serveur(cerveau)
    _tour(srv)
    assert out[-1]["error"] and out[-1]["error"]["code"] == -32603, out


def test_tour_normal_end_turn():
    srv, out = _serveur(lambda ctx: acp.STOP_END_TURN)
    _tour(srv)
    assert out[-1]["result"] == {"stopReason": acp.STOP_END_TURN}, out

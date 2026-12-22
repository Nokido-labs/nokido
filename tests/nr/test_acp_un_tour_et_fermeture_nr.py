"""NR -- ACP : un seul tour actif par session ; la fermeture du transport annule et ATTEND les tours (P1 owner 16/12).

Constats verifies (tools/forge_acp_server.py) :
- `_start_turn` faisait `s.cancel.clear()` puis lancait un 2e tour CONCURRENT : un 2e `session/prompt` effacait
  l'annulation du 1er et deux cerveaux ecrivaient dans la meme session ;
- `serve_ws` ne faisait, en `finally`, que journaliser FERMETURE : les threads de tour continuaient apres la
  deconnexion, sans personne pour lire leurs ecritures.
"""
from __future__ import annotations

import importlib
import json
import pathlib
import sys
import threading
import time

RACINE = pathlib.Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))
acp = importlib.import_module("forge_acp_server")


class _CerveauLent:
    """Tourne jusqu'a annulation (ou 5 s), comme un vrai cerveau qui consulte ctx.cancelled()."""

    def __init__(self):
        self.entrees = 0

    def respond(self, ctx):
        self.entrees += 1
        fin = time.time() + 5
        while time.time() < fin and not ctx.cancelled():
            time.sleep(0.02)
        return None


def _serveur():
    lignes = []
    srv = acp.ACPServer(brain=_CerveauLent(), writer=lignes.append)
    srv._sessions["s1"] = acp._Session("s1", ".")
    return srv, lignes


def _reponses(lignes):
    return {o.get("id"): o for o in (json.loads(x) for x in lignes) if "id" in o and "method" not in o}


def test_deuxieme_prompt_pendant_un_tour_est_refuse():
    srv, lignes = _serveur()
    srv._start_turn(1, {"sessionId": "s1", "prompt": [{"type": "text", "text": "a"}]})
    time.sleep(0.2)
    srv._sessions["s1"].cancel.set()  # simule session/cancel sur le 1er tour
    srv._start_turn(2, {"sessionId": "s1", "prompt": [{"type": "text", "text": "b"}]})
    time.sleep(0.5)
    rep = _reponses(lignes)
    assert 2 in rep and "error" in rep[2], rep          # 2e prompt refuse
    assert srv.brain.entrees == 1                       # un seul cerveau a tourne
    assert rep.get(1, {}).get("result", {}).get("stopReason") == acp.STOP_CANCELLED, rep  # annulation non effacee


def test_nouveau_tour_permis_apres_la_fin_du_precedent():
    srv, lignes = _serveur()
    srv._start_turn(1, {"sessionId": "s1", "prompt": []})
    srv._sessions["s1"].cancel.set()
    time.sleep(0.4)
    srv._start_turn(2, {"sessionId": "s1", "prompt": []})
    srv._sessions["s1"].cancel.set()
    time.sleep(0.4)
    rep = _reponses(lignes)
    assert "result" in rep.get(2, {}), rep


def test_fermer_annule_et_attend_les_tours():
    srv, _ = _serveur()
    srv._start_turn(1, {"sessionId": "s1", "prompt": []})
    time.sleep(0.2)
    debut = time.time()
    restants = srv.fermer(timeout_s=3.0)
    assert restants == 0
    assert time.time() - debut < 2.0
    assert not any(t.is_alive() for t in srv._turns)
    assert srv._sessions["s1"].cancel.is_set()


def test_serve_ws_ferme_le_serveur_en_finally(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from aiohttp import web, WSMsgType

    capture = {}
    monkeypatch.setattr(web, "run_app", lambda app, **_kw: capture.setdefault("app", app))
    monkeypatch.setattr(acp, "_acp_admission", lambda _req: (True, "TEST_AGENT", "ok"))
    monkeypatch.setattr(acp, "_acp_journal", lambda *_a, **_kw: None)
    monkeypatch.setattr(acp, "_select_brain", lambda _argv: _CerveauLent())

    fermes = []
    lignes_lues = []

    class _SpyServer:
        def __init__(self, brain, writer):
            self.brain = brain
            self.writer = writer

        def handle_line(self, ln):
            lignes_lues.append(ln)
            if ln == "BOOM":
                raise RuntimeError("erreur simulee")

        def fermer(self, timeout_s=5.0):
            fermes.append(timeout_s)
            return 0

    monkeypatch.setattr(acp, "ACPServer", _SpyServer)

    messages_courants = []

    class _FakeWS:
        def __init__(self, **_kw):
            pass

        async def prepare(self, _req):
            return self

        async def send_str(self, _s):
            return None

        async def __aiter__(self):
            for m in list(messages_courants):
                yield m

    monkeypatch.setattr(web, "WebSocketResponse", _FakeWS)
    acp.serve_ws(host="127.0.0.1", port=0)

    handler = next(r.handler for r in capture["app"].router.routes() if r.resource.canonical == "/acp")

    # 1) Deconnexion normale apres un message -> srv.fermer(5.0) appele en finally
    messages_courants[:] = [SimpleNamespace(type=WSMsgType.TEXT, data='{"id":1}')]
    asyncio.run(handler(SimpleNamespace(remote="127.0.0.1")))
    assert lignes_lues == ['{"id":1}']
    assert fermes == [5.0], "serve_ws doit appeler srv.fermer(5.0) a la deconnexion"

    # 2) Exception dans la boucle -> srv.fermer(5.0) tout de meme appele en finally
    fermes.clear()
    messages_courants[:] = [SimpleNamespace(type=WSMsgType.TEXT, data="BOOM")]
    try:
        asyncio.run(handler(SimpleNamespace(remote="127.0.0.1")))
    except RuntimeError:
        pass
    assert fermes == [5.0], "serve_ws doit fermer les tours meme sur exception"

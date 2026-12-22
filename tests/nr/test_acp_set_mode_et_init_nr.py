"""NR -- ACP : set_mode sans mode annonce et initialize a version illisible (inventaire ACP 16/12, d2d76d610).

- `session/set_mode` repondait `{}` (succes sans effet) alors qu'`initialize` n'annonce AUCUN mode : meme faute que
  l'ancien `authenticate` (DECLARED pris pour VERIFIED). Attendu : erreur -32601, comme `session/load`.
- `initialize` faisait `int(client_pv)` sans garde : une version non entiere levait une exception au lieu d'une
  erreur JSON-RPC -32602 (Invalid params).
"""
from __future__ import annotations

import importlib
import pathlib
import sys

RACINE = pathlib.Path(__file__).resolve().parents[2]
if str(RACINE / "tools") not in sys.path:
    sys.path.insert(0, str(RACINE / "tools"))
acp = importlib.import_module("forge_acp_server")


def _serveur():
    srv = object.__new__(acp.ACPServer)
    srv._sessions, srv._sid_seq, sorties = {}, 0, []
    srv._reply = lambda rid, result=None, error=None: sorties.append({"id": rid, "result": result, "error": error})
    return srv, sorties


def test_set_mode_sans_mode_annonce_refuse():
    srv, out = _serveur()
    srv._handle_request({"jsonrpc": "2.0", "id": 7, "method": "session/set_mode",
                         "params": {"sessionId": "x", "modeId": "code"}})
    assert out and out[-1]["error"] and out[-1]["error"]["code"] == -32601, out


def test_initialize_aucun_mode_annonce():
    """Premisse : le jour ou des modes seront annonces, set_mode devra les appliquer, pas revenir a {}."""
    srv, out = _serveur()
    srv._handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}})
    assert out[-1]["error"] is None and "modes" not in (out[-1]["result"] or {})


def test_initialize_version_illisible_erreur_32602():
    srv, out = _serveur()
    srv._handle_request({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "v1"}})
    assert out and out[-1]["error"] and out[-1]["error"]["code"] == -32602, out

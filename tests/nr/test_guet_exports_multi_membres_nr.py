# -*- coding: utf-8 -*-
"""NR — guet : tous les membres ChatGPT d'un zip (un JSON par conversation) + pas d'INDEXE sans conversation.

Zips construits dans tmp_path ; indexeur reel du lecteur (lecture seule du zip extrait), insertion INJECTEE :
aucune base reelle n'est touchee.
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import forge_conv_exports as fx  # noqa: E402
import forge_guet_exports as gx  # noqa: E402


def _conv(cid: str) -> dict:
    return {"id": cid, "current_node": "b", "mapping": {
        "a": {"parent": None, "message": {"author": {"role": "user"}, "content": {"content_type": "text", "parts": ["salut " * 20 + cid]}}},
        "b": {"parent": "a", "message": {"author": {"role": "assistant"}, "content": {"content_type": "text", "parts": ["bonjour " * 20 + cid]}}}}}


def _zip(tmp_path, membres: dict) -> Path:
    p = tmp_path / "x.zip"
    with zipfile.ZipFile(p, "w") as z:
        for m, c in membres.items():
            z.writestr(m, c if isinstance(c, str) else json.dumps(c))
    return p


def _traiter(tmp_path, membres):
    z = _zip(tmp_path, membres)
    return gx.traiter(z, tmp_path / "sortie", {}, fx.indexer_export, lambda lot: len(lot))


def test_n_json_par_conversation_tous_indexes(tmp_path):
    v = _traiter(tmp_path, {"a/raw.json": _conv("c1"), "b/raw.json": _conv("c2")})
    assert v["verdict"] == "INDEXE"
    assert v["compte"]["chatgpt"] == 2
    assert v["membres"] == 2


def test_agregat_officiel_reste_seul(tmp_path):
    v = _traiter(tmp_path, {"conversations.json": [_conv("c1"), _conv("c2")], "x/raw.json": _conv("c3")})
    assert v["verdict"] == "INDEXE"
    assert v["compte"]["chatgpt"] == 2
    assert v["membres"] == 1


def test_forme_imprevue_est_un_echec(tmp_path):
    v = _traiter(tmp_path, {"c.json": {"conversation": {"mapping": {}}}})
    assert v["verdict"] == "ECHEC"
    assert "aucune conversation" in v["raison"]


def test_claude_un_seul_membre(tmp_path):
    claude = [{"uuid": "u1", "chat_messages": [{"sender": "human", "text": "question longue " * 10},
                                               {"sender": "assistant", "text": "reponse detaillee " * 10}]}]
    v = _traiter(tmp_path, {"conversations.json": claude})
    assert v["verdict"] == "INDEXE"
    assert v["compte"]["claude"] == 1
    assert v.get("membres", 1) == 1

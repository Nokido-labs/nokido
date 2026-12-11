# -*- coding: utf-8 -*-
"""NR — une reponse adressee au NOM du pair, quelle que soit sa casse, atteint ce pair (et lui seul).

Mesure 2026-11-30 : `forge_pair_quarantaine.py --repondre chatgpt` depose dans `PAIR:chatgpt`, mais le registre
OAuth nomme le client `ChatGPT` : `relever_reponses` relevait `PAIR:ChatGPT` (SQL `IN` sensible a la casse) et
ChatGPT ne voyait AUCUNE reponse (apr_351862994ca07ae6, apr_9dc5f48af59a9af2 restees unread ; `PAIR:claude` idem).
"""
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def pair(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_casse", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    base = tmp_path / "m2m.db"
    con = sqlite3.connect(base)
    con.execute("CREATE TABLE agent_messages (id TEXT PRIMARY KEY, from_agent TEXT, to_agent TEXT, "
                "correlation_id TEXT, method TEXT, payload TEXT, status TEXT, created_at TEXT)")
    con.commit()
    con.close()
    monkeypatch.setattr(m, "chemin_m2m", lambda: str(base))
    sys.path.insert(0, str(ROOT))
    from nokido_agent.app import forge_postal
    monkeypatch.setattr(forge_postal, "DB", tmp_path / "postal.db")
    registre = tmp_path / "clients.json"
    registre.write_text(json.dumps([{"client_id": "gpt", "client_name": "ChatGPT"},
                                    {"client_id": "cld", "client_name": "Claude"}]), encoding="utf-8")
    monkeypatch.setenv("NOKIDO_BRIDGE_OAUTH_CLIENTS", str(registre))
    return m, base


def _poser(base, ident, vers):
    con = sqlite3.connect(base)
    con.execute("INSERT INTO agent_messages VALUES (?,?,?,?,?,?,?,?)",
                (ident, "OWNER_APPROBATION", vers, ident, "pair.reponse", json.dumps({"intent": "OK_DONE"}),
                 "unread", "2026-11-30T05:34:50+00:00"))
    con.commit()
    con.close()


def test_reponse_au_nom_en_minuscules_atteint_le_pair(pair):
    m, base = pair
    _poser(base, "r_min", "PAIR:chatgpt")
    _poser(base, "r_maj", "PAIR:CHATGPT")
    _poser(base, "r_claude", "PAIR:claude")
    lues = sorted(r["id"] for r in m.relever_reponses("gpt")["reponses"])
    assert lues == ["r_maj", "r_min"], lues
    assert m.relever_reponses("gpt")["reponses"] == [], "une reponse lue revient"


def test_jamais_la_boite_d_un_autre_pair(pair):
    m, base = pair
    _poser(base, "r_claude", "PAIR:claude")
    assert m.relever_reponses("gpt")["reponses"] == []
    assert [r["id"] for r in m.relever_reponses("cld")["reponses"]] == ["r_claude"]

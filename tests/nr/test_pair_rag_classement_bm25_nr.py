# -*- coding: utf-8 -*-
"""NR 17/12 : la recherche RAG exposee aux pairs MCP classe par pertinence (bm25) et rend le pointeur du chunk.

Avis externe verifie (job_0f46011f9394) : `forge_pair_mcp.rechercher_rag` faisait `MATCH ... LIMIT` sans
`ORDER BY bm25(...)` -- les N PREMIERS extraits inseres, pas les N meilleurs -- et lisait `chunk_id` sans le rendre :
aucun pointeur pour relire la preuve ensuite.
"""
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import forge_pair_mcp as pm  # noqa: E402


def _base(tmp_path):
    db = tmp_path / "rag.db"
    con = sqlite3.connect(db)
    con.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED)")
    # Insere d'abord le MOINS pertinent : sans ORDER BY bm25, il sortirait en tete.
    con.execute("INSERT INTO rag_fts VALUES ('c_faible', 'zephyr apparait une fois parmi beaucoup de mots "
                "de remplissage qui diluent la pertinence de ce passage assez long', 'doc:faible')")
    con.execute("INSERT INTO rag_fts VALUES ('c_fort', 'zephyr zephyr zephyr', 'doc:fort')")
    con.commit()
    con.close()
    return db


def test_classement_bm25_et_pointeur_rendu(tmp_path, monkeypatch):
    db = _base(tmp_path)
    monkeypatch.setattr(pm, "chemin_rag", lambda: str(db))
    monkeypatch.setattr(pm, "sources_du_ring", lambda ring=None: ("doc:",))
    res = pm.rechercher_rag("zephyr", limite=1)
    assert res["ok"], res
    assert [r["source"] for r in res["resultats"]] == ["doc:fort"]
    assert res["resultats"][0]["chunk_id"] == "c_fort"


def test_chaque_resultat_porte_son_chunk_id(tmp_path, monkeypatch):
    db = _base(tmp_path)
    monkeypatch.setattr(pm, "chemin_rag", lambda: str(db))
    monkeypatch.setattr(pm, "sources_du_ring", lambda ring=None: ("doc:",))
    res = pm.rechercher_rag("zephyr", limite=5)
    assert {r["chunk_id"] for r in res["resultats"]} == {"c_fort", "c_faible"}

"""NR : le repli lexical de l'outil `rag` (forge_mcp_registry._rag_bm25_search) fond les textes IDENTIQUES.

Constat du 2026-11-19 apres ca68c7582 : le regroupement cable dans `RAGEngine.search` n'atteignait PAS l'outil `rag` du
hub, qui sert ses recherches par ce repli lexical. Recherche reelle « archsimd Int16x16 Abs Go simd » : les 3 premiers
resultats etaient le MEME texte de docset Go range sous 3 symboles. Un fragment distinct restait hors des `limit`.
Choix owner 19/11 : regrouper a la restitution, sans ecrire en base.
L'extracteur de la fonction REELLE est celui du NR voisin (test_rag_lexical_exclut_inactifs_nr), charge par chemin.
"""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

_VOISIN = Path(__file__).with_name("test_rag_lexical_exclut_inactifs_nr.py")
_spec = importlib.util.spec_from_file_location("_nr_lexical_voisin", _VOISIN)
_voisin = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_voisin)
_fonction_reelle = _voisin._fonction_reelle

MOT = "zorglubcopie"


class _Registre:
    def __init__(self, db_path):
        self.db_path = db_path

    def _log_query(self, topic, meta, ids, ms):
        pass


def _base(tmp_path) -> Path:
    db = tmp_path / "rag.db"
    con = sqlite3.connect(db)
    con.executescript(
        "CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, domain TEXT, text TEXT,"
        " embedding BLOB, active INTEGER, access_count INTEGER);"
        "CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text);"
    )
    commun = f"{MOT} {MOT} {MOT} page commune du docset"
    lignes = [("c1", "docset:Go#a", commun), ("c2", "docset:Go#b", commun), ("c3", "docset:Go#c", commun),
              ("d1", "docset:Go#distinct", f"{MOT} un texte propre a ce fragment, plus long et moins dense")]
    for cid, source, texte in lignes:
        con.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,NULL,1,0)", (cid, source, "reference", texte))
        con.execute("INSERT INTO rag_fts(chunk_id, text) VALUES (?,?)", (cid, texte))
    con.commit()
    con.close()
    return db


def _blocs(rendu: str) -> list:
    return [b for b in rendu.split("\n\n") if b.startswith("[")]


def test_les_copies_ne_prennent_qu_une_place(tmp_path):
    rendu = _fonction_reelle()(_Registre(_base(tmp_path)), MOT, 2)
    blocs = _blocs(rendu)
    assert len(blocs) == 2, rendu
    assert sum("page commune du docset" in b for b in blocs) == 1, "le meme texte occupe encore plusieurs places"
    assert any("[docset:Go#distinct]" in b for b in blocs), "le fragment distinct reste noye derriere les copies"


def test_les_copies_fondues_restent_nommees(tmp_path):
    rendu = _fonction_reelle()(_Registre(_base(tmp_path)), MOT, 2)
    bloc = next(b for b in _blocs(rendu) if "page commune du docset" in b)
    assert "+2 copies" in bloc, bloc
    assert sum(s in bloc for s in ("docset:Go#a", "docset:Go#b", "docset:Go#c")) == 3, bloc


def test_l_interrupteur_rend_l_ancien_rendu(tmp_path, monkeypatch):
    monkeypatch.setenv("LAFORGE_RAG_REGROUPER_IDENTIQUES", "0")
    blocs = _blocs(_fonction_reelle()(_Registre(_base(tmp_path)), MOT, 2))
    assert len(blocs) == 2
    assert all("page commune du docset" in b for b in blocs)

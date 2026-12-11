"""NR owner 30/11 : une entree biblio REJETEE une fois ne bloque plus une nouvelle tentative qui passe le filtre.

Mesure 30/11 (apres b96cb8396, URL explicites admises) : wj_046bca2744 et wj_cb2d937a0c -- 3 pages Wikipedia
crawlees et ingerees (41 + 15 fragments), 0 retenue : `duplicate_hash`, car la 1re tentative avait laisse une ligne
`rejected` (url_blacklist) sur la meme empreinte, que le store comptait « deja possede ». La ligne est desormais
READMISE (unverified, `readmis:<motif>`) ; rien n'est supprime. Un vrai doublon (ligne non rejetee) reste refuse.
"""
from __future__ import annotations

import sqlite3

from nokido_agent.app import forge_biblio_core as bc

URL = "https://en.wikipedia.org/wiki/Retiming"


def _base(tmp_path):
    db = tmp_path / "biblio.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE biblio_raw (id TEXT PRIMARY KEY, type TEXT, title TEXT, authors TEXT, year INTEGER, "
              "doi TEXT, url TEXT, pdf_url TEXT, description TEXT, triggered_by_idea_id TEXT, source_kind TEXT, "
              "payload_hash TEXT UNIQUE, parent_hash TEXT, status TEXT, rejection_reason TEXT, "
              "created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    c.commit()
    c.close()
    return str(db)


def _entree(explicite: bool, url: str = URL) -> dict:
    e = {"type": "url", "title": "Retiming (Wikipedia)", "url": url, "description": "page de reference",
         "triggered_by_idea_id": "veille_active", "source_kind": "agent_research", "authors": None, "year": None,
         "doi": None, "pdf_url": None}
    if explicite:
        e["url_explicite"] = True
    return e


def test_rejet_puis_tentative_admise_readmet_la_ligne(tmp_path):
    db = _base(tmp_path)
    r1 = bc.insert_biblio_raw(_entree(False), db_path=db)
    assert r1["ok"] is False and r1["rejection_reason"] == "url_blacklist"
    r2 = bc.insert_biblio_raw(_entree(True), db_path=db)
    assert r2["ok"] is True and r2.get("readmis") is True and r2["id"] == r1["id"]
    rows = sqlite3.connect(db).execute("SELECT status, rejection_reason FROM biblio_raw").fetchall()
    assert rows == [("unverified", "readmis:url_blacklist")]  # une seule ligne : rien supprime, rien duplique


def test_vrai_doublon_reste_refuse(tmp_path):
    db = _base(tmp_path)
    assert bc.insert_biblio_raw(_entree(True), db_path=db)["ok"] is True
    r = bc.insert_biblio_raw(_entree(True), db_path=db)
    assert r["ok"] is False and r["rejection_reason"] == "duplicate_hash"


def test_rejet_toujours_refuse_nest_pas_readmis(tmp_path):
    db = _base(tmp_path)
    med = "https://medium.com/x/y"
    assert bc.insert_biblio_raw(_entree(False, med), db_path=db)["rejection_reason"] == "url_blacklist"
    r = bc.insert_biblio_raw(_entree(True, med), db_path=db)  # liste noire : explicite ne suffit pas
    assert r["ok"] is False and r["rejection_reason"] == "duplicate_hash"
    assert sqlite3.connect(db).execute("SELECT status FROM biblio_raw").fetchall() == [("rejected",)]

"""NR G6 (audit Option 4, decision owner 01/12) : triangulation Discours x Git x Code, sans balayage RAG.

(1) forge_intent_miner.extraire lisait `rag_chunks WHERE domain='conv'` sans EXPLAIN : balayage potentiel de la base
RAG (regle owner 24/10). Attendu : lecture par plages de idx_rag_source, plan verifie, SCAN refuse et DIT.
(2) La couverture git ignorait le temps : un mot present dans un commit d'un autre mois suffisait. Attendu :
couverture dans la fenetre [T, T+7 j] apres la premiere mention.
(3) crosswalk : IMPLEMENTED exige un commit dans la fenetre ; couvert hors fenetre = TARDIF ; couvert + vestige retire
= EROSION ; vestiges illisibles (archaeology.json absent) = DIT, jamais NOT_FOUND.
"""
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _d in (RACINE.parent, RACINE, RACINE / "tools"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))


def _charger(nom, rel):
    spec = importlib.util.spec_from_file_location(nom, RACINE / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


IM = _charger("intent_miner_nr_g6", "tools/forge_intent_miner.py")
AC = _charger("archeo_nr_g6", "tools/forge_archaeology_conversations.py")
T = 1_790_000_000.0
J = 86400.0


def _base(tmp_path, index=True):
    db = tmp_path / "rag.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, created_at TEXT, domain TEXT)")
    if index:
        con.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    con.execute("INSERT INTO rag_chunks VALUES ('1', 'conv_claude/s1/1', '[user] branche le digest sur la veille',"
                " '2026-11-20T10:00:00Z', 'conv')")
    con.commit()
    con.close()
    return db


def test_extraire_refuse_un_scan(tmp_path, monkeypatch):
    monkeypatch.setattr(IM, "RAG_DB", _base(tmp_path, index=False))
    res = IM.extraire()
    assert res["ok"] is False and "REFUSEE" in res["raison"]


def test_extraire_par_plage_indexee(tmp_path, monkeypatch):
    monkeypatch.setattr(IM, "RAG_DB", _base(tmp_path))
    monkeypatch.setattr(IM, "_commits_git_dates", lambda: [])
    res = IM.extraire()
    assert res["ok"] is True and res["chunks"] == 1


def test_couverture_dans_la_fenetre():
    commits = [(T - 10 * J, {"digest", "veille"}), (T + 2 * J, {"digest"}), (T + 9 * J, {"digest", "veille"})]
    assert IM._couverture_fenetre({"digest", "veille"}, T, commits) == 0.5
    assert IM._couverture_fenetre({"digest", "veille"}, None, commits) is None


def _p3(monkeypatch, intentions):
    monkeypatch.setattr(AC, "phase3_intentions", lambda: {"ok": True, "tours_owner": 1, "intentions": intentions})


def _it(sig, cov, fen):
    return {"signature": sig, "occurrences": 1, "couverture_git": cov, "couverture_fenetre": fen,
            "portee": "courte", "exemples": [sig]}


def test_etats_fenetre_et_erosion(tmp_path, monkeypatch):
    arch = tmp_path / "archaeology.json"
    arch.write_text(json.dumps({"modules": [{"chemin": "tools/forge_alpha_beta.py", "etat": "DELETED",
                                             "depot": "laforge"}]}), encoding="utf-8")
    monkeypatch.setattr(AC, "ARCH", str(arch))
    _p3(monkeypatch, [_it("brancher:digest", 0.9, 0.9), _it("brancher:veille", 0.9, 0.2),
                      _it("alpha beta gamma", 0.6, 0.6)])
    etats = {c["signature"]: c["etat"] for c in AC.crosswalk()["crosswalk"]}
    assert etats == {"brancher:digest": "IMPLEMENTED", "brancher:veille": "TARDIF", "alpha beta gamma": "EROSION"}


def test_vestiges_illisibles_dits(tmp_path, monkeypatch):
    monkeypatch.setattr(AC, "ARCH", str(tmp_path / "absent.json"))
    _p3(monkeypatch, [_it("couper:reconciliateur", 0.1, 0.0)])
    res = AC.crosswalk()
    assert res["vestiges"] == "ILLISIBLE"
    assert res["crosswalk"][0]["etat"] == "NOT_FOUND_VESTIGES_ILLISIBLES"

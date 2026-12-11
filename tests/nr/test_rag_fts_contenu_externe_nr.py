"""NR 17/11 (migration rag_fts -> contenu externe, docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md) : les triggers
tiennent l'index exact sur base factice ; la regle golden `laforge-ecriture-manuelle-rag-fts` signale les ecrivains
manuels restants (cliquet par le moteur existant, pas un second mecanisme)."""
import importlib.util
import sqlite3
from pathlib import Path

from nokido_agent.tools import forge_rag_fts_migration as m

ROOT = Path(__file__).resolve().parents[2]
REGLE = "laforge-ecriture-manuelle-rag-fts"


def _base():
    c = sqlite3.connect(":memory:", isolation_level=None)
    c.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, active INTEGER)")
    c.execute("INSERT INTO rag_chunks VALUES('a','le napalm automatise','s1','d',1)")
    c.execute("INSERT INTO rag_chunks VALUES('b','fragment desactive napalm','s2','d',0)")
    assert m.appliquer(c)["ok"]
    return c


def _trouve(c, mot):
    return sorted(r[0] for r in c.execute("SELECT chunk_id FROM rag_fts WHERE rag_fts MATCH ?", (mot,)))


def test_rebuild_n_indexe_que_les_actifs():
    c = _base()
    assert _trouve(c, "napalm") == ["a"]
    assert m.verifier(c) == {"ok": True, "indexees": 1, "integrite": "non verifiee"}
    assert m.verifier(c, profond=True)["integrite"] == "ok"


def test_triggers_suivent_chaque_mouvement():
    c = _base()
    c.execute("INSERT INTO rag_chunks VALUES('c','nouveau qdrant','s3','d',NULL)")   # NULL = actif (UNKNOWN != NO)
    assert _trouve(c, "qdrant") == ["c"]
    c.execute("INSERT OR REPLACE INTO rag_chunks VALUES('c','remplace vacuum','s3','d',1)")
    assert _trouve(c, "qdrant") == [] and _trouve(c, "vacuum") == ["c"]
    c.execute("UPDATE rag_chunks SET text='circadien' WHERE id='a'")
    assert _trouve(c, "napalm") == [] and _trouve(c, "circadien") == ["a"]
    c.execute("UPDATE rag_chunks SET active=0 WHERE id='a'")
    assert _trouve(c, "circadien") == []
    c.execute("UPDATE rag_chunks SET active=1 WHERE id='b'")
    assert _trouve(c, "desactive") == ["b"]
    c.execute("DELETE FROM rag_chunks WHERE id='b'")
    assert _trouve(c, "desactive") == []
    assert m.verifier(c)["ok"]
    c.execute("INSERT INTO rag_fts(rag_fts) VALUES('integrity-check')")  # leve si l'index diverge de la vue


def test_refuse_un_rag_fts_autonome():
    c = sqlite3.connect(":memory:", isolation_level=None)
    c.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, active INTEGER)")
    c.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED, domain UNINDEXED)")
    assert m.appliquer(c)["etat"] == "REFUSE"


def test_basculer_secours_retrait_schema_et_idempotence(tmp_path):
    db, sec = tmp_path / "v.db", tmp_path / "e_secours.db"
    c = sqlite3.connect(str(db), isolation_level=None)
    c.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, active INTEGER)")
    c.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED, domain UNINDEXED)")
    for i, (t, a) in enumerate([("alpha qdrant", 1), ("beta vacuum", 1), ("gamma inactif", 0)]):
        c.execute("INSERT INTO rag_chunks VALUES(?,?,?,?,?)", (f"c{i}", t, "s", "d", a))
        c.execute("INSERT INTO rag_fts VALUES(?,?,?,?)", (f"c{i}", t, "s", "d"))
    c.close()
    res = m.basculer(str(db), str(sec))
    assert res["ok"] and res["secours_lignes"] == 3 and res["indexees"] == 2, res
    s = sqlite3.connect(str(sec))
    assert s.execute("SELECT count(*) FROM rag_fts_content").fetchone()[0] == 3
    assert "fts5" in s.execute("SELECT sql FROM ddl_origine").fetchone()[0].lower()
    s.close()
    c = sqlite3.connect(str(db))
    assert _trouve(c, "qdrant") == ["c0"] and _trouve(c, "inactif") == []
    c.close()
    # 05/12 soir : base deja migree -> REPARATION (triggers reposes + rebuild), donnees intactes, idempotente
    assert m.basculer(str(db), str(sec))["etat"] == "REPARE"
    c = sqlite3.connect(str(db))
    assert _trouve(c, "qdrant") == ["c0"] and _trouve(c, "inactif") == []
    c.close()


def test_basculer_n_ecrase_jamais_un_secours(tmp_path):
    db, sec = tmp_path / "v.db", tmp_path / "e_secours.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, text TEXT, source TEXT, domain TEXT, active INTEGER)")
    c.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(chunk_id UNINDEXED, text, source UNINDEXED, domain UNINDEXED)")
    c.commit()
    c.close()
    sec.write_bytes(b"x")
    assert m.basculer(str(db), str(sec))["etat"] == "REFUSE"
    c = sqlite3.connect(str(db))
    assert "content=" not in c.execute("SELECT sql FROM sqlite_master WHERE name='rag_fts'").fetchone()[0]
    c.close()


def _golden():
    spec = importlib.util.spec_from_file_location("forge_golden_rules_ast_ragfts", ROOT / "tools" / "forge_golden_rules_ast.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g


def _regle(rel, src):
    return [f for f in _golden().scan_source(rel, src, []) if f["rule"] == REGLE]


def test_la_regle_signale_un_ecrivain_manuel():
    src = 'def f(c, i, t):\n    c.execute("INSERT INTO rag_fts (chunk_id, text) VALUES (?, ?)", (i, t))\n'
    trouve = _regle("tools/exemple.py", src)
    # ERROR depuis l'integration de la migration (18/11) : zero ecrivain manuel dans app/ et tools/.
    assert len(trouve) == 1 and trouve[0]["line"] == 2 and trouve[0]["severity"] == "ERROR"
    assert _regle("tools/exemple.py", 'c.execute("DELETE FROM rag_fts WHERE rowid = 1")')


def test_la_regle_epargne_les_commandes_fts5_mais_pas_le_delete():
    assert _regle("tools/x.py", "c.execute(\"INSERT INTO rag_fts(rag_fts) VALUES('rebuild')\")") == []
    assert _regle("tools/x.py", "c.execute(\"INSERT INTO rag_fts (rag_fts) VALUES('optimize')\")") == []
    assert len(_regle("tools/x.py", "c.execute(\"INSERT INTO rag_fts(rag_fts, rowid, text) VALUES('delete', 1, 'a')\")")) == 1


def test_la_regle_epargne_les_voisines_et_le_module_de_migration():
    assert _regle("tools/exemple.py", 'c.execute("INSERT INTO rag_fts_fantomes VALUES (1)")') == []
    assert _regle("tools/exemple.py", 'c.execute("INSERT INTO rag_chunks_fts(rowid) VALUES (1)")') == []
    src = (ROOT / "tools" / "forge_rag_fts_migration.py").read_text(encoding="utf-8")
    assert _regle("tools/forge_rag_fts_migration.py", src) == []


def test_la_regle_ne_se_denonce_pas_elle_meme():
    src = (ROOT / "tools" / "forge_golden_rules_ast.py").read_text(encoding="utf-8", errors="replace")
    assert _regle("tools/forge_golden_rules_ast.py", src) == []

"""NR — audit externe 12/12 (Copilot, sites confirmes dans le code) :
- app/mcp_bridge.py `query_rag` interpolait chaque mot de la question dans `LIKE '%..%'` (injection SQL) ;
- tools/ollama_cloud_proxy_agent.py executait en `shell=True` une commande dictee par le modele cloud.
Controle sur le SOURCE (les deux modules ouvrent des services a l'import) + rejeu de la requete corrigee sur SQLite."""
import ast
import re
import sqlite3
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _corps(rel, fonction_ou_marqueur):
    src = (RACINE / rel).read_text(encoding="utf-8")
    debut = src.index(fonction_ou_marqueur)
    return src, src[debut:debut + 2500]


_SQL_FTS = "SELECT source,text FROM rag_fts WHERE rag_fts MATCH ? ORDER BY bm25(rag_fts) LIMIT ?"


def test_query_rag_interroge_rag_fts_sans_litteral():
    _, corps = _corps("app/mcp_bridge.py", 'name == "query_rag"')
    corps = corps[:corps.index('elif name == "index_result"')]
    assert not re.search(r"LIKE\s+'%\{", corps), "mot interpole dans un litteral SQL"
    assert "FROM rag_chunks" not in corps and "LIKE" not in corps.split("rows = ")[1], "balayage LIKE de rag_chunks"
    assert _SQL_FTS in corps and "requete_fts_legere" in corps


def _fts():
    import sys
    sys.path.insert(0, str(RACINE / "app"))
    from forge_keeper_base import requete_fts_legere
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE rag_fts USING fts5(text, source, chunk_id UNINDEXED)")
    db.execute("INSERT INTO rag_fts VALUES ('texte banal sur la memoire', 's', 'c1')")
    db.execute("INSERT INTO rag_fts VALUES ('autre chose', 't', 'c2')")
    return db, requete_fts_legere


def test_requete_fts_resiste_a_l_injection():
    db, conv = _fts()
    for hostile in ("x' OR 1=1 --", 'banal" OR "chose', "NEAR(banal chose) *", "memoire'); DROP TABLE rag_fts; --"):
        rows = db.execute(_SQL_FTS, (conv(hostile), 5)).fetchall() if conv(hostile) else []
        assert ("t", "autre chose") not in rows or "chose" in hostile, hostile
    assert db.execute("SELECT count(*) FROM rag_fts").fetchone()[0] == 2, "la table doit survivre"


def test_requete_fts_trouve_et_passe_par_l_index():
    db, conv = _fts()
    assert db.execute(_SQL_FTS, (conv("banal memoire"), 5)).fetchall() == [("s", "texte banal sur la memoire")]
    plan = " ".join(str(r) for r in db.execute("EXPLAIN QUERY PLAN " + _SQL_FTS, (conv("banal"), 5)))
    assert "VIRTUAL TABLE INDEX" in plan, plan


def test_proxy_cloud_ne_lance_plus_de_shell():
    src = (RACINE / "tools/ollama_cloud_proxy_agent.py").read_text(encoding="utf-8")
    arbre = ast.parse(src)
    fn = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "execute_local_tool")
    for n in ast.walk(fn):
        if isinstance(n, ast.keyword) and n.arg == "shell":
            assert not (isinstance(n.value, ast.Constant) and n.value.value is True), "shell=True dans le proxy cloud"
    assert "REFUS : run_local_shell" in ast.get_source_segment(src, fn)

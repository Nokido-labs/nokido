"""NR B90-2 (audit z.ai, 16/12) : une seule definition du schema rag_chunks (DDL_RAG_CHUNKS de
app/forge_rag_index_app.py) ; les sites ecrivains s'y alignent avec id TEXT PRIMARY KEY.

Livre par AGY (2bcf630ec) ; repris a la revue : les bancs d'essai (tools/bancs, tools/bench) creent des
bases synthetiques jetables et sortent du perimetre ; la base source du distiller doit porter system_rules.
Aucune base vivante touchee : tmp_path seulement.
"""
import ast
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

EXCLUDED = {
    "app/forge_rag_index_app.py",
    "tools/forge_knowledge_pack.py",
    "tools/forge_tier_guard_install.py",
    "tools/rag_archive_gitingest.py",
    "tools/forge_fts_repair.py",
}
# Bancs d'essai : bases synthetiques jetables, hors schema vivant (revue 16/12).
EXCLUDED_PREFIXES = ("tools/bancs/", "tools/bench/")

CREATE_RAG_CHUNKS_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?rag_chunks\s*\(",
    re.IGNORECASE,
)


def _iter_python_files():
    for folder in ("app", "tools"):
        base = ROOT / folder
        if not base.exists():
            continue
        for path in base.rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            if rel in EXCLUDED or rel.startswith(EXCLUDED_PREFIXES):
                continue
            yield rel, path


def test_no_duplicate_create_table_rag_chunks_ast():
    offenders = []
    for rel, path in _iter_python_files():
        src = path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if CREATE_RAG_CHUNKS_RE.search(node.value):
                    offenders.append(f"{rel}:{node.lineno}")
    assert not offenders, f"CREATE TABLE rag_chunks litteral interdit trouve dans: {offenders}"


def _assert_id_text_pk(db_path: Path):
    con = sqlite3.connect(str(db_path))
    try:
        cols = {row[1]: row for row in con.execute("PRAGMA table_info(rag_chunks)").fetchall()}
    finally:
        con.close()
    assert "id" in cols, f"Colonne id absente dans {db_path}"
    assert cols["id"][2].upper() == "TEXT", f"Type id attendu TEXT, obtenu {cols['id'][2]} dans {db_path}"
    assert cols["id"][5] == 1, f"id doit etre PRIMARY KEY dans {db_path}"


def test_distiller_creates_id_text_pk(tmp_path, monkeypatch):
    from nokido_agent.app import forge_knowledge_distiller as distiller

    src_db = tmp_path / "src.db"
    con = sqlite3.connect(str(src_db))
    # distill lit system_rules en premier (extract_system_rules) : base source minimale.
    con.execute("CREATE TABLE system_rules (id INTEGER PRIMARY KEY, tag TEXT, ring INTEGER, title TEXT, content TEXT)")
    # ... puis rag_chunks : schema canonique (la constante meme que le NR protege).
    from nokido_agent.app.forge_rag_index_app import DDL_RAG_CHUNKS

    con.executescript(DDL_RAG_CHUNKS)
    con.commit()
    con.close()
    monkeypatch.setattr(distiller, "DB", src_db)

    out_dir = tmp_path / "out"
    distiller.distill("proj_test", out_dir, include=[], rings=[0])
    _assert_id_text_pk(out_dir / "proj_test_rag.db")


def test_cve_nvd_download_creates_id_text_pk(tmp_path):
    from nokido_agent.tools import forge_cve_nvd_download as cve_dl

    db_path = tmp_path / "cve.db"
    cve_dl.ingest_to_rag([], db_path=db_path)
    _assert_id_text_pk(db_path)


def test_ingest_gitingest_batch_creates_id_text_pk(tmp_path, monkeypatch):
    from nokido_agent.tools import ingest_gitingest_batch as batch

    db_path = tmp_path / "batch.db"
    gitingest_dir = tmp_path / "gitingest"
    gitingest_dir.mkdir()
    indexed_file = tmp_path / "indexed.txt"

    monkeypatch.setattr(batch, "DB_PATH", db_path)
    monkeypatch.setattr(batch, "GITINGEST_DIR", gitingest_dir)
    monkeypatch.setattr(batch, "INDEXED_FILE", indexed_file)

    batch.main()
    _assert_id_text_pk(db_path)

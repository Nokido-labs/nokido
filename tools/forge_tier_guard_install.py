"""forge_tier_guard_install.py — chokepoint DB anti-repollution du tier vectoriel.

PROBLEME : 10+ scripts/daemons font `UPDATE rag_chunks SET embedding=...` sur des
chunks `embedding IS NULL` SANS filtrer par forge_tier_policy.HOT_TIER_SQL. Patcher
chacun = whack-a-mole (le script N+1 re-polluera). Solution structurelle = UN garde
au niveau base : un trigger BEFORE UPDATE OF embedding qui IGNORE (laisse NULL)
tout chunk d'origine froide. Attrape TOUTES les voies present + futures.

Le trigger derive sa condition de `ORIGIN_EXPR`/`HOT_ORIGINS` (source unique de
verite) -> reste aligne si la politique evolue (re-lancer ce script).

INSERT non garde a dessein : IGNORE sur INSERT detruirait le chunk (perte FTS) ;
or l'ingestion pose embedding=NULL puis les scripts UPDATE -> le vecteur d'attaque
est l'UPDATE. Idempotent (drop+recreate). Self-test inclus (prouve block/allow).

Ecrit la DB -> lancer en trusted_script (LaForgeTrusted).
"""
from __future__ import annotations
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Amorce de la RACINE avant tout import nokido_agent.* (famille corrigee 567cad4b7 ; mesure 17/11 : lance en
# trusted_script, ce script levait ModuleNotFoundError: nokido_agent).
_RACINE_AMORCE = str(Path(__file__).resolve().parent.parent)
if _RACINE_AMORCE not in sys.path:
    sys.path.insert(0, _RACINE_AMORCE)
from nokido_agent.tools.forge_tier_policy import ORIGIN_EXPR, HOT_ORIGINS  # noqa: E402

_DB = Path(__file__).resolve().parent.parent / "RAG" / "embeddings.db"
_TRIGGER = "forge_tier_guard"

# ORIGIN_EXPR refere `source`/`domain` en colonnes nues ; dans un trigger il faut
# les qualifier NEW. -> on prefixe par regex word-boundary (les litteraux SQL ne
# contiennent pas ces mots entiers, le remplacement est sur).
_NEW_ORIGIN_EXPR = re.sub(r"\b(source|domain)\b", r"NEW.\1", " ".join(ORIGIN_EXPR.split()))
_HOT_LIST = ", ".join(f"'{o}'" for o in HOT_ORIGINS)

_TRIGGER_SQL = f"""
CREATE TRIGGER {_TRIGGER}
BEFORE UPDATE OF embedding ON rag_chunks
FOR EACH ROW
WHEN NEW.embedding IS NOT NULL
 AND ({_NEW_ORIGIN_EXPR}) NOT IN ({_HOT_LIST})
BEGIN
  SELECT RAISE(IGNORE);
END;
"""


# Sources candidates pour l'autotest : leur origine est CALCULEE par ORIGIN_EXPR (jamais supposee), on garde la
# premiere chaude et la premiere froide. Aucune ne vient de la base vivante.
_CANDIDATES = [("app/forge_x.py", "nokido"), ("memory:x", "memory"), ("claude_code_docs:x", "claude_code"),
               ("claude", "claude"), ("mcp", "mcp"), ("fastmcp", "fastmcp"), ("tools/x.py", "laforge-code"),
               ("gitingest_x", "general"), ("x.pdf", "general"), ("ext_repo:x", "ext_repo"), ("x", "general")]


def _normalise(sql: str) -> str:
    return " ".join((sql or "").replace(";", " ").split()).lower()


def selftest() -> dict:
    """Autotest sur une base FACTICE en memoire, meme trigger (owner 17/11 : l'ancien autotest cherchait une ligne
    NULL par une expression non indexee dans la base vivante = balayage, puis y faisait un UPDATE). Pure (NR)."""
    m = sqlite3.connect(":memory:")
    m.execute("CREATE TABLE rag_chunks(id TEXT PRIMARY KEY, source TEXT, domain TEXT, embedding BLOB)")
    m.execute(_TRIGGER_SQL)
    expr = " ".join(ORIGIN_EXPR.split())
    choix: dict = {}
    for src, dom in _CANDIDATES:
        orig = m.execute(f"SELECT ({expr}) FROM (SELECT ? AS source, ? AS domain)", (src, dom)).fetchone()[0]
        choix.setdefault("hot" if orig in HOT_ORIGINS else "cold", (src, dom, orig))
    res: dict = {}
    for label in ("cold", "hot"):
        if label not in choix:
            res[f"selftest_{label}"] = "ILLISIBLE (aucune source candidate de ce palier)"
            continue
        src, dom, orig = choix[label]
        m.execute("INSERT INTO rag_chunks VALUES(?,?,?,NULL)", (label, src, dom))
        m.execute("UPDATE rag_chunks SET embedding=x'00000000' WHERE id=?", (label,))
        got = m.execute("SELECT embedding FROM rag_chunks WHERE id=?", (label,)).fetchone()[0]
        ok = (got is None) if label == "cold" else (got is not None)
        res[f"selftest_{label}"] = f"{'PASS' if ok else 'FAIL'} ({src} -> {orig})"
    m.close()
    return res


def install(db: Path = _DB) -> dict:
    res = {"trigger": _TRIGGER, **selftest()}
    # Liste BLANCHE : installer seulement si les deux paliers sont PROUVES (un ILLISIBLE bloque comme un FAIL).
    if not all(str(res.get(f"selftest_{k}", "")).startswith("PASS") for k in ("cold", "hot")):
        return {**res, "installed": False, "raison": "autotest factice non prouve : base vivante non touchee"}
    conn = sqlite3.connect(db, timeout=30, isolation_level=None)
    try:
        # Bascule ATOMIQUE : sans transaction, DROP puis CREATE laissaient un instant la base sans garde.
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(f"DROP TRIGGER IF EXISTS {_TRIGGER}")
        conn.execute(_TRIGGER_SQL)
        conn.execute("COMMIT")
        # Controle sur la base vivante par sqlite_master SEUL (aucune ligne de rag_chunks lue).
        en_base = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",
                               (_TRIGGER,)).fetchone()
    finally:
        conn.close()
    res["installed"] = True
    res["conforme_en_base"] = bool(en_base) and _normalise(en_base[0]) == _normalise(_TRIGGER_SQL)
    return res


def main() -> int:
    import json
    r = install()
    print(json.dumps(r, ensure_ascii=False, indent=1))
    # rc = le verdict REEL (installe ET conforme en base), pas « aucun FAIL » : un ILLISIBLE n'est pas un succes.
    return 0 if r.get("installed") and r.get("conforme_en_base") else 1


if __name__ == "__main__":
    raise SystemExit(main())

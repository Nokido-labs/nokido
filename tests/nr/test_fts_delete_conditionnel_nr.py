# -*- coding: utf-8 -*-
"""NR - `_step_ingest` n'ecrit plus rag_fts a la main (migration contenu externe, 2026-11-18).

Historique : le 2026-09-05, `forge_watch_agent._step_ingest` emettait un
`DELETE FROM rag_fts WHERE chunk_id=?` pour CHAQUE chunk (chunk_id UNINDEXED =
balayage complet de 2 M lignes) ; le 28/09 la purge est passee par
`purger_fts` sous un `if _existait`. Ce fichier verrouillait cette forme.

Depuis la migration (docs/PLAN_MIGRATION_RAG_FTS_CONTENU_EXTERNE.md, GO owner
2026-11-17), `rag_fts` est une table FTS5 a CONTENU EXTERNE tenue par les
triggers `rag_fts_*` poses par tools/forge_rag_fts_migration.py. Toute ecriture
manuelle y devient un DOUBLON (INSERT) ou une CORRUPTION de l'index (DELETE
d'une ligne dont le texte ne correspond plus). Le contrat s'inverse :

  1. aucun `execute` de `_step_ingest` n'ecrit dans rag_fts (INSERT/DELETE/UPDATE) ;
  2. aucun appel a `purger_fts` / `_purger_fts` ;
  3. l'ecriture dans rag_chunks demeure (c'est elle qui declenche l'index).

Lecture de la SOURCE seule, aucune base touchee.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "app" / "forge_watch_agent.py"


def _corps_step_ingest() -> ast.FunctionDef:
    if not SRC.exists():
        pytest.skip("forge_watch_agent absent : test non applicable ici")
    texte = SRC.read_text(encoding="utf-8", errors="replace")
    for node in ast.walk(ast.parse(texte)):
        if isinstance(node, ast.FunctionDef) and node.name == "_step_ingest":
            return node
    pytest.fail("_step_ingest introuvable dans forge_watch_agent")


def _sql_des_execute(fn: ast.FunctionDef) -> list[tuple[int, str]]:
    out = []
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("execute", "executemany") and node.args:
            a0 = node.args[0]
            if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                out.append((node.lineno, a0.value))
            elif isinstance(a0, ast.JoinedStr):
                out.append((node.lineno, "".join(v.value for v in a0.values if isinstance(v, ast.Constant))))
    return out


def test_aucune_ecriture_manuelle_rag_fts():
    fn = _corps_step_ingest()
    ecritures = [l for l, sql in _sql_des_execute(fn)
                 if re.search(r"(INSERT\s+(OR\s+\w+\s+)?INTO|DELETE\s+FROM|UPDATE)\s+rag_fts\b", sql, re.I)]
    assert not ecritures, (
        f"ecriture manuelle dans rag_fts aux lignes {ecritures} : rag_fts est a contenu "
        "externe, tenu par les triggers rag_fts_* -- doublon ou index corrompu"
    )


def test_aucune_purge_fts_par_helper():
    fn = _corps_step_ingest()
    appels = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Call)
              and (getattr(n.func, "id", "") or getattr(n.func, "attr", "")) in ("_purger_fts", "purger_fts")]
    assert not appels, f"purge FTS manuelle aux lignes {appels} : le trigger rag_fts_au/ad s'en charge"


def test_rag_chunks_reste_ecrit():
    fn = _corps_step_ingest()
    assert any(re.search(r"INSERT\s+(OR\s+\w+\s+)?INTO\s+rag_chunks", sql, re.I)
               for _, sql in _sql_des_execute(fn)), \
        "plus d'ecriture dans rag_chunks : le lexical ne serait plus alimente par les triggers"

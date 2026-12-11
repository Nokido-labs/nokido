# -*- coding: utf-8 -*-
"""NR 06/12 : _insert_chunks avalait TOUTE exception d'insertion en log.debug (« Insert skip ») -- une base
verrouillee ou un schema casse donnait « 0 insere », indiscernable d'un dedoublonnage voulu. Mesure du jour
(cmd-376de131f870) : 66 fragments, 0 insere ; il a fallu une 2e passe au tray (cmd-8a83f90484a9) pour prouver que
c'etait le dedoublonnage par empreinte. Contrat : un echec d'insertion se COMPTE et se DIT en WARNING."""
import logging
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))
import forge_conv_indexer as I  # noqa: E402


def test_un_echec_d_insertion_se_dit(tmp_path, caplog):
    db = tmp_path / "rag.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT)")  # ni domain ni dates
    c.commit()
    c.close()
    with caplog.at_level(logging.WARNING):
        n = I._insert_chunks([("conv_claude_m/s/1", "un fragment"), ("conv_claude_m/s/2", "un autre")], db_path=db)
    assert n == 0
    assert any("NON insere" in r.getMessage() and "2" in r.getMessage() for r in caplog.records), \
        [r.getMessage() for r in caplog.records]


def test_un_doublon_ne_crie_pas(tmp_path, caplog):
    db = tmp_path / "rag.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, hash TEXT,"
              " ingested_at TEXT, created_at TEXT)")
    c.commit()
    c.close()
    I._insert_chunks([("conv_claude_m/s/1", "meme texte")], db_path=db)
    with caplog.at_level(logging.WARNING):
        n = I._insert_chunks([("conv_claude_m/t/1", "meme texte")], db_path=db)
    assert n == 0
    assert not any("NON insere" in r.getMessage() for r in caplog.records)

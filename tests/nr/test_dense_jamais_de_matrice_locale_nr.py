"""NR 04/12 (incident) : le sidecar dense est mort apres un RESTART du superviseur ; au bout de 90 s d'attente, le
prechauffage du hub (`_load_dense_cache`) a BATI LA MATRICE LOCALE : `count(*)` + SELECT complet de rag_chunks (texte
compris) = balayage massif interdit (RULES_SHARED), et 3,49 M x 4 Ko ~ 14 Go dans le hub (RSS 16,9 Go, RAM machine
97 %). Quand un sidecar est CONFIGURE, son absence degrade le dense (repli BM25, DIT) ; elle ne declenche jamais la
matrice locale. Derogation explicite seulement : LAFORGE_VEC_MATRICE_LOCALE=1.
"""
from __future__ import annotations

import sqlite3
import types

import numpy as np
import pytest

from nokido_agent.app.forge_mcp_registry import ToolRegistry


def _faux_registre(tmp_path):
    db = tmp_path / "rag.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE rag_chunks(id TEXT, source TEXT, domain TEXT, text TEXT, ext TEXT, folder TEXT, embedding BLOB)")
    c.execute("INSERT INTO rag_chunks VALUES ('c1','s','d','t','.py','f',?)", (np.ones(1024, np.float32).tobytes(),))
    c.commit()
    c.close()
    lus = []

    class _Espion(sqlite3.Connection):
        def execute(self, sql, *a):
            lus.append(sql)
            return super().execute(sql, *a)

    reel = sqlite3.connect

    def connect(path, *a, **k):
        return reel(path, *a, factory=_Espion, **{x: y for x, y in k.items() if x != "factory"})

    faux = types.SimpleNamespace(db_path=db, _sidecar_attente_faite=True,
                                 _sidecar_dense_actif=lambda: (False, "INJOIGNABLE (test)"))
    return faux, lus, connect


def test_sidecar_configure_mais_muet_ne_bat_pas_la_matrice(tmp_path, monkeypatch):
    monkeypatch.setenv("LAFORGE_VEC_SIDECAR_PORT", "8098")
    monkeypatch.delenv("LAFORGE_VEC_MATRICE_LOCALE", raising=False)
    faux, lus, connect = _faux_registre(tmp_path)
    monkeypatch.setattr(sqlite3, "connect", connect)
    out = ToolRegistry._load_dense_cache(faux)
    assert out["mat"].shape[0] == 0, "matrice locale batie alors qu'un sidecar est configure"
    assert not [s for s in lus if "embedding" in s.lower()], "rag_chunks balaye : %r" % lus


def test_derogation_explicite_garde_l_ancien_chemin(tmp_path, monkeypatch):
    monkeypatch.setenv("LAFORGE_VEC_SIDECAR_PORT", "8098")
    monkeypatch.setenv("LAFORGE_VEC_MATRICE_LOCALE", "1")
    faux, _lus, connect = _faux_registre(tmp_path)
    monkeypatch.setattr(sqlite3, "connect", connect)
    out = ToolRegistry._load_dense_cache(faux)
    assert out["mat"].shape == (1, 1024)

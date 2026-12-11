# -*- coding: utf-8 -*-
"""NR 21/11 (job_55c9ab85, revue deleguee a MISTRAL) :
1. sous contrat `aucun`, `_committer_pour_agent` rendait « commit executeur REFUSE » ; la voie harness posait alors
   ok=False + [COMMIT_REFUSE] AVANT `_classer_aucun_effet` -> `failed` malgre un REVIEW_OK complet.
2. la reaffectation a servi la revue a l'AUTEUR du lot revu (CLAUDE_HEADLESS_OAUTH, auteur de job_f117c0e5)."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for _p in (str(RACINE), str(RACINE / "tools"), str(RACINE / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_task_executor as T  # noqa: E402

CONTRAT_AUCUN = '[LIVRABLE_CONTRAT] {"livrable": {"type": "aucun", "chemins": []}}'
REVUE = "# Revue du lot job_f117c0e5\nRevue en lecture seule, intent REVIEW_OK.\n" + CONTRAT_AUCUN


def _db_memoire(monkeypatch, lignes):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, description TEXT, status TEXT)")
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?)", lignes)
    c.commit()
    monkeypatch.setattr(T, "_db", lambda: _Fermable(c))
    return c


class _Fermable:
    def __init__(self, c):
        self._c = c

    def __getattr__(self, n):
        return getattr(self._c, n)

    def close(self):
        pass


def test_defaut1_contrat_aucun_ne_refuse_pas_le_commit(monkeypatch, tmp_path):
    _db_memoire(monkeypatch, [("t1", "MISTRAL", REVUE, "running")])
    note = T._committer_pour_agent(str(tmp_path), "t1", "REVIEW_OK 5 constats", "CLAUDE_HEADLESS_OAUTH")
    assert note is None or "REFUSE" not in note


def test_defaut2_auteur_du_lot_exclu_de_la_revue(monkeypatch):
    _db_memoire(monkeypatch, [
        ("job_f117c0e5_1795297651_oauth_nkc_nb_cvt", "CLAUDE_HEADLESS_OAUTH", "code", "done"),
        ("job_55c9ab85_x", "MISTRAL", REVUE, "running"),
    ])
    assert "CLAUDE_HEADLESS_OAUTH" in T._auteurs_lot_revu(REVUE)


def test_defaut2_tache_non_revue_sans_exclusion(monkeypatch):
    _db_memoire(monkeypatch, [("job_f117c0e5_1", "CLAUDE_HEADLESS_OAUTH", "code", "done")])
    assert T._auteurs_lot_revu("Ecris un fichier pour job_f117c0e5") == set()

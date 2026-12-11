# -*- coding: utf-8 -*-
"""NR : le veilleur de tache distingue « bloquee par sa dependance » de « figee ».

Mesure du 19/11 a 19:22 : une tache pending dont la colonne depend_de citait job_1ee19dc3 (running, progress_at
frais) a ete declaree FIGEE. Une tache qui attend sa dependance n'est pas figee. Contrat :
  1. pending + dependance running fraiche -> pas de FIGEE, une ligne BLOQUEE_PAR_DEPENDANCE, on continue ;
  2. pending + dependance failed -> « dependance perdue » (evenement terminal) ;
  3. dependance illisible -> dit ILLISIBLE, rien de conclu ;
  4. pending sans dependance et sans progres depuis 15 min -> FIGEE (comportement actuel garde).
Horloge injectee, tasks.db temporaire, aucun service reel.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forge_job_watch_cli as W  # noqa: E402  -- import DUR

TACHE = "job_8e25e18a_test"
DEP = "job_1ee19dc3_test"


def _db(tmp_path, statut_tache="pending", depend=None, statut_dep="running", depend_brut=None):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT, result TEXT, progress_at TEXT, depend_de TEXT)")
    brut = depend_brut if depend_brut is not None else (json.dumps(depend) if depend else None)
    c.execute("INSERT INTO tasks VALUES (?, ?, '', NULL, ?)", (TACHE, statut_tache, brut))
    c.execute("INSERT INTO tasks VALUES (?, ?, '', 'p0', NULL)", (DEP, statut_dep))
    c.commit()
    c.close()
    return db


def _courir(db, pouls_dir, gel_s=900, max_s=3000, progresse=False):
    """Horloge simulee. `progresse` : le progress_at de la dependance avance a chaque tour."""
    t = [0.0]
    lignes = []
    tour = [0]

    def dormir(s):
        t[0] += s
        tour[0] += 1
        if progresse:
            c = sqlite3.connect(str(db))
            c.execute("UPDATE tasks SET progress_at=? WHERE id=?", ("p%d" % tour[0], DEP))
            c.commit()
            c.close()

    W.surveiller_tache(TACHE, gel_s=gel_s, max_s=max_s, intervalle=60, ecrire=lignes.append, db=db,
                       horloge=lambda: t[0], dormir=dormir, pouls_dir=pouls_dir)
    return lignes


def test_pending_attend_une_dependance_running_qui_progresse_sans_gel(tmp_path):
    db = _db(tmp_path, depend=[DEP], statut_dep="running")
    lignes = _courir(db, tmp_path / "hb", progresse=True, max_s=1200)
    assert not any("FIGEE" in l for l in lignes), lignes
    bloquees = [l for l in lignes if "BLOQUEE_PAR_DEPENDANCE" in l]
    assert len(bloquees) == 1, lignes
    assert "running" in bloquees[0] and "job_1ee19dc3" in bloquees[0], bloquees


def test_dependance_failed_est_un_evenement_terminal(tmp_path):
    db = _db(tmp_path, depend=[DEP], statut_dep="failed")
    lignes = _courir(db, tmp_path / "hb")
    assert any("dependance perdue" in l for l in lignes), lignes
    assert not any("FIGEE" in l for l in lignes), lignes


def test_dependance_illisible_est_dite_sans_conclure(tmp_path):
    db = _db(tmp_path, depend_brut="{pas une liste")
    lignes = _courir(db, tmp_path / "hb", max_s=600)
    assert any("ILLISIBLE" in l for l in lignes), lignes
    assert not any("FIGEE" in l for l in lignes), lignes


def test_pending_sans_dependance_sans_progres_reste_figee(tmp_path):
    db = _db(tmp_path, depend=None)
    lignes = _courir(db, tmp_path / "hb", gel_s=900, max_s=3000)
    assert any("FIGEE" in l for l in lignes), lignes
    assert not any("BLOQUEE_PAR_DEPENDANCE" in l for l in lignes), lignes


def test_dependance_running_sans_progres_depuis_seuil_est_un_gel_de_la_dependance(tmp_path):
    db = _db(tmp_path, depend=[DEP], statut_dep="running")
    lignes = _courir(db, tmp_path / "hb", gel_s=900, max_s=3000)
    assert any("FIGEE" in l and "job_1ee19dc3" in l for l in lignes), lignes

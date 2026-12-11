"""NR 29/11 : le veilleur --task restait MUET 30 min (D1, essais, H1) quand `_etat_tache` rendait None (base illisible
ou verrouillee > 3 s) : aucune ligne au depart, aucune par tour. UNKNOWN n'est pas du silence : l'ILLISIBLE se DIT."""
from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "tools"))

import forge_job_watch_cli as W  # noqa: E402


def _horloge():
    t = [1000.0]

    def h():
        t[0] += 1.0
        return t[0]
    return h


def test_statut_illisible_au_depart_est_dit(tmp_path):
    db = tmp_path / "tasks.db"
    db.write_bytes(b"ceci n'est pas une base sqlite")   # lecture -> exception -> None
    lignes = []
    W.surveiller_tache("job_illisible_0001", gel_s=10 ** 6, max_s=0, intervalle=0, ecrire=lignes.append,
                       db=str(db), horloge=_horloge(), dormir=lambda s: None, pouls_dir=str(tmp_path),
                       journaux_dir=str(tmp_path))
    assert any("ILLISIBLE" in l for l in lignes), lignes
    assert any("job_illisible_0001" in l and "ILLISIBLE" in l for l in lignes), lignes


def test_tache_lisible_inchangee(tmp_path):
    import sqlite3
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT, result TEXT, agent TEXT)")
    c.execute("INSERT INTO tasks VALUES ('job_ok_0001', 'running', '', 'X')")
    c.commit()
    c.close()
    lignes = []
    W.surveiller_tache("job_ok_0001", gel_s=10 ** 6, max_s=0, intervalle=0, ecrire=lignes.append, db=str(db),
                       horloge=_horloge(), dormir=lambda s: None, pouls_dir=str(tmp_path), journaux_dir=str(tmp_path))
    assert any("statut=running" in l for l in lignes), lignes
    assert not any("ILLISIBLE" in l and "depart" in l for l in lignes), lignes

"""NR G1-G3 (audit Option 4, decision owner 01/12) : sondes de FRAICHEUR des emetteurs anti-oubli.

Mesure : capture des tours muette 3 mois sans alerte (0 conversation.turn avant le 01/12, job_796849bb21a3),
intent_verifier fige 9 jours, census 53 h. `ligne_anti_oubli` rend UNE ligne seulement en cas d'alerte, vide si sain,
et dit ILLISIBLE plutot que se taire (une source muette ne prouve rien).
"""
import os
import sqlite3
import time
from datetime import datetime, timezone

import app.forge_introspect as fi

MAINTENANT = 1_800_000_000.0


def _iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _corps(tmp_path, age_tour_h=1.0, age_verif_h=1.0, age_census_h=1.0, tour=True):
    db = tmp_path / "m2m.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE agent_messages (id TEXT PRIMARY KEY, method TEXT, created_at TEXT)")
    con.execute("CREATE INDEX idx_agent_messages_method ON agent_messages(method)")
    if tour:
        con.execute("INSERT INTO agent_messages VALUES ('a', 'conversation.turn', ?)",
                    (_iso(MAINTENANT - age_tour_h * 3600),))
    con.commit()
    con.close()
    for rel, age in (("sandbox/demandes_verifiees.json", age_verif_h),
                     ("sandbox/workspace/organ_map_full.json", age_census_h)):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}", encoding="utf-8")
        t = MAINTENANT - age * 3600
        os.utime(p, (t, t))
    return db


def test_corps_sain_aucune_ligne(tmp_path):
    db = _corps(tmp_path)
    assert fi.ligne_anti_oubli(racine=tmp_path, maintenant=MAINTENANT, m2m_db=db) == ""


def test_capture_muette_24h_alerte(tmp_path):
    db = _corps(tmp_path, age_tour_h=30)
    ligne = fi.ligne_anti_oubli(racine=tmp_path, maintenant=MAINTENANT, m2m_db=db)
    assert ligne.startswith("[anti-oubli]") and "capture muette depuis 30 h" in ligne


def test_aucun_tour_jamais_alerte(tmp_path):
    db = _corps(tmp_path, tour=False)
    assert "AUCUN tour" in fi.ligne_anti_oubli(racine=tmp_path, maintenant=MAINTENANT, m2m_db=db)


def test_verifier_et_census_figes_alertent(tmp_path):
    db = _corps(tmp_path, age_verif_h=211, age_census_h=53)
    ligne = fi.ligne_anti_oubli(racine=tmp_path, maintenant=MAINTENANT, m2m_db=db)
    assert "intent_verifier fige depuis 211 h" in ligne and "census fige depuis 53 h" in ligne


def test_base_illisible_est_dite(tmp_path):
    _corps(tmp_path)
    ligne = fi.ligne_anti_oubli(racine=tmp_path, maintenant=MAINTENANT, m2m_db=tmp_path / "nulle_part" / "x.db")
    assert "capture ILLISIBLE" in ligne


def test_artefact_absent_est_dit(tmp_path):
    db = _corps(tmp_path)
    (tmp_path / "sandbox" / "workspace" / "organ_map_full.json").unlink()
    assert "census : artefact ABSENT" in fi.ligne_anti_oubli(racine=tmp_path, maintenant=MAINTENANT, m2m_db=db)

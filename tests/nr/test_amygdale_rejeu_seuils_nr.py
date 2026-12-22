# -*- coding: utf-8 -*-
"""NR : tools/forge_amygdala_rejeu.py rejoue les seuils en LECTURE SEULE."""
import importlib.util
import sqlite3
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
CHEMIN = RACINE / "tools" / "forge_amygdala_rejeu.py"


def _charger():
    spec = importlib.util.spec_from_file_location("forge_amygdala_rejeu", CHEMIN)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _base(tmp_path):
    p = tmp_path / "ce.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE forge_critical_events (id INTEGER PRIMARY KEY, ts REAL,"
              " kind TEXT, severity TEXT, payload TEXT, processed_at REAL)")
    c.execute("INSERT INTO forge_critical_events VALUES (1,1.0,'k','low','{}',5.0)")
    c.execute("INSERT INTO forge_critical_events VALUES (2,2.0,'k','low','{}',NULL)")
    c.commit()
    c.close()
    return p


def test_module_present():
    assert CHEMIN.is_file()


def test_connexion_lecture_seule(tmp_path):
    m = _charger()
    con = m.ouvrir_ro(_base(tmp_path))
    with pytest.raises(sqlite3.OperationalError):
        con.execute("UPDATE forge_critical_events SET kind='x'")


def test_cle_habituation_regle_locale(tmp_path):
    m = _charger()
    con = m.ouvrir_ro(_base(tmp_path))
    sans = {"HIGH", "CRITICAL"}
    assert m.cle_habituation_locale(con, "k", "low", 2, sans) == "k|low"
    assert m.cle_habituation_locale(con, "k", "high", 2, sans) is None
    # un incident non traite d'id inferieur coupe l'habituation
    assert m.cle_habituation_locale(con, "k", "low", 3, sans) is None


def test_percentile_et_fmt():
    m = _charger()
    assert m.percentile([], 0.9) is None
    assert m.fmt(None) == "ILLISIBLE"
    assert m.percentile([1.0], 0.5) == 1.0

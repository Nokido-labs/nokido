# -*- coding: utf-8 -*-
"""NR -- releve endocrinien en LECTURE SEULE : ce qui est EMIS, declare ou non, sans rien ecrire.

18/11 (B0 ChatGPT, contre-verifie job_eb47a9bc314d) : CORTISOL_EPISTEMIC est emis mais ni declare (DEFAULT_HALF_LIVES)
ni recu ; orphans() ne parcourt que les DECLAREES -> l'emis-non-declare lui echappait ; et aucun pair ne pouvait lire
niveau / source / age des hormones vivantes (« UNMEASURED »). Exigences : le releve part de la table vivante, marque
`declaree` et `recepteurs`, n'ecrit rien (mode=ro : ni PRAGMA ni schema), et une base illisible rend ILLISIBLE, jamais
une liste vide (UNKNOWN != NO).
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
import forge_endocrine as E  # noqa: E402

COLONNES = ("hormone TEXT PRIMARY KEY, level REAL, released_at TEXT, ttl_s INTEGER, half_life_s INTEGER, "
            "source TEXT, reason TEXT, episode_start TEXT, renew_count INTEGER")


def _base(tmp_path, lignes):
    db = tmp_path / "endocrine.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE endocrine_signals (%s)" % COLONNES)
    c.executemany("INSERT INTO endocrine_signals VALUES (?,?,?,?,?,?,?,?,?)", lignes)
    c.commit()
    c.close()
    return db


def test_l_emis_non_declare_est_visible_et_marque(tmp_path, monkeypatch):
    import datetime
    maintenant = datetime.datetime.now().isoformat()
    # Nom FICTIF : CORTISOL_EPISTEMIC, exemple d'origine, est declaree depuis B1c (18/11).
    fictive = "HORMONE_FICTIVE_NON_DECLAREE"
    declaree = next(iter(E.DEFAULT_HALF_LIVES))
    db = _base(tmp_path, [
        (fictive, 0.7, maintenant, 21600, 3600, "forge_test_emetteur", "lacune", maintenant, 0),
        (declaree, 0.5, maintenant, 3600, 600, "forge_test", "essai", maintenant, 0)])
    monkeypatch.setattr(E, "DB", db)
    avant = db.read_bytes()
    r = E.releve_lecture_seule()
    assert r["ok"] is True
    par_nom = {h["hormone"]: h for h in r["hormones"]}
    assert par_nom[fictive]["declaree"] is False and par_nom[fictive]["recepteurs"] == 0
    assert par_nom[declaree]["declaree"] is True
    assert 0.6 < par_nom[fictive]["niveau"] <= 0.7 and par_nom[fictive]["source"]
    assert fictive in r["emises_non_declarees"]
    assert db.read_bytes() == avant and not Path(str(db) + "-wal").exists()


def test_le_pair_lit_les_hormones_vivantes_par_etat_corps(tmp_path, monkeypatch):
    """B1a (owner 18/11, « mesurer d'abord ») : etat_corps du pair porte niveau / source / age, et l'emis-non-declare."""
    import datetime
    import importlib.util
    import json
    sys.path.insert(0, str(ROOT))
    from nokido_agent.app import forge_endocrine as EN
    maintenant = datetime.datetime.now().isoformat()
    db = _base(tmp_path, [("HORMONE_FICTIVE_NON_DECLAREE", 0.45, maintenant, 21600, 3600, "forge_epistemic_veille", "x",
                           maintenant, 0)])
    monkeypatch.setattr(EN, "DB", db)
    spec = importlib.util.spec_from_file_location("forge_pair_mcp_nr_hormones", ROOT / "tools" / "forge_pair_mcp.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    (tmp_path / "health_diagnostic.json").write_text(json.dumps({"score": 75, "confiance": 0.9, "gaps": []}),
                                                     encoding="utf-8")
    monkeypatch.setattr(m, "dossier_sandbox", lambda: tmp_path)
    r = m.lire_etat_corps()
    h = r["hormones"]
    assert r["ok"] is True and h["actives"][0]["hormone"] == "HORMONE_FICTIVE_NON_DECLAREE"
    assert h["actives"][0]["declaree"] is False and h["actives"][0]["source"] == "forge_epistemic_veille"
    assert "HORMONE_FICTIVE_NON_DECLAREE" in h["emises_non_declarees"]
    monkeypatch.setattr(EN, "DB", tmp_path / "absente.db")
    assert m.lire_etat_corps()["hormones"]["etat"] == "ILLISIBLE"


def test_base_illisible_rend_illisible_jamais_vide(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "DB", tmp_path / "absente.db")
    r = E.releve_lecture_seule()
    assert r["ok"] is False and r["etat"] == "ILLISIBLE" and "hormones" not in r
    assert not (tmp_path / "absente.db").exists()

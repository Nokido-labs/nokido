"""NR 18/11 : un Monitor `--delegations` (mode barriere par defaut, sans --de) est reste 30 min MUET alors que plusieurs
delegations ont rendu ou echoue. Cause : la barriere ne parle qu'a la fin d'un lot ENTIER, et sans --de le lot = les
dernieres taches de toute la base (autres agents en vol) -> condition quasi inaccessible, max_s 4800 > Monitor 1800.
Le silence n'est pas un succes : la premiere lecture en barriere ANNONCE ce qui est suivi (nombre, en vol, filtre).
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_job_watch_cli as W  # noqa: E402


def _base(tmp_path):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, agent TEXT, status TEXT, from_agent TEXT, created_at TEXT)")
    c.executemany("INSERT INTO tasks VALUES (?,?,?,?,?)", [
        ("job_a", "ANTIGRAVITY", "running", "OAUTH_x", "2026-11-18 18:00:00"),
        ("job_b", "OPENCODE_GLM", "done", "OAUTH_x", "2026-11-18 17:00:00"),
        ("job_c", "MISTRAL", "pending", "autre", "2026-11-18 16:00:00")])
    c.commit()
    c.close()
    return db


def _suivre(tmp_path, monkeypatch, **kw):
    lignes = []
    t = [1000.0]
    monkeypatch.setattr(W, "lire_pid_hub", lambda: None)
    W.suivre_delegations(db=_base(tmp_path), max_s=1, intervalle=1, ecrire=lignes.append,
                         horloge=lambda: t[0], dormir=lambda s: t.__setitem__(0, t[0] + 5),
                         etat_json=tmp_path / "etat.json", **kw)
    return lignes


def test_la_barriere_sans_de_annonce_son_piege(tmp_path, monkeypatch):
    lignes = _suivre(tmp_path, monkeypatch)
    assert lignes, "aucune ligne : silence illisible"
    premiere = lignes[0]
    assert "sans --de" in premiere.lower() and "3" in premiere and "en vol" in premiere.lower(), premiere
    assert "--flux" in premiere


def test_avec_de_le_contrat_une_seule_ligne_json_tient(tmp_path, monkeypatch):
    import json
    lignes = _suivre(tmp_path, monkeypatch, de="OAUTH_x")
    assert len(lignes) == 1, lignes
    json.loads(lignes[0])

"""NR 08/12 : une surface INSCRITE indisponible n'est jamais la cible d'une reaffectation, et une inscription SANS
echeance (DISABLED_BY_POLICY, levee = decision owner) vaut indisponible, jamais disponible.

Paye le 08/12 05:50 : apres le restart du superviseur, l'executeur OAuth a reaffecte 11 taches en attente vers
ANTIGRAVITY, exclu par l'owner jusqu'au 13/12 (plus de quota). Trois trous : (1) le filtre des cibles de `_reaffecter`
ne lisait pas `surface_est_indisponible` (seulement le message d'echec) ; (2) `surface_est_indisponible` comparait
`instant < float(jusqu_a or 0.0)` : `jusqu_a: null` (pause CLAUDE_HEADLESS du 26/11) lu comme DISPONIBLE ;
(3) l'exclusion d'AGY n'etait pas inscrite au registre.
"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as T  # noqa: E402


def _base(tmp_path, monkeypatch, desc="consigne:X.md@abc — taille: M", agent="CLAUDE_HEADLESS_OAUTH"):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, result TEXT, "
              "updated_at TEXT, reaffectations TEXT, classe TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t1', ?, 'pending', ?, NULL, NULL, NULL, NULL)", (agent, desc))
    c.commit(); c.close()
    monkeypatch.setattr(T, "_db", lambda: sqlite3.connect(db))
    monkeypatch.setattr(T, "_noter_indisponibilite", lambda *a, **k: None)
    monkeypatch.setattr(T, "marquer_surface_indisponible", lambda *a, **k: None)
    monkeypatch.setattr(T, "_candidat_eligible", lambda a, d=None, t=None: True)
    monkeypatch.setattr(T, "autoriser_essai_half_open", lambda a: (True, ""))
    monkeypatch.setattr(T, "_vers_moins_chargee", lambda conn, task, d, vers, vivants: vers)
    monkeypatch.setattr(T, "_preserver_rendu_delegue", lambda *a, **k: (None, "test"))
    monkeypatch.setattr(T, "_repli_gratuit_seul", lambda: False)
    return db


def _agent(db):
    c = sqlite3.connect(db)
    r = c.execute("SELECT agent, status FROM tasks WHERE id='t1'").fetchone()
    c.close()
    return r


def test_cible_inscrite_indisponible_jamais_choisie(tmp_path, monkeypatch):
    db = _base(tmp_path, monkeypatch)
    monkeypatch.setattr(T, "surface_est_indisponible",
                        lambda a, maintenant=None: "exclu owner" if a.upper() == "ANTIGRAVITY" else None)
    task = {"id": "t1", "agent": "CLAUDE_HEADLESS_OAUTH", "description": "consigne:X.md@abc — taille: M"}
    vers = T._reaffecter(task, "[refile] reclamation refusee", ordre=("ANTIGRAVITY", "MISTRAL"))
    assert vers == "MISTRAL"
    assert _agent(db)[0] == "MISTRAL"


def test_seule_cible_indisponible_la_tache_reste(tmp_path, monkeypatch):
    db = _base(tmp_path, monkeypatch)
    monkeypatch.setattr(T, "surface_est_indisponible", lambda a, maintenant=None: "exclu owner")
    task = {"id": "t1", "agent": "CLAUDE_HEADLESS_OAUTH", "description": "consigne:X.md@abc — taille: M"}
    assert T._reaffecter(task, "[refile] reclamation refusee", ordre=("ANTIGRAVITY",)) is None
    assert _agent(db) == ("CLAUDE_HEADLESS_OAUTH", "pending")


def test_inscription_sans_echeance_vaut_indisponible(monkeypatch):
    reg = {"CLAUDE_HEADLESS": {"marque": 1.0, "classe": "DISABLED_BY_POLICY", "jusqu_a": None,
                               "motif": "owner : pause API"}}
    monkeypatch.setattr(T, "_lire_indispo", lambda: reg)
    monkeypatch.setattr(T, "_registre_indispo_lisible", lambda: reg)
    monkeypatch.setattr(T, "_SURFACES_INDISPONIBLES", {})
    assert T.surface_est_indisponible("CLAUDE_HEADLESS", maintenant=2_000_000_000.0) == "owner : pause API"


def test_inscription_levee_ou_echue_redevient_disponible(monkeypatch):
    reg = {"X": {"marque": 1.0, "jusqu_a": 10.0, "motif": "quota"},
           "Y": {"marque": 1.0, "jusqu_a": None, "classe": "DISABLED_BY_POLICY", "motif": "pause", "levee": {"par": "owner"}}}
    monkeypatch.setattr(T, "_lire_indispo", lambda: reg)
    monkeypatch.setattr(T, "_registre_indispo_lisible", lambda: reg)
    monkeypatch.setattr(T, "_SURFACES_INDISPONIBLES", {})
    assert T.surface_est_indisponible("X", maintenant=100.0) is None
    assert T.surface_est_indisponible("Y", maintenant=100.0) is None


def test_pas_de_sonde_agy_quand_agy_est_exclu(monkeypatch):
    """05:57 : l'executeur AGY reveille a emis une sonde de sante pour une L en attente, alors qu'AGY est exclu."""
    creees = []
    monkeypatch.setattr(T, "_CREER_SONDE_AGY", lambda m: creees.append(m) or "sonde1")
    monkeypatch.setattr(T, "_SONDES_AGY", {})
    monkeypatch.setattr(T, "surface_est_indisponible",
                        lambda a, maintenant=None: "exclu owner" if a.upper() in ("ANTIGRAVITY", "AGY") else None)
    sid, motif = T._sonde_attente_L("gemini-x", duree_s=10_000.0, instant=1000.0)
    assert sid is None and creees == []
    assert motif and "exclu owner" in motif


def test_exclusion_agy_inscrite_au_registre_reel():
    import pytest
    chemin = Path(__file__).resolve().parents[2] / "sandbox" / "surfaces_indisponibles.json"
    if not chemin.exists():
        pytest.skip("registre runtime absent (worktree neuf / CI) : constat sur le poste seulement")
    reg = json.loads(chemin.read_text(encoding="utf-8"))
    e = reg.get("ANTIGRAVITY")
    assert isinstance(e, dict) and e.get("classe") == "DISABLED_BY_POLICY", e

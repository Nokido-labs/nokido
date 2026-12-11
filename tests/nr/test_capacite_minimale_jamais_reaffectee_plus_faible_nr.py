"""NR 29/11 (décision owner « oui pour le marqueur de capacité minimale ») : CAPACITE_MINIMALE — une tâche qui porte
ce marqueur n'est JAMAIS réaffectée vers une surface plus faible.

Payé le 29/11 : F2 (recherche take-home) réaffecté de CLAUDE_HEADLESS_OAUTH à ANTIGRAVITY gemini-3.8-flash-medium,
alors que la recherche take-home est réservée au modèle fort (livrables hallucinés mesurés le 28/11 en gratuit).
Contrat : une ligne `CAPACITE_MINIMALE <FORT|AGENT[,AGENT...]>` restreint le repli aux surfaces admises ; aucune
admise vivante -> la tâche reste chez son agent (jamais un repli à l'aveugle). Sans marqueur : comportement inchangé.
"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as T  # noqa: E402

DESC = ("consigne:CONSIGNE_F2_TAKEHOME_20261129.md@0123456789ab — taille: L\n"
        "CAPACITE_MINIMALE CLAUDE_HEADLESS_OAUTH, ANTIGRAVITY_GCP")
DESC_FORT = "consigne:X.md@abc — taille: L\nCAPACITE_MINIMALE FORT"
FAIBLES = ["ANTIGRAVITY", "OPENCODE_DEFAUT2"]


def _base(tmp_path, monkeypatch, desc):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, result TEXT, "
              "updated_at TEXT, reaffectations TEXT, classe TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t1', 'CLAUDE_HEADLESS_OAUTH', 'running', ?, NULL, NULL, NULL, NULL)", (desc,))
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


def _ligne(db):
    c = sqlite3.connect(db)
    r = c.execute("SELECT agent, status, reaffectations FROM tasks WHERE id='t1'").fetchone()
    c.close()
    return r


def test_marqueur_lu_liste_classe_et_absent():
    assert T._capacite_minimale(DESC) == {"CLAUDE_HEADLESS_OAUTH", "ANTIGRAVITY_GCP"}
    fort = T._capacite_minimale(DESC_FORT)
    # 01/12 : acces GCP coupe par l'owner (free tier termine) -> ANTIGRAVITY_GCP hors de FORT (NR test_coupure_gcp_nr).
    assert fort and "CLAUDE_HEADLESS_OAUTH" in fort and "ANTIGRAVITY_GCP" not in fort
    assert not (fort & set(FAIBLES))
    assert T._capacite_minimale("consigne:X.md@abc — taille: S") is None


def test_classe_inconnue_ferme_le_repli():
    """Classe illisible -> ensemble VIDE (aucune surface admise), jamais « pas de contrainte »."""
    assert T._capacite_minimale("CAPACITE_MINIMALE GENIALE") == set()


def test_repli_saute_les_faibles(tmp_path, monkeypatch):
    db = _base(tmp_path, monkeypatch, DESC)
    task = {"id": "t1", "agent": "CLAUDE_HEADLESS_OAUTH", "description": DESC}
    vers = T._reaffecter(task, "QUOTA EPUISE", ordre=FAIBLES + ["ANTIGRAVITY_GCP"])
    assert vers == "ANTIGRAVITY_GCP"
    agent, status, reaff = _ligne(db)
    assert agent == "ANTIGRAVITY_GCP" and status == "pending" and json.loads(reaff)[-1]["vers"] == "ANTIGRAVITY_GCP"


def test_aucune_surface_admise_reste_chez_son_agent(tmp_path, monkeypatch):
    db = _base(tmp_path, monkeypatch, DESC)
    task = {"id": "t1", "agent": "CLAUDE_HEADLESS_OAUTH", "description": DESC}
    assert T._reaffecter(task, "QUOTA EPUISE", ordre=FAIBLES) is None
    agent, status, reaff = _ligne(db)
    assert agent == "CLAUDE_HEADLESS_OAUTH" and status == "running" and not reaff


def test_sans_marqueur_comportement_inchange(tmp_path, monkeypatch):
    desc = "consigne:X.md@abc — taille: S"
    db = _base(tmp_path, monkeypatch, desc)
    task = {"id": "t1", "agent": "CLAUDE_HEADLESS_OAUTH", "description": desc}
    assert T._reaffecter(task, "QUOTA EPUISE", ordre=FAIBLES) == "ANTIGRAVITY"
    assert _ligne(db)[0] == "ANTIGRAVITY"

"""NR 29/11 (décision owner) : IDENTITY_BOUND_PROBE — une sonde d'une identité n'est JAMAIS réaffectée.

Payé deux fois le 29/11 : la sonde Mammouth (job_54fa06ce puis job_edcf720d) a été réaffectée par le coupe-circuit à
OPENCODE_DEFAUT2, qui a « réussi » à sa place : une exécution qui n'est pas une mesure de la cible. Contrat :
HALF_OPEN occupé -> BLOCKED_TARGET_BUSY ; OPEN -> NOT_MEASURED ; la cible a tourné et échoué -> MESURE_KO.
Jamais de réaffectation ; le résultat garde identité demandée, identité exécutante, état du coupe-circuit, verdict.
Le coupe-circuit lui-même n'est pas touché.
"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as T  # noqa: E402

DESC = ("consigne:CONSIGNE_SONDE_MAMMOUTH_1_20261129.md@3107dd5b07cb — taille: S\n"
        "IDENTITY_BOUND_PROBE MAMMOUTH_HEADLESS")


def _base(tmp_path, monkeypatch):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, status TEXT, description TEXT, result TEXT, "
              "updated_at TEXT, reaffectations TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t1', 'MAMMOUTH_HEADLESS', 'running', ?, NULL, NULL, NULL)", (DESC,))
    c.commit(); c.close()
    monkeypatch.setattr(T, "_db", lambda: sqlite3.connect(db))
    notes = []
    monkeypatch.setattr(T, "_noter_indisponibilite", lambda *a, **k: notes.append(("noter", a[0])))
    monkeypatch.setattr(T, "marquer_surface_indisponible", lambda *a, **k: notes.append(("marquer", a[0])))
    return db, notes


def _ligne(db):
    c = sqlite3.connect(db)
    r = c.execute("SELECT agent, status, result, reaffectations FROM tasks WHERE id='t1'").fetchone()
    c.close()
    return r


def test_marqueur_lu_et_absent_sans_marqueur():
    assert T._sonde_identite(DESC) == "MAMMOUTH_HEADLESS"
    assert T._sonde_identite("consigne:X.md@abc — taille: S") is None


def test_half_open_occupe_bloque_sans_reaffecter(tmp_path, monkeypatch):
    db, notes = _base(tmp_path, monkeypatch)
    task = {"id": "t1", "agent": "MAMMOUTH_HEADLESS", "description": DESC}
    motif = "MAMMOUTH_HEADLESS coupe-circuit (essai en cours (HALF_OPEN verrouille) pour MAMMOUTH_HEADLESS)"
    assert T._reaffecter(task, motif) is None
    agent, status, result, reaff = _ligne(db)
    r = json.loads(result)
    assert agent == "MAMMOUTH_HEADLESS" and status == "failed" and not reaff
    assert r["verdict_mesure"] == "BLOCKED_TARGET_BUSY" and r["etat_coupe_circuit"] == "HALF_OPEN"
    assert r["identite_demandee"] == "MAMMOUTH_HEADLESS" and r["identite_executante"] is None
    assert notes == []   # une cible occupée n'est pas une panne de la cible


def test_coupe_circuit_ouvert_non_mesure(tmp_path, monkeypatch):
    db, notes = _base(tmp_path, monkeypatch)
    task = {"id": "t1", "agent": "MAMMOUTH_HEADLESS", "description": DESC}
    assert T._reaffecter(task, "MAMMOUTH_HEADLESS coupe-circuit OPEN (3 echecs)") is None
    r = json.loads(_ligne(db)[2])
    assert r["verdict_mesure"] == "NOT_MEASURED" and r["etat_coupe_circuit"] == "OPEN" and notes == []


def test_cible_a_tourne_et_echoue_mesure_ko(tmp_path, monkeypatch):
    db, notes = _base(tmp_path, monkeypatch)
    task = {"id": "t1", "agent": "MAMMOUTH_HEADLESS", "description": DESC}
    motif = "[RIEN PRODUIT] (RIEN_PRODUIT) contrat livrable commit : 0 commit produit"
    assert T._reaffecter(task, motif) is None
    agent, status, result, reaff = _ligne(db)
    r = json.loads(result)
    assert agent == "MAMMOUTH_HEADLESS" and status == "failed" and not reaff
    assert r["verdict_mesure"] == "MESURE_KO" and r["identite_executante"] == "MAMMOUTH_HEADLESS"
    assert ("noter", "MAMMOUTH_HEADLESS") in notes   # l'échec réel de la cible reste connu du corps
    assert r["niveau"] == "APPLICATIF" and r["cause"]


def test_silence_acp_est_un_ko_de_transport(tmp_path, monkeypatch):
    """Cas réel job_edcf720d : Mammouth a tourné puis s'est tu 300 s -> MESURE_KO de TRANSPORT, pas de capacité."""
    db, notes = _base(tmp_path, monkeypatch)
    task = {"id": "t1", "agent": "MAMMOUTH_HEADLESS", "description": DESC}
    rendu = ("[couple google/gemini-3.5-flash-lite] erreur ACP Mammouth (SilenceACP): silence de l'agent depuis 300 s "
             "(veille 300 s, attente id=4)")
    assert T._reaffecter(task, "NON LIVRE apres delegation (echec sans livraison)", rendu=rendu) is None
    r = json.loads(_ligne(db)[2])
    assert r["verdict_mesure"] == "MESURE_KO" and r["niveau"] == "TRANSPORT"

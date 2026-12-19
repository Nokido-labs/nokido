"""NR 16/12 : la reaffectation de SURFACE respecte la capacite exigee par la tache.

Paye le 16/12 : l'assemblage SQL (contrat `tests_verts`, job_469c858b) echoue chez AGY puis
`_choisir_reaffectation_surface` le reaffecte au premier executeur DISPONIBLE de `previol_delegation()` : MISTRAL,
dont le shell est REFUSE (`_MANQUES_PROUVES`, Vibe « Tool execution denied by approval policy ») -- il ne peut pas
jouer le NR que le contrat exige ; ERR_INTERNAL sans diff. Le routage par capacite (`surface_capable`, 3/11)
existait, mais ce chemin ne le lisait pas, et un contrat `tests_verts` n'etait pas traduit en exigence `shell`.
"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import forge_task_executor as T  # noqa: E402

ORDRE = {"MISTRAL": {"etat": "DISPONIBLE"}, "CODEX": {"etat": "DISPONIBLE"}}


def _contrat(type_):
    return "[LIVRABLE_CONTRAT] " + json.dumps({"type": type_, "chemins": ["tests/nr/test_x_nr.py"]})


def _base(tmp_path, monkeypatch, desc, agent="OPENCODE_GPTOSS"):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, agent TEXT, description TEXT)")
    c.execute("INSERT INTO tasks VALUES ('t1', ?, ?)", (agent, desc))
    c.commit()
    c.close()
    monkeypatch.setattr(T, "_db", lambda: sqlite3.connect(db))
    monkeypatch.setattr(T, "previol_delegation", lambda: dict(ORDRE))
    monkeypatch.setattr(T, "surface_est_indisponible", lambda a, maintenant=None: None)


def test_contrat_tests_verts_ecarte_surface_sans_shell(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, "consigne:X.md@abc — taille: M\n" + _contrat("tests_verts"))
    r = T._choisir_reaffectation_surface("t1")
    assert r["vers"] == "CODEX"
    assert "MISTRAL" in r["essayes"]


def test_exigence_shell_declaree_ecarte_surface_sans_shell(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, "exigences: shell\nconsigne:X.md@abc — taille: S")
    assert T._choisir_reaffectation_surface("t1")["vers"] == "CODEX"


def test_contrat_fichier_garde_le_premier_disponible(tmp_path, monkeypatch):
    """Negatif : sans exigence de shell, rien ne change (UNKNOWN != NO : seul un manque PROUVE ecarte)."""
    _base(tmp_path, monkeypatch, "consigne:X.md@abc — taille: M\n" + _contrat("fichier"))
    assert T._choisir_reaffectation_surface("t1")["vers"] == "MISTRAL"


def test_aucune_surface_capable_rien_choisi(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch, "consigne:X.md@abc — taille: M\n" + _contrat("tests_verts"))
    monkeypatch.setattr(T, "previol_delegation", lambda: {"MISTRAL": {"etat": "DISPONIBLE"}})
    r = T._choisir_reaffectation_surface("t1")
    assert r["vers"] is None and "MISTRAL" in r["essayes"]

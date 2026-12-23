# -*- coding: utf-8 -*-
"""NR DELEG-REAFF-002 : une tache `superseded` ne livre plus (executeur : aucun commit ; merge gate : REFUSE)."""
import importlib
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "app"), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _base(tmp_path, status, remplacee_par=None):
    f = tmp_path / "tasks.db"
    c = sqlite3.connect(str(f))
    c.execute("CREATE TABLE tasks (id TEXT, status TEXT, remplacee_par TEXT, description TEXT, result TEXT,"
              " attempt INTEGER, updated_at TEXT)")
    c.execute("INSERT INTO tasks (id, status, remplacee_par, description) VALUES ('t1', ?, ?, '')",
              (status, remplacee_par))
    c.commit()
    c.close()
    return f


def _executeur(monkeypatch, f):
    m = importlib.import_module("forge_task_executor")

    def _db():
        c = sqlite3.connect(str(f))
        c.row_factory = sqlite3.Row
        return c
    monkeypatch.setattr(m, "_db", _db)
    return m


def test_executeur_superseded_ne_committe_pas(tmp_path, monkeypatch):
    m = _executeur(monkeypatch, _base(tmp_path, "superseded", "t2"))
    assert m._committer_pour_agent(str(tmp_path), "t1", "fait", "codex") is None
    assert m._remplacante_de("t1") == "t2"


def test_executeur_superseded_ne_rend_pas_done(tmp_path, monkeypatch):
    f = _base(tmp_path, "superseded", "t2")
    m = _executeur(monkeypatch, f)
    m._mark_done(m._db(), "t1", "ok", True)
    c = sqlite3.connect(str(f))
    assert c.execute("SELECT status FROM tasks WHERE id='t1'").fetchone()[0] == "superseded"


def test_executeur_tache_normale_inchangee(tmp_path, monkeypatch):
    m = _executeur(monkeypatch, _base(tmp_path, "running"))
    assert m._remplacante_de("t1") is None


class _Enfant:
    def __init__(self):
        self.tue = False

    def kill(self):
        self.tue = True


def _executeur_en_vol(tmp_path, monkeypatch, f):
    m = _executeur(monkeypatch, f)
    monkeypatch.setattr(m, "_RACINE_DEPOT", tmp_path)
    monkeypatch.delenv("LAFORGE_JOURNAL_TACHES_DIR", raising=False)  # le journal lu est tmp_path/sandbox
    rsi =importlib.import_module("forge_rsi_adaptateur_routage")
    monkeypatch.setattr(rsi, "consigner_verdict", lambda *a, **k: (False, "hors essai (test)"))
    appels = []
    monkeypatch.setattr(m, "enregistrer_echec_executeur", lambda a, d="", **k: appels.append(("echec", a)))
    monkeypatch.setattr(m, "enregistrer_succes_executeur", lambda a: appels.append(("succes", a)))
    return m, appels


def test_executeur_deja_en_cours_s_arrete_sur_superseded(tmp_path, monkeypatch):
    """DELEG-REAFF-002, cas EN COURS : la tache passe `superseded` pendant la delegation -> la session est coupee,
    aucun commit, statut inchange, et la fin est constatee par le journal CHAINE (verdict SUPERSEDED, disjoncteur
    intact : la supersession ne condamne pas l'executant)."""
    import json
    f = _base(tmp_path, "running")
    m, appels = _executeur_en_vol(tmp_path, monkeypatch, f)
    enfant = _Enfant()
    assert m._couper_si_remplacee("t1", enfants=[enfant]) == 0 and not enfant.tue  # pas encore remplacee
    c = sqlite3.connect(str(f))
    c.execute("UPDATE tasks SET status='superseded', remplacee_par='t2' WHERE id='t1'")
    c.commit()
    c.close()
    assert m._couper_si_remplacee("t1", enfants=[enfant]) == 1 and enfant.tue
    assert m._committer_pour_agent(str(tmp_path), "t1", "fait", "codex") is None
    v, s = m._fin_de_voie("t1", "CODEX", False, "[RIEN PRODUIT] commits produits : 0", "coupee")
    assert (v, s) == ("SUPERSEDED", "NEUTRE") and appels == []
    j = tmp_path / "sandbox" / "journal_taches.jsonl"
    ev = json.loads(j.read_text(encoding="utf-8").splitlines()[-1])
    assert ev["type"] == "fin" and ev["task_id"] == "t1" and ev["verdict_mission"] == "SUPERSEDED"
    assert sqlite3.connect(str(f)).execute("SELECT status FROM tasks WHERE id='t1'").fetchone()[0] == "superseded"


def test_executeur_en_cours_non_remplacee_continue(tmp_path, monkeypatch):
    m, _appels = _executeur_en_vol(tmp_path, monkeypatch, _base(tmp_path, "running"))
    enfant = _Enfant()
    assert m._couper_si_remplacee("t1", enfants=[enfant]) == 0 and not enfant.tue
    v, _s = m._fin_de_voie("t1", "CODEX", True, "commits produits : 1 (a..b) ; fichiers non commites : 0", "")
    assert v == "SUCCESS"


def _gate(monkeypatch, f, message):
    g = importlib.import_module("forge_merge_gate")
    monkeypatch.setattr(g, "TASKS_DB", f)

    def faux(args, cwd=None, **_kw):
        if args[:2] == ["show", "-s"]:
            return 0, message, ""
        if "--name-only" in args:
            return 0, "app/a.py", ""
        return 0, "", ""
    monkeypatch.setattr(g, "_git", faux)
    return g


def test_merge_gate_refuse_sha_d_une_tache_superseded(tmp_path, monkeypatch):
    g = _gate(monkeypatch, _base(tmp_path, "superseded", "t2"), "feat\n\nTache t1, executee par x")
    r = g.reconcilier("abc", ["app/a.py"], apply=True, root=tmp_path)
    assert r["decision"] == "REFUSE" and "t2" in r["motif"] and not r["applique"]


def test_merge_gate_tache_normale_inchangee(tmp_path, monkeypatch):
    g = _gate(monkeypatch, _base(tmp_path, "completed"), "feat\n\nTache t1, executee par x")
    r = g.reconcilier("abc", ["app/a.py"], apply=False, root=tmp_path)
    assert r["decision"].startswith("DRY-RUN")


def test_merge_gate_tache_introuvable_inchangee_mais_dite(tmp_path, monkeypatch):
    g = _gate(monkeypatch, _base(tmp_path, "completed"), "feat\n\nTache zz, executee par x")
    r = g.reconcilier("abc", ["app/a.py"], apply=False, root=tmp_path)
    assert r["decision"].startswith("DRY-RUN") and "task not found" in r["note_tache"]

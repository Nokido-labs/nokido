# -*- coding: utf-8 -*-
"""NR 09/12 : cloture propre des delegations en echec, par le chemin reel `_clore_delegation`."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "app", ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
try:
    from nokido_agent.app import forge_mcp_registry as MR
    from nokido_agent.tools import forge_task_executor as TE
except ImportError:
    import forge_mcp_registry as MR  # type: ignore[no-redef]
    import forge_task_executor as TE  # type: ignore[no-redef]

RIEN = "[RIEN PRODUIT] (RIEN_PRODUIT) ni commit ni fichier | "


def _init(tmp_path, monkeypatch, dispo=None):
    (tmp_path / "sandbox").mkdir(parents=True, exist_ok=True)
    MR.ToolRegistry._task_db(SimpleNamespace(root=tmp_path)).close()
    db = tmp_path / "sandbox" / "tasks.db"
    monkeypatch.setattr(TE, "TASKS_DB", db)
    monkeypatch.setattr(TE, "_publier_tache", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_hub_call", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_manifester_livraison", lambda *a, **k: [])
    monkeypatch.setattr(TE, "_tenter_relance_apres_red", lambda *a, **k: None)
    monkeypatch.setattr(TE, "surface_est_indisponible", lambda *a, **k: None)
    monkeypatch.setattr(TE, "previol_delegation", lambda *a, **k: dispo or {})
    creees = []
    monkeypatch.setattr(TE, "_CREER_TACHE_SUITE_RED",
                        lambda agent, desc, contrat, token: creees.append((agent, desc)) or "neuve_1")
    c = sqlite3.connect(str(db))
    c.execute("INSERT INTO tasks (id, description, agent, status) VALUES ('t1', 'consigne X', 'MAMMOUTH_HEADLESS', 'running')")
    c.commit()
    c.close()
    return db, creees


def _ligne(db):
    c = sqlite3.connect(str(db))
    c.row_factory = sqlite3.Row
    r = c.execute("SELECT * FROM tasks WHERE id='t1'").fetchone()
    c.close()
    return r


def test_deja_couvert_avec_preuve_est_done(tmp_path, monkeypatch):
    db, _ = _init(tmp_path, monkeypatch)
    TE._clore_delegation("t1", "tok", False,
                         RIEN + 'DEJA_COUVERT : NR tests/nr/test_postal_nr.py vert, symbole `envoyer_courrier` existe\n'
                         '{"intent":"OK_DONE"}', "OK_DONE")
    r = _ligne(db)
    assert r["status"] == "completed" and r["result_code"] == "DEJA_COUVERT"


def test_deja_couvert_sans_preuve_reste_echec(tmp_path, monkeypatch):
    db, _ = _init(tmp_path, monkeypatch)
    TE._clore_delegation("t1", "tok", False, RIEN + "DEJA_COUVERT, rien a faire", "OK_DONE")
    assert _ligne(db)["status"] == "failed"


def test_surface_reaffectee_vers_disponible(tmp_path, monkeypatch):
    db, creees = _init(tmp_path, monkeypatch, {
        "ANTIGRAVITY": {"etat": "DISPONIBLE"}, "MAMMOUTH_HEADLESS": {"etat": "DISPONIBLE"},
        "OPENCODE_GLM": {"etat": "INDISPONIBLE"}, "CODEX": {"etat": "DISPONIBLE"}})
    TE._clore_delegation("t1", "tok", False, "SilenceACP : silence de l'agent depuis 300 s", "ERR_INTERNAL")
    r = _ligne(db)
    assert r["status"] == "failed"            # l'echec reste compte tel quel (essai RSI)
    assert creees and creees[0][0] == "CODEX"  # jamais AGY, jamais l'origine
    assert "consigne X" in creees[0][1] and "REAFFECTATION_SURFACE" in creees[0][1]
    assert r["remplacee_par"] == "neuve_1"


def test_surface_sans_disponible_failed_cause_surface(tmp_path, monkeypatch):
    db, creees = _init(tmp_path, monkeypatch, {"ANTIGRAVITY": {"etat": "DISPONIBLE"},
                                               "OPENCODE_GLM": {"etat": "INDISPONIBLE"}})
    TE._clore_delegation("t1", "tok", False, "HTTP 402 credit epuise", "ERR_INTERNAL")
    r = _ligne(db)
    assert not creees and r["status"] == "failed" and r["cause_echec"] == "SURFACE"
    assert "OPENCODE_GLM" in r["result"]


def test_surface_deja_reaffectee_pas_de_seconde(tmp_path, monkeypatch):
    db, creees = _init(tmp_path, monkeypatch, {"CODEX": {"etat": "DISPONIBLE"}})
    c = sqlite3.connect(str(db))
    c.execute("UPDATE tasks SET description='[REAFFECTATION_SURFACE de=a vers=b]\nx' WHERE id='t1'")
    c.commit()
    c.close()
    TE._clore_delegation("t1", "tok", False, "HTTP 429 too many", "ERR_INTERNAL")
    assert not creees


def test_contenu_failed_sans_relance(tmp_path, monkeypatch):
    db, creees = _init(tmp_path, monkeypatch, {"CODEX": {"etat": "DISPONIBLE"}})
    TE._clore_delegation("t1", "tok", False, RIEN + "FAILED tests/x.py::t assertion error", "ERR_INTERNAL")
    r = _ligne(db)
    assert r["status"] == "failed" and r["cause_echec"] and not creees

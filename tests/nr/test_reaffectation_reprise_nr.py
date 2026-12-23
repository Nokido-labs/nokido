# -*- coding: utf-8 -*-
"""NR 15/12 (owner : « ça repart à zéro sans le pointeur vers les travaux précédents ») : par le chemin réel
`_clore_delegation`.

Cas payé : la règle 7 confiée à AGY a rendu 2 commits (NR + code, 12/13 verts) ; le 13e test était rouge sur un
`FileNotFoundError` de chemin temporaire pytest. `_est_echec_surface` a pris ce mot pour une panne de SURFACE
(binaire absent) et a réaffecté la tâche à OpenCode, avec la consigne d'origine SEULE : travail refait de zéro,
charge machine inutile.

1. un NR rouge au rejeu est un échec de CONTENU, même si son message contient FileNotFoundError : pas de
   réaffectation de surface ;
2. contrôle NÉGATIF : un vrai binaire absent reste une panne de surface, réaffectée ;
3. une réaffectation après des commits porte les travaux précédents (plage de commits + verdict) : reprise,
   jamais un départ de zéro.
"""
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

NR_ROUGE = ("[effet observe] commits produits : 2 (6e02b4f87..c1c499793) ; fichiers non commites : 0 ; "
            "[NR_ROUGE_AU_COMMIT_VERT] NR apportes rouges au rejeu : 1/13 en echec : "
            "tests/nr/test_x_nr.py::test_table -> FileNotFoundError: [Errno 2] No such file or directory: "
            "'pytest-of-x/pytest-1/test_table0/README.md'")


def _init(tmp_path, monkeypatch, dispo):
    (tmp_path / "sandbox").mkdir(parents=True, exist_ok=True)
    MR.ToolRegistry._task_db(SimpleNamespace(root=tmp_path)).close()
    db = tmp_path / "sandbox" / "tasks.db"
    monkeypatch.setattr(TE, "TASKS_DB", db)
    monkeypatch.setattr(TE, "_publier_tache", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_hub_call", lambda *a, **k: None)
    monkeypatch.setattr(TE, "_manifester_livraison", lambda *a, **k: [])
    monkeypatch.setattr(TE, "_tenter_relance_apres_red", lambda *a, **k: None)
    monkeypatch.setattr(TE, "surface_est_indisponible", lambda *a, **k: None)
    monkeypatch.setattr(TE, "previol_delegation", lambda *a, **k: dispo)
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


def test_nr_rouge_au_rejeu_n_est_pas_une_panne_de_surface(tmp_path, monkeypatch):
    db, creees = _init(tmp_path, monkeypatch, {"CODEX": {"etat": "DISPONIBLE"}})
    TE._clore_delegation("t1", "tok", False, NR_ROUGE, "ERR_INTERNAL")
    r = _ligne(db)
    assert not creees, "un NR rouge (contenu) a declenche une reaffectation de surface : %r" % creees
    assert r["status"] == "failed"
    assert r["cause_echec"] != "SURFACE"


def test_echec_surface_reconnait_le_marqueur_nr_rouge():
    assert TE._est_echec_surface(NR_ROUGE) is False


def test_binaire_absent_reste_une_panne_de_surface(tmp_path, monkeypatch):
    db, creees = _init(tmp_path, monkeypatch, {"CODEX": {"etat": "DISPONIBLE"}})
    TE._clore_delegation("t1", "tok", False, "FileNotFoundError: binaire introuvable : agy", "ERR_INTERNAL")
    assert creees and creees[0][0] == "CODEX"


def test_reaffectation_porte_les_travaux_precedents(tmp_path, monkeypatch):
    db, creees = _init(tmp_path, monkeypatch, {"CODEX": {"etat": "DISPONIBLE"}})
    TE._clore_delegation("t1", "tok", False,
                         "[effet observe] commits produits : 2 (aaa1111..bbb2222) ; fichiers non commites : 0 ; "
                         "HTTP 429 too many requests", "ERR_INTERNAL")
    assert creees, "la panne de surface (429) doit rester reaffectee"
    desc = creees[0][1]
    assert "consigne X" in desc
    assert "TRAVAUX_PRECEDENTS" in desc and "aaa1111..bbb2222" in desc, desc
    assert "reprendre" in desc.lower()


def test_reaffectation_sans_commit_ne_fabrique_pas_de_pointeur(tmp_path, monkeypatch):
    db, creees = _init(tmp_path, monkeypatch, {"CODEX": {"etat": "DISPONIBLE"}})
    TE._clore_delegation("t1", "tok", False, "SilenceACP : silence de l'agent depuis 300 s", "ERR_INTERNAL")
    assert creees and "TRAVAUX_PRECEDENTS" not in creees[0][1]

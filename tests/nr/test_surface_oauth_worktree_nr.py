"""NR 18/11 (decision owner) : un client OAuth d'executeur delegue (Codex : OAUTH_nkc_QcRy..., mesure job_a1bb4295)
est rattache a sa surface par une TABLE (sandbox/surfaces_oauth.json, hors depot : jamais d'identifiant en dur ni
public). Lue SEULEMENT sous l'en-tete LaForge-Provenance TASK_EXECUTOR : la session interactive de l'owner est
inchangee. Avant : REFUS (jamais PARTAGE) ; apres : WORKTREE de SA tache.
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import forge_worktree as W  # noqa: E402

TACHE = "job_a1bb4295_1795017236_oauth_nkc_nb_cvt_need_clarify"
CLIENT = "OAUTH_nkc_TestClientCodex"


def _monde(tmp_path, table):
    db = tmp_path / "tasks.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE tasks (id TEXT, status TEXT, agent TEXT)")
    c.execute("INSERT INTO tasks VALUES (?, 'running', 'CODEX')", (TACHE,))
    c.commit()
    c.close()
    wt_root = tmp_path / "wts"
    wt = wt_root / "taches" / ("codex_%s" % W.court_tache(TACHE))
    (wt / ".git").mkdir(parents=True)
    f = tmp_path / "surfaces_oauth.json"
    if table is not None:
        f.write_text(json.dumps(table), encoding="utf-8")
    return db, wt_root, wt, f


def test_client_oauth_rattache_ecrit_dans_le_worktree_de_sa_tache(tmp_path, monkeypatch):
    db, wt_root, wt, f = _monde(tmp_path, {CLIENT: "CODEX_HEADLESS"})
    monkeypatch.setattr(W, "SURFACES_OAUTH", f)
    r = W.cible_ecriture(CLIENT, "TASK_EXECUTOR", wt_root, db, tache=W.court_tache(TACHE))
    assert r["cible"] == "WORKTREE", r
    assert Path(r["racine"]) == wt


def test_client_oauth_inconnu_reste_refuse(tmp_path, monkeypatch):
    db, wt_root, _, f = _monde(tmp_path, {"OAUTH_nkc_Autre": "CODEX_HEADLESS"})
    monkeypatch.setattr(W, "SURFACES_OAUTH", f)
    r = W.cible_ecriture(CLIENT, "TASK_EXECUTOR", wt_root, db, tache=W.court_tache(TACHE))
    assert r["cible"] == "REFUS", r


def test_table_absente_ou_illisible_reste_refuse(tmp_path, monkeypatch):
    db, wt_root, _, f = _monde(tmp_path, None)
    monkeypatch.setattr(W, "SURFACES_OAUTH", f)
    assert W.cible_ecriture(CLIENT, "TASK_EXECUTOR", wt_root, db)["cible"] == "REFUS"
    f.write_text("{pas du json", encoding="utf-8")
    assert W.cible_ecriture(CLIENT, "TASK_EXECUTOR", wt_root, db)["cible"] == "REFUS"


def test_sans_en_tete_executeur_la_table_n_est_pas_lue(tmp_path, monkeypatch):
    db, wt_root, _, f = _monde(tmp_path, {CLIENT: "CODEX_HEADLESS"})
    monkeypatch.setattr(W, "SURFACES_OAUTH", f)
    assert W.cible_ecriture(CLIENT, "", wt_root, db)["cible"] == "PARTAGE"


def test_table_ne_nomme_qu_un_executeur_declare(tmp_path, monkeypatch):
    db, wt_root, _, f = _monde(tmp_path, {CLIENT: "OWNER"})
    monkeypatch.setattr(W, "SURFACES_OAUTH", f)
    assert W.cible_ecriture(CLIENT, "TASK_EXECUTOR", wt_root, db)["cible"] == "REFUS"

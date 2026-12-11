"""NR -- « lier sans rapatrier » pour les DEPOTS (owner 17/11 : « ca fait gonfler V inutilement ! »).

Un depot de veille devient UNE fiche (lien, README resume, arborescence) ; ses fichiers deja ingeres sont DESACTIVES
(active=0, superseded_by, sortis de rag_chunks_fts), jamais supprimes. Plage EXACTE `github:<slug>/` : desactiver
nautobot/nautobot ne touche pas nautobot/nautobot-app-device-onboarding (piege mesure le 17/11 sur un prefixe sans /).
Chemin reel : main() avec fetch et l'ecrivain factices ; desactivation sur une base en memoire au schema FTS5 externe.
"""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FICHIERS = [("README.md", "# Nautobot\n\nNautobot is a Network Source of Truth. " * 30),
            ("nautobot/core/models.py", "class X: pass\n" * 50), ("docs/index.md", "doc " * 300)]


def _m():
    spec = importlib.util.spec_from_file_location("nr_repo_fiche", ROOT / "tools" / "forge_ingest_github_repo.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_fiche_depot_courte_avec_lien_readme_et_arborescence():
    f = _m().fiche_depot("nautobot/nautobot", FICHIERS)
    assert f.startswith("lien: https://github.com/nautobot/nautobot")
    assert "Network Source of Truth" in f and "nautobot/" in f and "docs/" in f
    assert len(f) < 1500


def test_main_indexe_une_seule_fiche_par_defaut(monkeypatch):
    m = _m()
    vu = {}
    monkeypatch.setattr(m, "fetch", lambda *a, **k: vu.update(noms_seuls=k.get("noms_seuls")) or (list(FICHIERS), {"retenus": 3}))
    monkeypatch.setattr(m, "index", lambda fichiers, slug, domain: vu.update(fichiers=fichiers) or {"inserted": 1})
    monkeypatch.setattr(m, "desactiver_fichiers_du_depot", lambda slug, garder: vu.update(garder=garder) or 0)
    monkeypatch.setattr(m, "contenu_actif_du_depot", lambda slug, garder: False)  # 30/11 : pas de base reelle
    monkeypatch.setattr("sys.argv", ["x", "--url", "https://github.com/nautobot/nautobot"])
    assert m.main() == 0
    assert len(vu["fichiers"]) == 1 and vu["fichiers"][0][0] == m.FICHE_NOM
    assert vu["garder"] == {"github:nautobot/nautobot/%s" % m.FICHE_NOM}
    assert vu["noms_seuls"] is True  # dify (17/11) : la fiche ne doit pas lire 20 M de contenu


def test_integral_garde_tous_les_fichiers(monkeypatch):
    m = _m()
    vu = {}
    monkeypatch.setattr(m, "fetch", lambda *a, **k: (list(FICHIERS), {"retenus": 3}))
    monkeypatch.setattr(m, "index", lambda fichiers, slug, domain: vu.update(fichiers=fichiers) or {})
    monkeypatch.setattr("sys.argv", ["x", "--url", "https://github.com/nautobot/nautobot", "--integral"])
    assert m.main() == 0
    assert len(vu["fichiers"]) == 3


def test_desactivation_plage_exacte_rien_supprime():
    m = _m()
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, active INTEGER DEFAULT 1,"
              " superseded_by TEXT)")
    c.execute("CREATE VIRTUAL TABLE rag_chunks_fts USING fts5(text, source, domain, content='rag_chunks', content_rowid='rowid')")
    lignes = [("a", "github:nautobot/nautobot/README.md"), ("b", "github:nautobot/nautobot/x.py"),
              ("f", "github:nautobot/nautobot/%s" % m.FICHE_NOM), ("z", "github:nautobot/nautobot-app-device-onboarding/y.py")]
    for cid, src in lignes:
        c.execute("INSERT INTO rag_chunks (id, source, text, domain) VALUES (?, ?, ?, 'sdk_gitingest')", (cid, src, "texte " + cid))
        c.execute("INSERT INTO rag_chunks_fts (rowid, text, source, domain) SELECT rowid, text, source, domain FROM rag_chunks WHERE id=?", (cid,))
    n = m.desactiver_fichiers_du_depot("nautobot/nautobot", {"github:nautobot/nautobot/%s" % m.FICHE_NOM}, conn=c)
    assert n == 2
    etat = dict(c.execute("SELECT id, active FROM rag_chunks"))
    assert etat == {"a": 0, "b": 0, "f": 1, "z": 1}
    assert c.execute("SELECT count(*) FROM rag_chunks").fetchone()[0] == 4

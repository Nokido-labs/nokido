"""NR 19/11 : une page de docset est decoupee UNE fois, quel que soit le nombre de symboles qui y pointent.

Mesure : chaque symbole du docSet.dsidx relisait la page ENTIERE (l'ancre `#` est retiree) et la redecoupait, en collant
`[type] symbole` en tete avant de couper en tranches fixes. La page Go `simd/archsimd` (des centaines de symboles) est
ainsi entree des centaines de fois : copies exactes quand deux noms ont la meme longueur, fenetres decalees de quelques
caracteres sinon. Recherche reelle « archsimd Int16x16 Abs » : 5 resultats sur 5 = la meme page (job_95d64f8e939a :
groupes de 69 et 95 copies). Choix owner 19/11 : corriger l'ingestion.
"""
from __future__ import annotations

import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import forge_docset_ingest as fdi  # noqa: E402

PAGE = "<html><body><h1>simd</h1>" + "".join(
    "<h2>func %s</h2><p>%s</p>" % (n, ("Description longue de %s. " % n) * 12) for n in ("Abs", "Add", "Sub")
) + "</body></html>"


def _docset(tmp_path) -> Path:
    racine = tmp_path / "docsets" / "Faux.docset" / "Contents" / "Resources"
    (racine / "Documents").mkdir(parents=True)
    (racine / "Documents" / "page.html").write_text(PAGE, encoding="utf-8")
    con = sqlite3.connect(racine / "docSet.dsidx")
    con.execute("CREATE TABLE searchIndex (id INTEGER PRIMARY KEY, name TEXT, type TEXT, path TEXT)")
    for n in ("simd", "simd.Int16x16.Abs", "simd.Int16x16.Add", "simd.Int16x16.Sub"):
        con.execute("INSERT INTO searchIndex(name, type, path) VALUES (?,?,?)", (n, "Method", "page.html#" + n))
    con.commit()
    con.close()
    return tmp_path / "docsets"


def _base(tmp_path) -> Path:
    db = tmp_path / "rag.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, ingested_at TEXT)")
    con.commit()
    con.close()
    return db


def _ingerer(tmp_path, monkeypatch) -> tuple:
    monkeypatch.setattr(fdi, "DOCSETS_DIR", _docset(tmp_path))
    db = _base(tmp_path)
    monkeypatch.setattr(fdi, "DB", db)
    monkeypatch.setattr(fdi, "ProcessPoolExecutor", ThreadPoolExecutor)  # meme contrat, sans sous-processus
    import nokido_agent.app.forge_lane_admission as adm

    monkeypatch.setattr(adm, "admit", lambda *a, **k: {"admit": True})
    monkeypatch.setattr(adm, "release", lambda *a, **k: None)
    res = fdi.ingest("Faux", max_workers=1)
    con = sqlite3.connect(db)
    lignes = con.execute("SELECT source, text FROM rag_chunks").fetchall()
    con.close()
    return res, lignes


def test_la_page_n_est_decoupee_qu_une_fois(tmp_path, monkeypatch):
    res, lignes = _ingerer(tmp_path, monkeypatch)
    assert res.get("pages") == 1, res
    assert res.get("symbols") == 4, res
    textes = [t for _, t in lignes]
    for n in ("Abs", "Add", "Sub"):
        porteurs = [t for t in textes if "Description longue de %s." % n in t]
        assert len(porteurs) == 1, "la section %s est entree %d fois" % (n, len(porteurs))


def test_aucune_tete_par_symbole_ne_decale_les_tranches(tmp_path, monkeypatch):
    _res, lignes = _ingerer(tmp_path, monkeypatch)
    assert len({s for s, _ in lignes}) == 1, "une page = une source, pas une par symbole"
    assert all("simd.Int16x16." not in t.split("\n", 1)[0] for _, t in lignes), "la tete porte encore un symbole"


def test_deux_pages_distinctes_restent_deux(tmp_path, monkeypatch):
    racine = _docset(tmp_path) / "Faux.docset" / "Contents" / "Resources"
    (racine / "Documents" / "autre.html").write_text(PAGE.replace("simd", "autre"), encoding="utf-8")
    con = sqlite3.connect(racine / "docSet.dsidx")
    con.execute("INSERT INTO searchIndex(name, type, path) VALUES (?,?,?)", ("autre", "Package", "autre.html"))
    con.commit()
    con.close()
    monkeypatch.setattr(fdi, "DOCSETS_DIR", tmp_path / "docsets")
    db = _base(tmp_path)
    monkeypatch.setattr(fdi, "DB", db)
    monkeypatch.setattr(fdi, "ProcessPoolExecutor", ThreadPoolExecutor)
    import nokido_agent.app.forge_lane_admission as adm

    monkeypatch.setattr(adm, "admit", lambda *a, **k: {"admit": True})
    monkeypatch.setattr(adm, "release", lambda *a, **k: None)
    res = fdi.ingest("Faux", max_workers=1)
    assert res.get("pages") == 2, res

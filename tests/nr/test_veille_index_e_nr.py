"""NR -- les dumps de veille vivent sur E: avec LEUR index plein texte ; V: n'en garde qu'une fiche par depot.

Owner 17/11 : « tu peux pas simplement les linker dans la base sans les rapatrier ? ca fait gonfler V inutilement ! » ;
choix : dumps de E: indexes SUR E:. Gardes : le dump le plus filtre gagne (v3 > src_v1 > v1), depots refuses (KeePass)
jamais indexes, index absent = ILLISIBLE (jamais « 0 resultat »), fiche dans V: puis fragments du dump DESACTIVES (rien
supprime). Chemin reel : construire / chercher / fiches_et_desactivation sur des dossiers et des bases temporaires.
"""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEP = "=" * 80


def _m():
    spec = importlib.util.spec_from_file_location("nr_index_e", ROOT / "tools" / "forge_veille_index_e.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _dump(dossier: Path, nom: str, repo: str, corps: str):
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / ("gitingest_veille_%s.txt" % nom)).write_text(
        "%s/_PROVENANCE\nrepo: https://github.com/%s\n%s\n%s/README.md\n%s\n%s\n%s/src/x.py\ndef f(): return 1\n"
        % (nom, repo, SEP, nom, corps, SEP, nom), encoding="utf-8")


def _dossiers(tmp_path):
    v3, v1 = tmp_path / "v3", tmp_path / "v1"
    _dump(v3, "napalm_napalm", "napalm-automation/napalm", "Network Automation and Programmability Abstraction Layer")
    _dump(v1, "napalm_napalm", "napalm-automation/napalm", "ANCIENNE version non filtree")
    _dump(v1, "scubajorgen_keepassdecrypt", "scubajorgen/KeepassDecrypt", "decrypt keepass")
    return [v3, v1]


def test_construire_puis_chercher(tmp_path):
    m = _m()
    index = tmp_path / "idx.db"
    rapport = m.construire(index, _dossiers(tmp_path))
    assert rapport["depots"] == 1 and "scubajorgen_keepassdecrypt" in rapport["refuses"]
    hits = m.chercher("Abstraction Layer", index=index)
    assert hits and hits[0]["depot"] == "napalm_napalm" and hits[0]["url"] == "https://github.com/napalm-automation/napalm"
    assert not m.chercher("ANCIENNE", index=index)          # v3 (filtre) prime sur v1


def test_index_absent_est_illisible(tmp_path):
    r = _m().chercher("quoi", index=tmp_path / "absent.db")
    assert isinstance(r, dict) and r["etat"] == "ILLISIBLE"


def test_fiche_dans_v_puis_desactivation_du_dump(tmp_path):
    m = _m()
    index = tmp_path / "idx.db"
    m.construire(index, _dossiers(tmp_path))
    v = sqlite3.connect(":memory:")
    v.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, created_at TEXT,"
              " active INTEGER DEFAULT 1, superseded_by TEXT)")
    v.execute("CREATE VIRTUAL TABLE rag_chunks_fts USING fts5(text, source, domain, content='rag_chunks', content_rowid='rowid')")
    v.execute("CREATE TABLE rag_fts (chunk_id TEXT, text TEXT, source TEXT, domain TEXT)")
    for i, src in enumerate(["gitingest_veille_napalm_napalm.txt#section0", "gitingest_veille_napalm_napalm.txt#section1",
                             "gitingest_veille_napalm_napalmx.txt#section0"]):
        v.execute("INSERT INTO rag_chunks (id, source, text, domain) VALUES (?, ?, 'x', 'sdk_gitingest')", (str(i), src))
        # comme les triggers de prod : chaque ligne est indexee (un 'delete' FTS d'une ligne jamais indexee corrompt)
        v.execute("INSERT INTO rag_chunks_fts (rowid, text, source, domain) "
                  "SELECT rowid, text, source, domain FROM rag_chunks WHERE id = ?", (str(i),))
    r = m.fiches_et_desactivation(index=index, conn=v)
    assert r["fiches"] == 1 and r["desactives"] == 2
    fiche = v.execute("SELECT text, domain FROM rag_chunks WHERE source = 'veille_e:napalm_napalm'").fetchone()
    assert fiche[0].startswith("lien: https://github.com/napalm-automation/napalm") and fiche[1] == "veille"
    assert dict(v.execute("SELECT id, active FROM rag_chunks WHERE id IN ('0','1','2')")) == {"0": 0, "1": 0, "2": 1}

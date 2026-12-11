# -*- coding: utf-8 -*-
"""NR -- « lier sans rapatrier » (owner 17/11 : « tu peux pas simplement les linker dans la base sans les rapatrier ?
ca fait gonfler V inutilement ! »). Hors liste blanche (claude_docs, claude_code_docs, mcp_docs, fastmcp_docs), une page
de doc devient UNE fiche-lien (URL, titre, resume court) ; le contenu se lit a la demande. Une page deja ingeree en
integral est remplacee par sa fiche (retirer_versions_anterieures desactive l'ancien, rien n'est supprime).
Chemin reel : ingerer() et main() telles quelles ; reseau et base remplaces (base en memoire).
"""
import importlib.util
import io
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPS = ("# Guide des collections\n\n" + "Une phrase de documentation suffisamment longue pour la page. " * 120).encode()


class _Base:
    def __init__(self):
        self.c = sqlite3.connect(":memory:")
        self.c.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, domain TEXT, created_at TEXT)")
        self.c.execute("CREATE TABLE rag_fts (chunk_id TEXT, text TEXT, source TEXT, domain TEXT)")

    def execute(self, *a):
        return self.c.execute(*a)

    def commit(self):
        self.c.commit()

    def close(self):
        pass


class _Reponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _module(monkeypatch):
    spec = importlib.util.spec_from_file_location("nr_fiche_lien", ROOT / "tools" / "forge_ingest_llms_txt.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    base = _Base()
    monkeypatch.setattr(m, "open_writer", lambda timeout=60.0: base)
    monkeypatch.setattr(m.urllib.request, "urlopen", lambda *a, **k: _Reponse(CORPS))
    return m, base


def test_fiche_lien_un_seul_fragment_court_par_page(monkeypatch):
    m, base = _module(monkeypatch)
    m.ingerer([("p", "https://qdrant.tech/documentation/collections.md")], "qdrant_docs", pause=0, timeout=5, fiche=True)
    lignes = base.c.execute("SELECT text FROM rag_chunks").fetchall()
    assert len(lignes) == 1
    texte = lignes[0][0]
    assert texte.startswith("lien: https://qdrant.tech/documentation/collections.md")
    assert "Guide des collections" in texte and len(texte) < 800


def test_integral_decoupe_toute_la_page(monkeypatch):
    m, base = _module(monkeypatch)
    m.ingerer([("p", "https://code.claude.com/docs/en/hooks.md")], "claude_code_docs", pause=0, timeout=5, fiche=False)
    assert base.c.execute("SELECT count(*) FROM rag_chunks").fetchone()[0] > 1


def _mode_choisi(m, monkeypatch, *argv):
    vu = {}
    monkeypatch.setattr(m, "ingerer", lambda pages, domain, *a, **k: vu.update(k) or {"pages_ok": 0})
    monkeypatch.setattr("sys.argv", ["forge_ingest_llms_txt.py", "--urls", "https://x.test/a.md", "--sans-navigateur"] + list(argv))
    m.main()
    return vu.get("fiche")


def test_main_fiche_par_defaut_hors_liste_blanche(monkeypatch):
    m, _b = _module(monkeypatch)
    assert _mode_choisi(m, monkeypatch, "--domain", "qdrant_docs") is True
    assert _mode_choisi(m, monkeypatch, "--domain", "claude_code_docs") is False
    assert _mode_choisi(m, monkeypatch, "--domain", "qdrant_docs", "--integral") is False

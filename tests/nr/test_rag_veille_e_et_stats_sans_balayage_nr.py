"""NR 17/11 : `rag search` du hub complete par l'index de veille E: (marque tiers, coupable, ILLISIBLE si E: absent,
jamais un silence), sur les DEUX retours (dense et repli bm25) ; `rag stats` ne balaie plus rag_chunks."""
import re
import sqlite3
from pathlib import Path

from nokido_agent.app.forge_mcp_registry import ToolRegistry
from nokido_agent.app.forge_prompt_guard import MARQUE_TIERS
from nokido_agent.tools import forge_veille_index_e as vie

_SRC = (Path(__file__).resolve().parents[2] / "app" / "forge_mcp_registry.py").read_text(encoding="utf-8")


def _index(tmp_path):
    p = tmp_path / "veille.db"
    c = sqlite3.connect(str(p))
    c.execute("CREATE VIRTUAL TABLE veille_fts USING fts5(depot UNINDEXED, chemin UNINDEXED, texte)")
    c.execute("CREATE TABLE depots (nom TEXT PRIMARY KEY, url TEXT, dump TEXT, taille INTEGER, mtime REAL, "
              "fichiers INTEGER, indexe_le REAL)")
    c.execute("INSERT INTO veille_fts VALUES('acme_outil','README.md','le module napalm automatise le reseau')")
    c.execute("INSERT INTO depots VALUES('acme_outil','https://github.com/acme/outil','',1,0,1,0)")
    c.commit()
    c.close()
    return p


def test_complement_coupe_par_env(monkeypatch):
    monkeypatch.setenv("NOKIDO_RAG_VEILLE_E", "0")
    assert ToolRegistry._complement_veille_e(None, "napalm") == ""


def test_e_absent_dit_illisible(tmp_path, monkeypatch):
    vrai = vie.chercher
    monkeypatch.setattr(vie, "chercher", lambda q, limit=3, delai_s=None: vrai(q, limit, tmp_path / "absent.db", delai_s))
    assert "ILLISIBLE" in ToolRegistry._complement_veille_e(None, "napalm")


def test_extrait_marque_tiers(tmp_path, monkeypatch):
    p, vrai = _index(tmp_path), vie.chercher
    monkeypatch.setattr(vie, "chercher", lambda q, limit=3, delai_s=None: vrai(q, limit, p, delai_s))
    out = ToolRegistry._complement_veille_e(None, "napalm reseau")
    assert "[acme_outil]" in out and MARQUE_TIERS in out and "github.com/acme/outil" in out


def test_branche_sur_les_deux_retours():
    assert "return _res + await _aio.to_thread(self._complement_veille_e, topic)" in _SRC
    assert "return _res_bm25 + await _aio.to_thread(self._complement_veille_e, topic)" in _SRC


def test_stats_sans_balayage():
    bloc = _SRC[_SRC.index('if action == "stats":'):_SRC.index('if action == "ingest":')]
    bloc = "\n".join(l for l in bloc.splitlines() if not l.strip().startswith("#"))  # le commentaire CITE l'ancien SQL
    assert not re.search(r"COUNT\(\*\)|GROUP BY", bloc), bloc
    assert "sqlite_stat1" in bloc

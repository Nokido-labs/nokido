# -*- coding: utf-8 -*-
"""NR 06/12 : le temoin de passage de l'archivage des conversations (logs/conv_indexer_dernier.json) restait fige au
23/11 alors que la passe nocturne tournait chaque nuit. Cause : une source (OpenCode, la derniere) levait une
exception ; sous pythonw stderr vaut None, la trace etait perdue, le processus mourait AVANT ecrire_dernier_passage.
Contrat : (1) index_all isole chaque source -- un echec rend {"ok": False, "error": ...} sans tuer les autres ;
(2) passe_et_temoin ecrit le temoin MEME si la passe leve, avec l'erreur nommee."""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "app"))
import forge_conv_indexer as I  # noqa: E402

SOURCES = ("index_claude_sessions", "index_gemini_sessions", "index_agy_sessions", "index_desktop_sessions",
           "index_gemini_web_sessions", "index_codex_sessions", "index_opencode_sessions")


def _sources_ok(monkeypatch, panne=None):
    for nom in SOURCES:
        if nom == panne:
            def _leve(*a, **k):
                raise RuntimeError("base opencode illisible")
            monkeypatch.setattr(I, nom, _leve)
        else:
            monkeypatch.setattr(I, nom, lambda *a, **k: {"ok": True, "inserted": 2})


def test_une_source_en_panne_ne_tue_pas_les_autres(monkeypatch):
    _sources_ok(monkeypatch, panne="index_opencode_sessions")
    r = I.index_all()
    assert r["opencode"]["ok"] is False
    assert "base opencode illisible" in r["opencode"]["error"]
    assert r["claude"]["ok"] is True and r["codex"]["ok"] is True
    assert r["total_inserted"] == 12


def test_le_temoin_est_ecrit_meme_si_la_passe_leve(monkeypatch, tmp_path):
    def _crash():
        raise RuntimeError("passe morte")
    monkeypatch.setattr(I, "index_all", _crash)
    chemin = tmp_path / "dernier.json"
    r = I.passe_et_temoin(incremental=False, chemin=chemin)
    assert r["ok"] is False and "passe morte" in r["error"]
    d = json.loads(chemin.read_text(encoding="utf-8"))
    assert d["resultat"]["ok"] is False and "passe morte" in d["resultat"]["error"]


def test_le_temoin_est_ecrit_sur_une_passe_normale(monkeypatch, tmp_path):
    _sources_ok(monkeypatch)
    chemin = tmp_path / "dernier.json"
    I.passe_et_temoin(incremental=False, chemin=chemin)
    assert json.loads(chemin.read_text(encoding="utf-8"))["resultat"]["total_inserted"] == 14

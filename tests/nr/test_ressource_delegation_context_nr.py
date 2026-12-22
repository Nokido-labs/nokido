"""NR DLG-010/011/012 (16/12) : ressource nokido://body/delegation-context. Point d'entree reel : lire() du registre
de ressources MCP (pas de lecture de source). Les autorites (previol, essai) sont injectees par monkeypatch."""
from __future__ import annotations

import json

from app import forge_mcp_ressources as RES

URI = RES.URI_DELEGATION


def _lire(q):
    r = RES.lire(URI + "?" + q, 1)
    assert r is not None
    return json.loads(r["contents"][0]["text"])


def _essai(monkeypatch):
    monkeypatch.setattr(RES, "_essai_de", lambda: {"id": "rsi_v2", "classe": "moderee",
                                                   "bras": ("OPENCODE_GLM", "OPENCODE_GPTOSS")})


def test_ressource_au_catalogue_ring1():
    assert URI in {r["uri"] for r in RES.lister(1)["resources"]}
    assert RES.lire(URI, 9) is None


def test_agent_hors_quota_indisponible_avec_motif_et_provenance(monkeypatch):
    _essai(monkeypatch)
    monkeypatch.setattr(RES, "_previol_de", lambda a: {"etat": "INDISPONIBLE", "motif": "hors quota (census local)"})
    f = _lire("agent=ANTIGRAVITY&mode=OWNER_DIRECTED&classe=moderee")
    c = f["candidats"][0]
    assert c["agent"] == "ANTIGRAVITY" and c["etat"] == "INDISPONIBLE" and "quota" in c["motif"]
    assert "_previol_agent" in c["provenance"] and isinstance(c["age_mesure_s"], float)
    assert f["decision_admissible"]["decision"].startswith("REFUS")


def test_source_muette_illisible_jamais_disponible(monkeypatch):
    _essai(monkeypatch)
    monkeypatch.setattr(RES, "_previol_de", lambda a: {"etat": "???"})
    f = _lire("agent=CODEX&mode=OPTIMIZE&classe=moderee")
    assert all(c["etat"] == "ILLISIBLE" for c in f["candidats"])
    monkeypatch.setattr(RES, "_essai_de", lambda: None)
    f = _lire("agent=CODEX&mode=OPTIMIZE&classe=moderee")
    assert f["essai_rsi"]["etat"] == "ILLISIBLE" and f["essai_rsi"]["applicable"] is False


def test_owner_directed_essai_non_applicable(monkeypatch):
    _essai(monkeypatch)
    monkeypatch.setattr(RES, "_previol_de", lambda a: {"etat": "DISPONIBLE", "motif": "ok"})
    f = _lire("agent=ANTIGRAVITY&mode=OWNER_DIRECTED&classe=moderee")
    assert f["mode"] == "OWNER_DIRECTED" and f["essai_rsi"]["applicable"] is False
    assert "OWNER_DIRECTED" in f["essai_rsi"]["pourquoi"]
    assert f["decision_admissible"]["decision"] == "ASSIGNER ANTIGRAVITY"


def test_optimize_bras_hors_quota_essai_non_applicable(monkeypatch):
    _essai(monkeypatch)
    monkeypatch.setattr(RES, "_previol_de", lambda a: {"etat": "INDISPONIBLE", "motif": "quota"}
                        if a == "OPENCODE_GLM" else {"etat": "DISPONIBLE", "motif": "ok"})
    f = _lire("agent=ANTIGRAVITY&mode=OPTIMIZE&classe=moderee")
    assert f["essai_rsi"]["applicable"] is False and "OPENCODE_GLM" in f["essai_rsi"]["pourquoi"]
    assert {c["agent"] for c in f["candidats"]} == {"ANTIGRAVITY", "OPENCODE_GLM", "OPENCODE_GPTOSS"}

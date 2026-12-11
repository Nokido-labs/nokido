"""NR (21/11) -- Les collages ChatGPT web de l'owner alimentent le registre des demandes.

Extension de `tools/forge_intent_verifier.py` (aucun module parallele, aucune requete SCAN de `rag_chunks`) :
1. Les tours `[humain]` (`conv_claude_m`, `forge_conv_exports`) entrent dans `_tours_owner()`.
2. Le texte colle (`<pasted_content>` ou collage ChatGPT structure) est distingue du texte tape.
3. Un collage ChatGPT web contenant une recommandation (sans commentaire d'ordre de l'owner) produit une entree
   PISTE distincte d'une demande, avec provenance (`origine=collage_chatgpt_web`, session, horodatage, extrait),
   inscrite en zone `demandes_owner`.
4. Aucune requete sur `rag_chunks` ne fait de SCAN (EXPLAIN QUERY PLAN + `+active`).
"""
# pylint: disable=wrong-import-position,protected-access,import-error
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import forge_intent_verifier as V  # noqa: E402
from nokido_agent.tools import forge_intent_miner as M  # noqa: E402

_COLLAGE_RECO = (
    "<pasted_content id=\"c91a\">\n"
    "Ton diagnostic est coherent : le glomurph sature la file des zyrgons.\n\n"
    "**Ma recommandation :**\n"
    "1. Ajouter un verrou bornant le debit des zyrgons dans le blargometre.\n"
    "2. Il faut isoler le flux des krakens avant toute relance du cron.\n"
    "</pasted_content id=\"c91a\">"
)
_COLLAGE_MULTIPART_0 = (
    "[humain] 2026-11-21\n"
    "<pasted_content id=\"mp42\">\n"
    "Oui. C'est une excellente piste d'architecture pour le tromblon.\n\n"
    "### 1. Constat\n"
    "Le flux actuel du tromblon manque de tampon.\n"
)
_COLLAGE_MULTIPART_1 = (
    "[humain] 2026-11-21\n"
    "### Ma recommandation pour le tromblon\n"
    "On pourrait deployer un tampon circulaire borne pour les flibustiers.\n"
    "</pasted_content id=\"mp42\">"
)
_BRUIT_PS = (
    "[humain] 2026-11-21\n"
    "<pasted_content id=\"ps01\">\n"
    "PowerShell 7.6.10\n"
    "PS %NOKIDO_WORKSPACE%> pytest -q tests/nr\n"
    "**Ma recommandation :**\n"
    "Il faut ignorer ce bruit de terminal PowerShell.\n"
    "</pasted_content id=\"ps01\">"
)
_COLLAGE_GEMINI = (
    "[humain] 2026-11-21\n"
    "gemini web suggere :\n\n"
    "<pasted_content id=\"gem1\">\n"
    "Ton diagnostic est valide. **Ma recommandation :** ajouter un palier sur le plopometre.\n"
    "</pasted_content id=\"gem1\">"
)


def _creer_base(tmp_path, lignes, avec_index=True, avec_active=True):
    db = tmp_path / "embeddings.db"
    con = sqlite3.connect(db)
    if avec_active:
        con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, "
                    "created_at INTEGER, active INTEGER DEFAULT 1)")
    else:
        con.execute("CREATE TABLE rag_chunks (id TEXT PRIMARY KEY, source TEXT, text TEXT, created_at INTEGER)")
    if avec_index:
        con.execute("CREATE INDEX idx_rag_source ON rag_chunks(source)")
    for row in lignes:
        if avec_active and len(row) == 4:
            con.execute("INSERT INTO rag_chunks VALUES (?,?,?,?,1)", row)
        else:
            con.execute("INSERT INTO rag_chunks VALUES (" + ",".join("?" * len(row)) + ")", row)
    con.commit()
    con.close()
    return db


def test_collage_chatgpt_avec_recommandation_produit_piste_avec_provenance(tmp_path, monkeypatch):
    """NR rouge : un tour [humain] avec un collage ChatGPT contenant une recommandation (sans commentaire owner)
    produit une entree PISTE avec provenance `collage_chatgpt_web`, session, horodatage et extrait, inscrite
    en zone `demandes_owner`, distincte d'une demande."""
    sid = "sess-gpt-001"
    ts = 1795225505
    db = _creer_base(tmp_path, [
        ("c1", f"conv_claude_m/{sid}/aaa111bbb222", f"[humain] 2026-11-21\n{_COLLAGE_RECO}", ts),
        ("c2", f"conv_claude_m/{sid}/ccc333ddd444.0", _COLLAGE_MULTIPART_0, ts),
        ("c3", f"conv_claude_m/{sid}/ccc333ddd444.1", _COLLAGE_MULTIPART_1, ts),
        ("c4", f"conv_claude_m/{sid}/eee555fff666", _BRUIT_PS, ts),
        ("c5", f"conv_claude_m/{sid}/ggg777hhh888", _COLLAGE_GEMINI, ts),
    ])
    monkeypatch.setattr(M, "RAG_DB", str(db))

    ens = V._enonces()
    pistes_gpt = [e for e in ens if e.get("origine") == "collage_chatgpt_web"]
    assert pistes_gpt, f"aucune entree collage_chatgpt_web extraite : {ens}"

    # Une recommandation ChatGPT collee sans commentaire owner est une PISTE, jamais une demande.
    textes_pistes = [e["texte"].lower() for e in pistes_gpt if e.get("nature") == "piste"]
    assert any("zyrgons" in t or "krakens" in t or "tampon circulaire" in t for t in textes_pistes), pistes_gpt
    assert all(e.get("nature") == "piste" for e in pistes_gpt if "krakens" in e["texte"].lower()), pistes_gpt

    # Provenance complete obligatoire sur chaque entree du collage ChatGPT.
    for e in pistes_gpt:
        assert e.get("session") == sid, e
        assert e.get("horodatage"), e
        assert e.get("extrait"), e

    # Le bruit terminal PowerShell et l'attribution explicite `gemini web` sont ecartes des collages ChatGPT.
    assert not any("powershell" in e["texte"].lower() or "plopometre" in e["texte"].lower() for e in pistes_gpt)

    # Ecriture en zone demandes_owner avec provenance et distinction PISTE vs DEMANDE.
    ecrits = []
    monkeypatch.setattr(V, "_enonces_captures", lambda: [])
    monkeypatch.setattr(V, "_index", lambda: ({}, 100))
    monkeypatch.setattr(V, "_suivis_ssot", lambda: [])
    monkeypatch.setattr(
        V, "_ecrire_fait",
        lambda zone, fact, **kw: ecrits.append((zone, kw.get("key"), kw.get("category"), fact)) or {"ok": True},
    )
    monkeypatch.setattr(V, "REGISTRE", tmp_path / "registre.json")
    monkeypatch.setattr(sys, "argv", ["forge_intent_verifier.py", "--registre"])
    assert V.main() == 0

    faits_gpt = [item for item in ecrits if "origine=collage_chatgpt_web" in item[3]]
    assert faits_gpt, ecrits
    assert any(
        zone == "demandes_owner"
        and cat == "piste_owner"
        and "[PISTE]" in fact
        and f"session={sid}" in fact
        and "horodatage=" in fact
        and "extrait=" in fact
        for zone, _cle, cat, fact in faits_gpt
    ), faits_gpt


def test_aucune_requete_ne_fait_de_scan_de_rag_chunks(tmp_path, monkeypatch):
    """Second NR : sans idx_rag_source, _enonces() refuse avec RuntimeError SCAN ; avec idx_rag_source,
    chaque requete passe EXPLAIN QUERY PLAN sans SCAN rag_chunks et respecte active=1."""
    (tmp_path / "no_idx").mkdir(exist_ok=True)
    db_sans_idx = _creer_base(tmp_path / "no_idx", [
        ("c1", "conv_claude_m/s1/abc", f"[humain] 2026-11-21\n{_COLLAGE_RECO}", 1795225505),
    ], avec_index=False)
    monkeypatch.setattr(M, "RAG_DB", str(db_sans_idx))
    with pytest.raises(RuntimeError) as exc:
        V._enonces()
    assert "SCAN" in str(exc.value)

    # Avec index : verifie que les fragments geles (active=0) sont exclus et qu'aucun SCAN n'est execute.
    (tmp_path / "with_idx").mkdir(exist_ok=True)
    db_idx = _creer_base(tmp_path / "with_idx", [
        ("a1", "conv_claude_m/s1/actif", "[humain] 2026-11-21\nIl faut activer le snorblax actif.", 1795225505, 1),
        ("a0", "conv_claude/s1/gele", "[user] Il faut ignorer le snorblax gele.", 1795225505, 0),
    ], avec_index=True)
    monkeypatch.setattr(M, "RAG_DB", str(db_idx))
    textes = [e["texte"] for e in V._enonces()]
    assert any("snorblax actif" in t for t in textes), textes
    assert not any("snorblax gele" in t for t in textes), textes


def test_capture_directe_avec_collage_chatgpt_web_preserve_provenance(tmp_path, monkeypatch):
    """Un collage ChatGPT capture en direct dans agent_messages suit la meme regle et garde sa provenance."""
    db = tmp_path / "m2m.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE agent_messages (id TEXT, from_agent TEXT, to_agent TEXT, correlation_id TEXT, "
                "method TEXT, payload TEXT, status TEXT, created_at TEXT)")
    con.execute(
        "INSERT INTO agent_messages VALUES (?,?,?,?,?,?,?,?)",
        ("1", "cli_claude", "cli_capture", "sess-live-77", "conversation.turn",
         json.dumps({"role": "user", "content": _COLLAGE_RECO}), "unread", "2026-11-21T19:30:00"),
    )
    con.commit()
    con.close()
    monkeypatch.setattr(V, "_capture_db", lambda: db)
    monkeypatch.setattr(V, "_capture_spool", lambda: tmp_path / "absent.jsonl")
    cap = V._enonces_captures()
    pistes = [e for e in cap if e.get("origine") == "collage_chatgpt_web" and e.get("nature") == "piste"]
    assert pistes, cap
    assert pistes[0]["session"] == "sess-live-77"
    assert "2026-11-21" in pistes[0]["horodatage"]

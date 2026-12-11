# -*- coding: utf-8 -*-
"""NR -- 26/11 : les alertes reconciliateur:lot_pret_sauvegarde proposaient
`forge_merge_gate --sauvegarde ... --fichiers RAG/embeddings.db ... --apply`. Dans l'arbre principal RAG/embeddings.db
est le MEME fichier que %NOKIDO_DATA%\embeddings.db (48 Go) ; les sauvegardes portent des bases de test vides (154 fichiers, 0 Go).
Appliquer = ecraser la base vivante. La fusion refuse toute base, nommement, AVANT toute copie, meme avec apply."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import forge_merge_gate as G  # noqa: E402


def _sauvegarde(tmp_path, fichiers):
    d = tmp_path / "sauvegarde"
    for f in fichiers:
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_bytes(b"base de test vide")
    (d / "manifeste.json").write_text(json.dumps({"tache": "t", "fichiers": fichiers}), encoding="utf-8")
    return d


def test_base_rag_jamais_ecrite_meme_avec_apply(tmp_path):
    fichiers = ["RAG/embeddings.db", "RAG/embeddings.db-wal", "data_nr/expected/x.json", "tools/ok.py"]
    d = _sauvegarde(tmp_path, fichiers)
    depot = tmp_path / "depot"
    depot.mkdir()
    r = G.reconcilier_sauvegarde(str(d), fichiers, apply=True, agent="X", root=str(depot))
    assert r["applique"] is False
    assert r["decision"].startswith("REFUS") and "RAG/embeddings.db" in r["decision"]
    assert not (depot / "RAG").exists() and not (depot / "data_nr").exists()


def test_base_seulement_au_manifeste_n_empeche_pas_le_reste(tmp_path):
    """30/11 (P1b, D17-A) : toute sauvegarde AGY porte RAG/*.db au manifeste ; le refus portait sur le manifeste
    ENTIER, donc aucune note ne pouvait plus etre integree (copie a la main, deux fois). Seuls les fichiers NOMMES
    sont integres : une base non nommee n'est ni copiee ni un motif de refus."""
    fichiers = ["RAG/embeddings.db", "RAG/swarm.db", "sandbox/workspace/x/NOTE.md"]
    d = _sauvegarde(tmp_path, fichiers)
    depot = tmp_path / "depot"
    depot.mkdir()
    r = G.reconcilier_sauvegarde(str(d), ["sandbox/workspace/x/NOTE.md"], apply=False, agent="X", root=str(depot))
    assert not r["decision"].startswith("REFUS"), r["decision"]
    assert r["plan"]["a_integrer"] == ["sandbox/workspace/x/NOTE.md"]
    assert not (depot / "RAG").exists()


def test_motifs_couvrent_les_bases_et_les_donnees_de_test():
    for p in ("RAG/swarm.db", "x/y.sqlite3", "a.db-shm", "data_nr/input/z.json"):
        assert any(__import__("fnmatch").fnmatch(p, m) for m in G.DONNEES_JAMAIS_FUSIONNEES), p
    assert not any(__import__("fnmatch").fnmatch("tools/forge_x.py", m) for m in G.DONNEES_JAMAIS_FUSIONNEES)

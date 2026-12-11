# -*- coding: utf-8 -*-
"""NR 06/12 (critique ChatGPT P1 « absence de disposition terminale » ; choix owner « terminal, revisable ») : une
veille ecartee par le tri ou refusee 3 fois restait `ingere_non_digere` -- dans la file (rattrapage BLOQUE a vie) et
dans la dette, sans decision ecrite. Elle sort de la file avec un statut terminal (`ecartee_par_tri`, `refus_repete`),
son motif est ecrit (candidats/.dispositions/<id>.json), et `rouvrir_veille` la remet dans la file. Une veille
completed n'est jamais rabaissee."""
import json
import os
import sqlite3
import time

from nokido_agent.app import forge_watch_agent as W


def _racine(tmp_path, triage="hors_sujet", organe=False):
    br_dir = tmp_path / "docs" / "veilles" / "brouillons"
    ca = tmp_path / "docs" / "veilles" / "candidats"
    br_dir.mkdir(parents=True)
    ca.mkdir(parents=True)
    br = br_dir / "brouillon_wj_ab12_theme_2026-12-05.md"
    br.write_text("# Brouillon\nchunks_lus=4\n", encoding="utf-8")
    t = time.time() - 50
    os.utime(br, (t, t))
    (ca / f"{br.stem}__deterministe.md").write_text(
        # format REEL (candidat wj_2ad55a4739 du 06/12) : la decomposition du score precede le triage
        "---\nmodele: deterministe_v1\n---\n## EVIDENCE\n- [OBSERVED] score deterministe 12/100 = nouveaute 3 + "
        "pertinence 6 (cos moyen top-3 0.474, embedder local BGE-M3) + vivant 3, triage %s (source: x)\n" % triage,
        encoding="utf-8")
    org = ca / f"{br.stem}__organe.md"
    if organe:
        org.write_text("---\nmodele: grand\n---\n", encoding="utf-8")
    return br, ca, org


def _conn(status="ingere_non_digere"):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT, n_ingested INT, "
              "error TEXT, updated_at TEXT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_ab12', 'theme', ?, '2026-12-05', 4, NULL, NULL)", (status,))
    return c


def _interdit(*a, **k):
    raise AssertionError("une veille a disposition terminale ne repasse ni au tri ni a l'analyse")


def _statut(c):
    return c.execute("SELECT status FROM watch_jobs WHERE id='wj_ab12'").fetchone()[0]


def test_ecartee_par_tri_sort_de_la_file_avec_son_motif(tmp_path):
    _br, ca, _ = _racine(tmp_path)
    c = _conn()
    r = W.vague_candidats(c, racine=tmp_path, candidat_fn=_interdit, escalade_fn=_interdit)
    assert [e["motif"] for e in r["ecartes"]] == ["ECARTE_PAR_TRI"], r
    assert _statut(c) == "ecartee_par_tri"
    d = json.loads((ca / ".dispositions" / "wj_ab12.json").read_text(encoding="utf-8"))
    assert d["ancien_statut"] == "ingere_non_digere" and "12/100" in d["motif"] and "hors_sujet" in d["motif"]
    assert W.veilles_rattrapables(c, "2026-01-01", racine=tmp_path) == []


def test_rouvrir_remet_dans_la_file(tmp_path):
    _racine(tmp_path)
    c = _conn()
    W.vague_candidats(c, racine=tmp_path, candidat_fn=_interdit, escalade_fn=_interdit)
    r = W.rouvrir_veille(c, "wj_ab12", racine=tmp_path)
    assert r["statut"] == "ROUVERTE" and _statut(c) == "ingere_non_digere"
    assert not (tmp_path / "docs" / "veilles" / "candidats" / ".dispositions" / "wj_ab12.json").exists()


def test_refus_repete_terminal_avec_ses_raisons(tmp_path):
    _br, ca, org = _racine(tmp_path, triage="escalade_llm", organe=True)
    for _ in range(W.REFUS_CONTENU_MAX):
        W.marquer_refus_contenu(ca, org, "(5) la fiche ne digere rien")
    c = _conn()
    r = W.vague_candidats(c, racine=tmp_path, candidat_fn=_interdit, escalade_fn=_interdit)
    assert [e["motif"] for e in r["ecartes"]] == ["REFUS_REPETE"], r
    assert _statut(c) == "refus_repete"
    d = json.loads((ca / ".dispositions" / "wj_ab12.json").read_text(encoding="utf-8"))
    assert "ne digere rien" in d["motif"]


def test_veille_a_fiche_promue_jamais_rabaissee(tmp_path):
    """`completed` SANS fiche reste rattrapable (STATUTS_RATTRAPABLES) ; une veille citee par une fiche promue, jamais
    disposee -- ni un statut hors file (completed_partial deja tranche ailleurs, absent)."""
    _racine(tmp_path)
    # identifiant REEL (wj_ + >= 6 hex) : c'est la forme que l'audit de couverture reconnait dans une fiche
    (tmp_path / "docs" / "veilles" / "fiche_x_2026-12-05.md").write_text("> Veille : `wj_ab12cd34ef`\n",
                                                                         encoding="utf-8")
    c = _conn("completed")
    c.execute("UPDATE watch_jobs SET id='wj_ab12cd34ef'")
    r = W.disposer_veille(c, "wj_ab12cd34ef", "ECARTE_PAR_TRI", "x", racine=tmp_path)
    assert r["statut"] == "NON_APPLIQUEE"
    assert c.execute("SELECT status FROM watch_jobs").fetchone()[0] == "completed"
    assert W.disposer_veille(c, "wj_inconnu", "ECARTE_PAR_TRI", "x", racine=tmp_path)["statut"] == "NON_APPLIQUEE"


def test_table_sans_colonnes_error_updated_at(tmp_path):
    _racine(tmp_path)
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE watch_jobs (id TEXT, theme TEXT, status TEXT, created_at TEXT, n_ingested INT)")
    c.execute("INSERT INTO watch_jobs VALUES ('wj_ab12', 'theme', 'ingere_non_digere', '2026-12-05', 4)")
    assert W.disposer_veille(c, "wj_ab12", "ECARTE_PAR_TRI", "x", racine=tmp_path)["statut"] == "DISPOSEE"
    assert _statut(c) == "ecartee_par_tri"
